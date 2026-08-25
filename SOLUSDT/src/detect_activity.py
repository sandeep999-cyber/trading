"""
Detect and label unusual market activity patterns.

This module implements the activity labeling hierarchy that classifies each
candle into one of seven categories based on volume percentile ranks and
directional bias. The labeling system uses a priority-based approach where
more specific labels override general ones.

Label Hierarchy (highest to lowest priority):
    1. extreme_buy    - Exceptional buying pressure with volume confirmation
    2. extreme_sell   - Exceptional selling pressure with volume confirmation
    3. high_balanced  - High volume with balanced two-sided activity
    4. high_activity  - Significantly elevated activity (score >= 75)
    5. increased_activity - Moderately elevated activity (score >= 50)
    6. normal         - Baseline activity levels
    7. warmup         - Insufficient historical data for percentile calculation

Extreme Detection Rules (v1.1, C-v1):
    The v1.1 rules use separate conditions for each component:

    extreme_buy :=
        volume_pct >= volume_confirmation          # Total volume in top 25%
        AND taker_buy_volume_pct >= side_volume_pct # Buy volume in top 5-12%
        AND buy_percentage >= dominance             # Buys represent 52-65%+ of volume

    extreme_sell :=
        volume_pct >= volume_confirmation           # Total volume in top 25%
        AND taker_sell_volume_pct >= side_volume_pct # Sell volume in top 5-12%
        AND sell_percentage >= dominance            # Sells represent 52-65%+ of volume

    Per-timeframe thresholds allow for different sensitivity levels:
        - 5m:  Strictest (side_volume_pct=95, dominance=0.65)
        - 15m: Moderate (side_volume_pct=90, dominance=0.58)
        - 1h:  Relaxed (side_volume_pct=88, dominance=0.55)
        - 4h:  Most relaxed (side_volume_pct=90, dominance=0.52)

High Balanced Activity:
    Identifies candles with unusually high volume but relatively equal
    buying and selling pressure, suggesting institutional accumulation/distribution
    or significant two-sided interest at a price level.

    Criteria:
        - volume_pct >= 90 (top 10% by volume)
        - |imbalance| <= 0.20 (roughly balanced)

Forward Returns:
    For manual pattern review, forward returns are calculated at 1, 3, 6,
    and 12 bars ahead. These are NOT used for signal generation but help
    analysts understand typical price behavior following different event types.

Example:
    >>> from detect_activity import label_activity, extract_events
    >>> df = add_activity_features(df_5m)  # From calculate_features
    >>> df_labeled = label_activity(df, "5m")
    >>> print(df_labeled['activity_label'].value_counts())
    >>>
    >>> events = extract_events(df_labeled)
    >>> print(f"Found {len(events)} significant events")
    >>> print(events[['open_time', 'activity_label', 'return_next_1', 'return_next_3']])

Note:
    This module is purely analytical. It does not generate trading signals
    or recommendations. All labels are for research and manual review only.

See Also:
    config.EXTREME_RULES: Per-timeframe extreme detection parameters
    calculate_features.add_activity_features: Precedes this in pipeline
"""

import numpy as np
import pandas as pd

from config import (
    BALANCED_IMBALANCE,
    EVENT_LABELS,
    EXTREME_RULES,
    FORWARD_RETURN_BARS,
    HIGH_BALANCED_VOLUME_PCT,
    HIGH_SCORE,
    INCREASED_SCORE,
)


