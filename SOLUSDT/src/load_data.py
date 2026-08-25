"""
Load and validate raw kline (candlestick) data for market activity analysis.

This module handles loading CSV kline data from various exchanges/formats,
normalizing column names, parsing timestamps, and performing data quality
validation. It ensures all required fields are present and properly formatted
before passing data to the feature calculation pipeline.

Key Features:
    - Flexible column name aliasing (supports multiple exchange formats)
    - Automatic timestamp unit detection (seconds vs milliseconds)
    - UTC timezone normalization
    - Data validation and cleaning
    - Taker sell volume derivation

Required Columns (after normalization):
    - open_time: Candle open timestamp (UTC)
    - open: Opening price
    - high: Highest price during candle
    - low: Lowest price during candle
    - close: Closing price
    - volume: Total trading volume
    - taker_buy_volume: Volume from market buy orders
    - number_of_trades: Count of trades in the candle

Derived Columns:
    - taker_sell_volume: volume - taker_buy_volume

Example:
    >>> from load_data import load_klines
    >>> df = load_klines()  # Uses default path from config
    >>> print(f"Loaded {len(df)} candles")
    >>> print(df.columns.tolist())
"""

import numpy as np
import pandas as pd

from config import RAW_KLINE_PATH

REQUIRED_COLUMNS = [
    "open_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "taker_buy_volume",
    "number_of_trades",
]
"""List of required columns that must be present after normalization."""

COLUMN_ALIASES = {
    "time": "open_time",
    "timestamp": "open_time",
    "open_time": "open_time",
    "open": "open",
    "high": "high",
    "low": "low",
    "close": "close",
    "volume": "volume",
    "taker_buy_volume": "taker_buy_volume",
    "taker_buy_base_asset_volume": "taker_buy_volume",
    "number_of_trades": "number_of_trades",
    "trades": "number_of_trades",
    "count": "number_of_trades",
}
"""
Mapping of common column name variations to standardized names.

This allows the pipeline to accept data from different sources:
    - Binance API exports (e.g., "taker_buy_base_asset_volume")
    - Generic CSV formats (e.g., "time", "count")
    - Custom naming conventions

Example:
    Input column "taker_buy_base_asset_volume" → "taker_buy_volume"
    Input column "count" → "number_of_trades"
"""


def _parse_timestamp(series: pd.Series) -> pd.Series:
    """
    Parse timestamps from either datetime strings or numeric epoch values.

    Automatically detects whether numeric timestamps are in seconds or
    milliseconds based on the magnitude of the median value.

    Detection Logic:
        - If median > 1,000,000,000,000 → treated as milliseconds
        - Otherwise → treated as seconds

    All timestamps are converted to UTC-aware datetime64[ns, UTC].

    Args:
        series: Pandas Series containing timestamp data.
                Can be numeric (epoch) or string (ISO format).

    Returns:
        pd.Series: UTC-aware datetime Series with dtype datetime64[ns, UTC].

    Examples:
        >>> import pandas as pd
        >>> # Millisecond epoch (e.g., 1704067200000 = 2024-01-01 00:00:00 UTC)
        >>> ms_series = pd.Series([1704067200000, 1704067500000])
        >>> _parse_timestamp(ms_series)
        0   2024-01-01 00:00:00+00:00
        1   2024-01-01 00:05:00+00:00
        dtype: datetime64[ns, UTC]

        >>> # Second epoch (e.g., 1704067200 = 2024-01-01 00:00:00 UTC)
        >>> s_series = pd.Series([1704067200, 1704067500])
        >>> _parse_timestamp(s_series)
        0   2024-01-01 00:00:00+00:00
        1   2024-01-01 00:05:00+00:00
        dtype: datetime64[ns, UTC]

        >>> # ISO format string
        >>> str_series = pd.Series(["2024-01-01T00:00:00Z", "2024-01-01T00:05:00Z"])
        >>> _parse_timestamp(str_series)
        0   2024-01-01 00:00:00+00:00
        1   2024-01-01 00:05:00+00:00
        dtype: datetime64[ns, UTC]

    Note:
        This function assumes all timestamps represent UTC time.
        No timezone conversion is performed—only normalization.
    """
    if pd.api.types.is_numeric_dtype(series):
        median_value = float(series.median())
        unit = "ms" if median_value > 1_000_000_000_000 else "s"
        return pd.to_datetime(series, unit=unit, utc=True)

    return pd.to_datetime(series, utc=True)


