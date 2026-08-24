import pandas as pd

from config import BASE_TF, TF_TO_PANDAS


def build_5m_overlay(df_5m: pd.DataFrame, target_tf: str) -> pd.DataFrame:
    """
    Aggregate 5m activity into a higher timeframe candle.

    This is used to show where extreme 5m events occurred inside
    higher-timeframe candles.
    """
    if target_tf == BASE_TF:
        return None

    if df_5m.empty:
        return pd.DataFrame()

    freq = TF_TO_PANDAS[target_tf]

    grouped = df_5m.groupby(pd.Grouper(key="open_time", freq=freq))

    overlay = grouped.agg(
        max_buy_score_5m=("buy_activity_score", "max"),
        max_sell_score_5m=("sell_activity_score", "max"),
        max_total_score_5m=("total_activity_score", "max"),
        n_extreme_buy_5m=(
            "activity_label",
            lambda x: int((x == "extreme_buy").sum()),
        ),
        n_extreme_sell_5m=(
            "activity_label",
            lambda x: int((x == "extreme_sell").sum()),
        ),
        n_high_balanced_5m=(
            "activity_label",
            lambda x: int((x == "high_balanced").sum()),
        ),
        net_taker_5m=("net_taker_volume", "sum"),
    ).reset_index()

    overlay = overlay.dropna(subset=["max_total_score_5m"], how="all")

    return overlay


def add_htf_context(
    events_5m: pd.DataFrame,
    htf_features: pd.DataFrame,
    htf: str,
) -> pd.DataFrame:
    """
    Add higher-timeframe context to 5m events.

    To avoid look-ahead, this uses the last completed higher-TF candle
    at the time of the 5m event.
    """
    if events_5m.empty or htf_features.empty:
        return events_5m.copy()

    h = htf_features[
        [
            "open_time",
            "volume_pct",
            "imbalance",
            "activity_label",
        ]
    ].copy()

    h["close_time"] = h["open_time"] + pd.Timedelta(TF_TO_PANDAS[htf])

    h = h.rename(
        columns={
            "open_time": f"prev_{htf}_open_time",
            "volume_pct": f"prev_{htf}_volume_pct",
            "imbalance": f"prev_{htf}_imbalance",
            "activity_label": f"prev_{htf}_label",
        }
    )

    h["close_time"] = h["close_time"].astype("datetime64[ms, UTC]")
    h = h.sort_values("close_time")
    events = events_5m.drop(columns=["close_time"], errors="ignore")
    events = events.sort_values("open_time").copy()
    events["open_time"] = events["open_time"].astype("datetime64[ms, UTC]")

    events = pd.merge_asof(
        events,
        h,
        left_on="open_time",
        right_on="close_time",
        direction="backward",
    )

    events = events.drop(columns=["close_time"], errors="ignore")

    return events
