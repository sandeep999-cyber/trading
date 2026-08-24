import numpy as np
import pandas as pd

from config import (
    BALANCED_IMBALANCE,
    DOMINANCE_THRESHOLD,
    EVENT_LABELS,
    EXTREME_SCORE,
    FORWARD_RETURN_BARS,
    HIGH_BALANCED_VOLUME_PCT,
    HIGH_SCORE,
    INCREASED_SCORE,
    VOLUME_CONFIRMATION,
)


def label_activity(df: pd.DataFrame) -> pd.DataFrame:
    """
    Assign one primary activity label per candle.

    Priority:
        1. extreme_buy
        2. extreme_sell
        3. high_balanced
        4. high_activity
        5. increased_activity
        6. normal
        7. warmup
    """
    out = df.copy()

    valid = (
        out["total_activity_score"].notna()
        & out["buy_activity_score"].notna()
        & out["sell_activity_score"].notna()
    )

    max_side_score = np.maximum(
        out["buy_activity_score"].fillna(0.0),
        out["sell_activity_score"].fillna(0.0),
    )

    labels = pd.Series("warmup", index=out.index)

    # Normal.
    labels[valid] = "normal"

    # Increased activity.
    labels[
        valid
        & (
            (out["total_activity_score"] >= INCREASED_SCORE)
            | (max_side_score >= INCREASED_SCORE)
        )
    ] = "increased_activity"

    # High activity.
    labels[
        valid
        & (
            (out["total_activity_score"] >= HIGH_SCORE)
            | (max_side_score >= HIGH_SCORE)
        )
    ] = "high_activity"

    # High balanced activity.
    labels[
        valid
        & (out["volume_pct"] >= HIGH_BALANCED_VOLUME_PCT)
        & (out["imbalance"].abs() <= BALANCED_IMBALANCE)
    ] = "high_balanced"

    # Extreme sell.
    extreme_sell = (
        valid
        & (out["sell_activity_score"] >= EXTREME_SCORE)
        & (out["volume_pct"] >= VOLUME_CONFIRMATION)
        & (out["sell_percentage"] >= DOMINANCE_THRESHOLD)
    )

    # Extreme buy.
    extreme_buy = (
        valid
        & (out["buy_activity_score"] >= EXTREME_SCORE)
        & (out["volume_pct"] >= VOLUME_CONFIRMATION)
        & (out["buy_percentage"] >= DOMINANCE_THRESHOLD)
    )

    # Apply directional extremes last so they override other labels.
    labels[extreme_sell] = "extreme_sell"
    labels[extreme_buy] = "extreme_buy"

    out["activity_label"] = labels

    return out


def extract_events(df: pd.DataFrame) -> pd.DataFrame:
    """
    Extract unusual activity candles for manual review.

    Forward returns are included only for review, not as trading rules.
    """
    events = df[df["activity_label"].isin(EVENT_LABELS)].copy()

    if events.empty:
        return events

    close = df["close"]

    for n in FORWARD_RETURN_BARS:
        forward_return = close.shift(-n) / close - 1.0
        events[f"return_next_{n}"] = forward_return.reindex(events.index)

    return events
