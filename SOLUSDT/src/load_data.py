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


def _parse_timestamp(series: pd.Series) -> pd.Series:
    """
    Parse timestamps from either datetime strings or numeric epoch values.

    Numeric values are assumed to be milliseconds if large enough,
    otherwise seconds.
    """
    if pd.api.types.is_numeric_dtype(series):
        median_value = float(series.median())
        unit = "ms" if median_value > 1_000_000_000_000 else "s"
        return pd.to_datetime(series, unit=unit, utc=True)

    return pd.to_datetime(series, utc=True)


def load_klines(path=None) -> pd.DataFrame:
    path = path or RAW_KLINE_PATH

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
