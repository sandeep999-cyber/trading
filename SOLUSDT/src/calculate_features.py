from bisect import bisect_left, bisect_right, insort
from collections import deque

import numpy as np
import pandas as pd

from config import WINDOW


def rolling_percentile_rank(series: pd.Series, window: int = WINDOW) -> pd.Series:
    """
    Percentile rank of the current value compared with the previous
    `window` values only.

    The current candle is excluded from its own baseline.

    Example:
        If window = 200, candle t is compared against candles t-200 to t-1.

    Percentile formula:
        percentile = 100 * (less_than + 0.5 * equal_to) / valid_count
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
    Calculate all indicator features for one timeframe.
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
