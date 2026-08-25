"""
Calculate technical features for market activity analysis.

This module computes rolling percentile-based features that form the core
of the unusual activity detection system. The key innovation is using
rolling percentile ranks with look-ahead bias prevention.

Key Concepts:
    - Rolling Percentile Rank: Compare current value against previous N candles
    - Look-Ahead Bias Prevention: Current candle excluded from its own baseline
    - Activity Scores: Combine volume percentile with directional percentage

Features Calculated:
    Volume-Based:
        - volume_pct: Total volume percentile rank
        - taker_buy_volume_pct: Buy volume percentile rank
        - taker_sell_volume_pct: Sell volume percentile rank

    Directional:
        - buy_percentage: taker_buy_volume / total_volume
        - sell_percentage: taker_sell_volume / total_volume
        - imbalance: (buy - sell) / total_volume [-1 to +1]
        - net_taker_volume: buy_volume - sell_volume

    Activity Scores:
        - total_activity_score: Overall volume percentile
        - buy_activity_score: buy_volume_pct * buy_percentage
        - sell_activity_score: sell_volume_pct * sell_percentage

    Price Context:
        - candle_return: close / open - 1
        - candle_range: high - low
        - candle_range_pct: range / open
        - close_location: (close - low) / range [0 to 1]

    Trade Size Context:
        - average_trade_size: volume / number_of_trades

Example:
    >>> from calculate_features import add_activity_features
    >>> df = load_klines()  # Assume loaded
    >>> df_5m = resample_to_tf(df, "5m")
    >>> df_featured = add_activity_features(df_5m, window=200)
    >>> print(df_featured.columns.tolist())
"""

from bisect import bisect_left, bisect_right, insort
from collections import deque

import numpy as np
import pandas as pd

from config import WINDOW


def rolling_percentile_rank(series: pd.Series, window: int = WINDOW) -> pd.Series:
    """
    Calculate rolling percentile rank with look-ahead bias prevention.

    For each candle at index t, the percentile rank is computed against
    the previous `window` candles [t-window, t-1], explicitly excluding
    the current candle from its own baseline comparison.

    This prevents look-ahead bias where a candle's value would influence
    its own percentile ranking.

    Algorithm:
        1. Maintain a sorted list of valid values in the rolling window
        2. For each new value, compute percentile against sorted history
        3. Add current value to sorted list for future comparisons
        4. Remove oldest value when window exceeds size limit

    Percentile Formula:
        percentile = 100 * (less_than + 0.5 * equal_to) / valid_count

        Where:
            - less_than: Count of values strictly below current
            - equal_to: Count of values equal to current
            - valid_count: Total valid (non-NaN) values in window

        This formula handles ties by giving them 50% weight.

    Args:
        series: Input time series of numeric values.
        window: Number of historical periods for rolling comparison.
                Default is 200 (from config.WINDOW).

    Returns:
        pd.Series: Percentile ranks (0-100) aligned with input index.
                   First `window` values are NaN (warmup period).

    Examples:
        >>> import pandas as pd
        >>> # Increasing sequence: all new values should be 100th percentile
        >>> inc = pd.Series(range(20))
        >>> rolling_percentile_rank(inc, window=10)
        0     NaN
        1     NaN
        ...
        10  100.0
        11  100.0
        ...

        >>> # Constant sequence: all values should be 50th percentile (ties)
        >>> const = pd.Series([7.0] * 20)
        >>> rolling_percentile_rank(const, window=10)
        0     NaN
        ...
        10   50.0
        11   50.0
        ...

        >>> # Decreasing sequence: all new values should be 0th percentile
        >>> dec = pd.Series(range(19, -1, -1))
        >>> rolling_percentile_rank(dec, window=10)
        0     NaN
        ...
        10    0.0
        11    0.0
        ...

    Note:
        - Output range: [0, 100]
        - First `window` values are always NaN (insufficient history)
        - NaN values in input are preserved but don't contribute to baseline
        - Uses efficient bisect algorithms for O(log n) insert/lookup

    See Also:
        scipy.stats.percentileofrank: Similar concept but without rolling window
    """
    values = series.to_numpy(dtype=float)
    n = len(values)

    out = np.full(n, np.nan, dtype=float)

    # Raw values in the rolling window, including NaNs, to preserve timing.
    raw_queue = deque()

    # Sorted valid values inside the rolling window.
    sorted_values = []

    for i, current in enumerate(values):
        valid_count = len(sorted_values)

        if valid_count >= window and not np.isnan(current):
            less = bisect_left(sorted_values, current)
            equal = bisect_right(sorted_values, current) - less
            out[i] = 100.0 * (less + 0.5 * equal) / valid_count

        # Add current value for future candles.
        raw_queue.append(current)

        if not np.isnan(current):
            insort(sorted_values, current)

        # Keep queue at rolling window size.
        if len(raw_queue) > window:
            old = raw_queue.popleft()

            if not np.isnan(old):
                pos = bisect_left(sorted_values, old)

                if pos < len(sorted_values) and sorted_values[pos] == old:
                    sorted_values.pop(pos)
                else:
                    # Fallback, should rarely happen.
                    try:
                        sorted_values.remove(old)
                    except ValueError:
                        pass

    return pd.Series(out, index=series.index)