def label_activity(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """
    Assign one primary activity label per candle using priority-based hierarchy.

    This function implements the core classification logic that determines
    which type of market activity (if any) each candle represents. Labels
    are assigned in order of specificity, with more rare/pattern-specific
    labels overriding general high-activity labels.

    Label Assignment Order (applied sequentially):
        1. Start with "warmup" for all candles
        2. Override to "normal" where scores are valid (post-warmup)
        3. Override to "increased_activity" if score >= 50
        4. Override to "high_activity" if score >= 75
        5. Override to "high_balanced" if volume >= 90th %ile AND |imbalance| <= 0.20
        6. Override to "extreme_sell" if meets v1.1 sell criteria
        7. Override to "extreme_buy" if meets v1.1 buy criteria

    This ordering ensures that:
        - Extreme directional events take highest priority
        - High balanced activity is recognized separately from directional spikes
        - General high activity doesn't mask more specific patterns

    Args:
        df: DataFrame with pre-calculated features from add_activity_features().
            Required columns:
                - total_activity_score, buy_activity_score, sell_activity_score
                - volume_pct, imbalance
                - buy_percentage, sell_percentage
                - taker_buy_volume_pct, taker_sell_volume_pct
        tf: Timeframe string ("5m", "15m", "1h", or "4h").
            Determines which EXTREME_RULES thresholds to apply.

    Returns:
        pd.DataFrame: Copy of input DataFrame with 'activity_label' column added.
            Label values: warmup | normal | increased_activity | high_activity |
                         high_balanced | extreme_buy | extreme_sell

    Example:
        >>> df = add_activity_features(df_5m)
        >>> df_labeled = label_activity(df, "5m")
        >>> print(df_labeled['activity_label'].value_counts())
        warmup             200
        normal           15000
        increased_activity 8000
        high_activity     2500
        high_balanced      870
        extreme_buy        522
        extreme_sell       777

    Note:
        - First `WINDOW` rows will be labeled "warmup" (insufficient history)
        - A candle can only have ONE label (the highest priority match)
        - Use extract_events() to filter only significant labels

    See Also:
        config.EXTREME_RULES: Per-timeframe threshold parameters
        extract_events: Filter DataFrame to only event labels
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

    rules = EXTREME_RULES[tf]

    # Extreme sell (v1.1 rule C-v1).
    extreme_sell = (
        valid
        & (out["volume_pct"] >= rules["volume_confirmation"])
        & (out["taker_sell_volume_pct"] >= rules["side_volume_pct"])
        & (out["sell_percentage"] >= rules["dominance"])
    )

    # Extreme buy (v1.1 rule C-v1).
    extreme_buy = (
        valid
        & (out["volume_pct"] >= rules["volume_confirmation"])
        & (out["taker_buy_volume_pct"] >= rules["side_volume_pct"])
        & (out["buy_percentage"] >= rules["dominance"])
    )

    # Apply directional extremes last so they override other labels.
    labels[extreme_sell] = "extreme_sell"
    labels[extreme_buy] = "extreme_buy"

    out["activity_label"] = labels

    return out


def extract_events(df: pd.DataFrame) -> pd.DataFrame:
    """
    Extract candles with significant activity labels for manual review.

    Filters the labeled DataFrame to only include candles marked as notable
    events (extreme_buy, extreme_sell, high_balanced, high_activity) and
    appends forward return columns for pattern analysis.

    Forward Returns:
        For each event candle, calculate the price return over the next
        N bars where N = [1, 3, 6, 12] (configurable via FORWARD_RETURN_BARS).

        Formula: return_next_N = close[N bars ahead] / close[current] - 1

        IMPORTANT: Forward returns are for RESEARCH ONLY. They help analysts
        understand typical price behavior after different event types but are
        NOT used for generating trading signals or rules.

    Args:
        df: Labeled DataFrame from label_activity().
            Must contain 'activity_label' column and 'close' price.

    Returns:
        pd.DataFrame: Filtered DataFrame containing only event candles with:
            - All original columns from input
            - return_next_1: Price change 1 bar after event
            - return_next_3: Price change 3 bars after event
            - return_next_6: Price change 6 bars after event
            - return_next_12: Price change 12 bars after event

    Example:
        >>> df_labeled = label_activity(df_featured, "5m")
        >>> events = extract_events(df_labeled)
        >>> print(f"Total events: {len(events)}\")
        >>> print(events[['open_time', 'activity_label', 'return_next_1', 'return_next_3']])

        Sample output:
                  open_time   activity_label  return_next_1  return_next_3
        205  2024-01-02 03:45:00    extreme_buy         0.0023         0.0087
        312  2024-01-02 14:20:00   extreme_sell        -0.0015        -0.0042
        489  2024-01-03 08:15:00  high_balanced         0.0008         0.0031

    Note:
        - Events near the end of the dataset will have NaN forward returns
          (insufficient future data)
        - Use groupby('activity_label') to analyze performance by event type
        - Forward returns are informational only, not predictive

    See Also:
        label_activity: Assigns activity labels to all candles
        config.FORWARD_RETURN_BARS: Configurable look-ahead periods
    """
    events = df[df["activity_label"].isin(EVENT_LABELS)].copy()

    if events.empty:
        return events

    close = df["close"]

    for n in FORWARD_RETURN_BARS:
        forward_return = close.shift(-n) / close - 1.0
        events[f"return_next_{n}"] = forward_return.reindex(events.index)

    return events
