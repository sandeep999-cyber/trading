"""
Resample base 5-minute klines into higher timeframes.

This module handles the aggregation of 5-minute candlestick data into
standard higher timeframes (15m, 1h, 4h) using proper OHLCV aggregation rules.

Aggregation Rules:
    - open: First price in the period
    - high: Maximum price in the period
    - low: Minimum price in the period
    - close: Last price in the period
    - volume: Sum of all volumes in the period
    - taker_buy_volume: Sum of all buy volumes in the period
    - taker_sell_volume: Sum of all sell volumes in the period
    - number_of_trades: Sum of all trade counts in the period

Key Features:
    - Proper handling of incomplete candles (flagged via is_complete)
    - Member count tracking (number of 5m candles per HTF candle)
    - Consistent timezone handling (UTC)
    - Automatic taker_sell_volume recalculation for integrity

Example:
    >>> from resample import resample_to_tf
    >>> df_5m = load_klines()  # Assume 5m data loaded
    >>> df_1h = resample_to_tf(df_5m, "1h")
    >>> print(f"5m rows: {len(df_5m)}, 1h rows: {len(df_1h)}\")
    >>> print(f"Expected ratio: 12 (60min / 5min)")
    >>> assert len(df_5m) / len(df_1h) == 12

See Also:
    config.EXPECTED_5M_PER_TF: Expected member counts per timeframe
    config.TF_TO_PANDAS: Pandas frequency strings for each timeframe
"""

import pandas as pd

from config import (
    BASE_TF,
    EXPECTED_5M_PER_TF,
    TF_TO_PANDAS,
)


def resample_to_tf(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """
    Resample base 5-minute klines into a specified higher timeframe.

    This function aggregates 5-minute candles into standard timeframes
    (15m, 1h, 4h) using proper OHLCV rules. It also tracks the number of
    constituent 5m candles per HTF candle and flags incomplete periods.

    Aggregation Logic:
        - Price fields (OHLC): Standard candlestick aggregation
        - Volume fields: Summation across all member candles
        - Trade count: Summation across all member candles
        - Member count: Number of 5m candles in each HTF bucket

    Incomplete Candle Handling:
        A candle is marked as incomplete (is_complete=False) when it contains
        fewer than the expected number of 5m bars. This can happen at:
            - The very beginning of the dataset (missing early 5m bars)
            - The very end of the dataset (most recent HTF candle still forming)
            - Data gaps (missing 5m candles due to exchange issues)

        For historical analysis, incomplete candles are typically dropped
        via config.DROP_INCOMPLETE flag in the pipeline.

    Args:
        df: DataFrame with 5m kline data from load_klines().
            Required columns: open_time, open, high, low, close, volume,
                             taker_buy_volume, taker_sell_volume, number_of_trades
        tf: Target timeframe string. One of: "5m", "15m", "1h", "4h"

    Returns:
        pd.DataFrame: Resampled DataFrame with columns:
            - open_time: Start of HTF period (UTC)
            - open, high, low, close: Aggregated price data
            - volume, taker_buy_volume, taker_sell_volume: Aggregated volumes
            - number_of_trades: Summed trade count
            - member_count: Number of 5m candles in this period
            - is_complete: Boolean flag (True if member_count matches expected)
            - timeframe: String label for the target timeframe

    Raises:
        ValueError: If tf is not a supported timeframe.

    Example:
        >>> from load_data import load_klines
        >>> from resample import resample_to_tf
        >>>
        >>> raw = load_klines()
        >>> df_15m = resample_to_tf(raw, "15m")
        >>> print(f"15m candles: {len(df_15m)}\")
        >>> print(f"All complete: {(df_15m['is_complete']).all()}")
        >>>
        >>> # Verify aggregation math
        >>> sample_idx = 100
        >>> start = df_15m.iloc[sample_idx]['open_time']
        >>> end = start + pd.Timedelta("15min")
        >>> members = raw[(raw['open_time'] >= start) & (raw['open_time'] < end)]
        >>> assert df_15m.iloc[sample_idx]['volume'] == members['volume'].sum()

    Note:
        - Uses closed="left" so intervals are [start, end)
        - Uses label="left" so timestamp is at period start
        - Taker sell volume is recalculated to ensure consistency

    See Also:
        config.EXPECTED_5M_PER_TF: Expected member counts (1, 3, 12, 48)
        config.TF_TO_PANDAS: Pandas frequency strings
    """
    if tf not in TF_TO_PANDAS:
        raise ValueError(f"Unsupported timeframe: {tf}")

    if tf == BASE_TF:
        out = df.copy()
        out["member_count"] = 1
    else:
        indexed = df.set_index("open_time")
        freq = TF_TO_PANDAS[tf]

        resampler = indexed.resample(freq, closed="left", label="left")

        out = resampler.agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "volume": "sum",
                "taker_buy_volume": "sum",
                "taker_sell_volume": "sum",
                "number_of_trades": "sum",
            }
        )

        member_count = indexed.resample(
            freq,
            closed="left",
            label="left",
        ).size()

        out["member_count"] = member_count
        out = out[out["member_count"] > 0].reset_index()

    out["timeframe"] = tf
    out["is_complete"] = out["member_count"] == EXPECTED_5M_PER_TF[tf]

    # Recompute taker sell volume to ensure consistency.
    out["taker_sell_volume"] = (
        out["volume"] - out["taker_buy_volume"]
    ).clip(lower=0.0)

    return out