def add_activity_features(df: pd.DataFrame, window: int = WINDOW) -> pd.DataFrame:
    """
    Calculate all activity indicator features for a single timeframe.

    This is the main feature engineering function that transforms raw kline
    data into the complete set of indicators used for unusual activity detection.

    Feature Categories:

    1. VOLUME DERIVATIONS
        - taker_sell_volume: volume - taker_buy_volume (clipped to >= 0)

    2. DIRECTIONAL PERCENTAGES (range [0, 1])
        - buy_percentage: taker_buy_volume / total_volume
        - sell_percentage: taker_sell_volume / total_volume
        Note: buy% + sell% = 1 when volume > 0

    3. IMBALANCE METRICS (range [-1, 1])
        - net_taker_volume: buy_volume - sell_volume
        - imbalance: net_taker_volume / total_volume
          Positive = buying pressure, Negative = selling pressure

    4. ROLLING PERCENTILE RANKS (range [0, 100])
        - volume_pct: Total volume vs historical baseline
        - taker_buy_volume_pct: Buy volume vs historical baseline
        - taker_sell_volume_pct: Sell volume vs historical baseline
        Note: First `window` rows are NaN (warmup period)

    5. ACTIVITY SCORES (range [0, 100])
        - total_activity_score: Same as volume_pct (overall activity level)
        - buy_activity_score: taker_buy_volume_pct * buy_percentage
          Combines volume rarity with directional bias
        - sell_activity_score: taker_sell_volume_pct * sell_percentage
          Combines volume rarity with directional bias

    6. PRICE CONTEXT (for manual pattern review)
        - candle_return: close/open - 1 (price change %)
        - candle_range: high - low (absolute range)
        - candle_range_pct: range/open (relative range %)
        - close_location: (close - low) / range [0=low, 1=high]
          Shows where price closed within the candle range

    7. TRADE SIZE CONTEXT
        - average_trade_size: volume / number_of_trades
          Large values indicate institutional-sized trades

    8. DIRECTION TAG (categorical)
        - direction: "buy" | "sell" | "neutral"
          Based on sign of imbalance

    Args:
        df: DataFrame with OHLCV columns from resample_to_tf().
            Required: open, high, low, close, volume, taker_buy_volume
            Optional: number_of_trades
        window: Rolling window size for percentile calculations.
                Default is 200 candles.

    Returns:
        pd.DataFrame: Original DataFrame with all feature columns added.

    Example:
        >>> from load_data import load_klines
        >>> from resample import resample_to_tf
        >>> from calculate_features import add_activity_features
        >>>
        >>> raw = load_klines()
        >>> df_5m = resample_to_tf(raw, "5m")
        >>> df_featured = add_activity_features(df_5m, window=200)
        >>>
        >>> # Check warmup period
        >>> print(f"Warmup rows: {df_featured['volume_pct'].iloc[:200].isna().sum()}")
        >>>
        >>> # Find extreme buy activity
        >>> extreme_buys = df_featured[df_featured['buy_activity_score'] > 90]
        >>> print(f"Extreme buy candles: {len(extreme_buys)}")

    Note:
        - All percentile-based features have NaN for first `window` rows
        - Activity labels are NOT assigned here (see detect_activity.label_activity)
        - Safe division handles zero volumes by replacing with NaN then filling
    """
    out = df.copy()

    # Taker sell volume.
    out["taker_sell_volume"] = (
        out["volume"] - out["taker_buy_volume"]
    ).clip(lower=0.0)

    # Safe volume denominator.
    volume = out["volume"].replace(0, np.nan)

    # Buy/sell percentages.
    out["buy_percentage"] = (
        out["taker_buy_volume"] / volume
    ).fillna(0.0).clip(0.0, 1.0)

    out["sell_percentage"] = (
        out["taker_sell_volume"] / volume
    ).fillna(0.0).clip(0.0, 1.0)

    # Net taker imbalance.
    out["net_taker_volume"] = out["taker_buy_volume"] - out["taker_sell_volume"]
    out["imbalance"] = (
        out["net_taker_volume"] / volume
    ).fillna(0.0).clip(-1.0, 1.0)

    # Rolling percentile ranks.
    out["volume_pct"] = rolling_percentile_rank(out["volume"], window)
    out["taker_buy_volume_pct"] = rolling_percentile_rank(
        out["taker_buy_volume"],
        window,
    )
    out["taker_sell_volume_pct"] = rolling_percentile_rank(
        out["taker_sell_volume"],
        window,
    )

    # Activity scores.
    out["total_activity_score"] = out["volume_pct"]
    out["buy_activity_score"] = (
        out["taker_buy_volume_pct"] * out["buy_percentage"]
    )
    out["sell_activity_score"] = (
        out["taker_sell_volume_pct"] * out["sell_percentage"]
    )

    # Price context for manual review.
    out["candle_return"] = out["close"] / out["open"] - 1.0
    out["candle_range"] = out["high"] - out["low"]
    out["candle_range_pct"] = out["candle_range"] / out["open"]

    range_denominator = out["candle_range"].replace(0, np.nan)
    out["close_location"] = (
        (out["close"] - out["low"]) / range_denominator
    ).fillna(0.5)

    # Trade-size context.
    if "number_of_trades" in out.columns:
        trades = out["number_of_trades"].replace(0, np.nan)
        out["average_trade_size"] = out["volume"] / trades

    # Simple direction tag. This is not a trade signal.
    out["direction"] = np.where(
        out["imbalance"] > 0,
        "buy",
        np.where(out["imbalance"] < 0, "sell", "neutral"),
    )

    return out