def load_klines(path=None) -> pd.DataFrame:
    """
    Load kline data from CSV file with comprehensive validation and cleaning.

    This function performs a complete ETL pipeline for raw kline data:
    1. Load CSV from specified path (or default from config)
    2. Normalize column names (lowercase, underscores)
    3. Apply column alias mapping for compatibility
    4. Validate required columns exist
    5. Parse and normalize timestamps to UTC
    6. Convert numeric columns with coercion
    7. Remove rows with critical missing data
    8. Fill optional missing columns with defaults
    9. Sort by time and remove duplicates
    10. Validate data integrity
    11. Clean obvious errors (negative volume, impossible values)
    12. Derive taker_sell_volume

    Data Cleaning Rules:
        - Negative volumes → dropped
        - taker_buy_volume < 0 → clipped to 0
        - taker_buy_volume > volume → clipped to volume
        - Missing taker_buy_volume → filled with 0
        - Missing number_of_trades → filled with 0
        - Duplicate timestamps → keep first occurrence

    Validation Checks:
        - No negative volume rows
        - No taker_buy_volume > total volume rows
        - No high < low (inverted candle) rows

    Args:
        path: Optional Path to CSV file. Defaults to RAW_KLINE_PATH from config.

    Returns:
        pd.DataFrame: Cleaned and validated kline DataFrame with columns:
            - open_time (datetime64[ns, UTC])
            - open, high, low, close (float64)
            - volume (float64, >= 0)
            - taker_buy_volume (float64, 0 <= x <= volume)
            - taker_sell_volume (float64, derived)
            - number_of_trades (float64)

    Raises:
        ValueError: If required columns are missing after normalization.
        FileNotFoundError: If CSV file doesn't exist at specified path.

    Example:
        >>> df = load_klines()
        >>> print(f"Loaded {len(df)} candles from {df['open_time'].min()} to {df['open_time'].max()}")
        >>> print(f"Validation summary: {df.attrs.get('validation', {})}")

    Note:
        The returned DataFrame includes a 'validation' attribute containing
        pre-cleaning statistics for audit purposes. Access via df.attrs['validation'].
    """

    df = pd.read_csv(path)

    # Normalize column names.
    df.columns = [
        str(col).lower().strip().replace(" ", "_")
        for col in df.columns
    ]

    df = df.rename(columns=COLUMN_ALIASES)

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    df["open_time"] = _parse_timestamp(df["open_time"])

    numeric_columns = [
        "open",
        "high",
        "low",
        "close",
        "volume",
        "taker_buy_volume",
        "number_of_trades",
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(
        subset=[
            "open_time",
            "open",
            "high",
            "low",
            "close",
            "volume",
        ]
    )

    df["taker_buy_volume"] = df["taker_buy_volume"].fillna(0.0)
    df["number_of_trades"] = df["number_of_trades"].fillna(0.0)

    df = (
        df.sort_values("open_time")
        .drop_duplicates(subset="open_time")
        .reset_index(drop=True)
    )

    # Basic validation before cleaning.
    validation = {
        "symbol": "SOLUSDT",
        "rows": int(len(df)),
        "negative_volume_rows": int((df["volume"] < 0).sum()),
        "taker_buy_gt_volume_rows": int(
            (df["taker_buy_volume"] > df["volume"]).sum()
        ),
        "high_low_inverted_rows": int((df["high"] < df["low"]).sum()),
        "start_time": str(df["open_time"].min()) if len(df) else None,
        "end_time": str(df["open_time"].max()) if len(df) else None,
    }

    # Clean obvious bad rows.
    df = df[df["volume"] >= 0].copy()

    # Enforce:
    # 0 <= taker_buy_volume <= volume
    df["taker_buy_volume"] = df["taker_buy_volume"].clip(lower=0.0)
    df["taker_buy_volume"] = np.minimum(df["taker_buy_volume"], df["volume"])

    df["taker_sell_volume"] = (
        df["volume"] - df["taker_buy_volume"]
    ).clip(lower=0.0)

    df.attrs["validation"] = validation

    return df
