import pandas as pd

from config import (
    BASE_TF,
    EXPECTED_5M_PER_TF,
    TF_TO_PANDAS,
)


def resample_to_tf(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """
    Resample base 5m klines into another timeframe.

    Aggregation rules:
        open  = first
        high  = max
        low   = min
        close = last
        volume = sum
        taker_buy_volume = sum
        taker_sell_volume = sum
        number_of_trades = sum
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
