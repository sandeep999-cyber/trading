"""
Configuration settings for SOLUSDT Market Activity Indicator.

This module defines all constants, thresholds, and paths used throughout
the market activity analysis pipeline. It includes:

- Timeframe configurations (5m, 15m, 1h, 4h)
- Activity score thresholds for labeling candles
- Extreme buy/sell detection rules (v1.1)
- File paths for data input and output directories
- Rolling window parameters for percentile calculations

Rule Version History:
    v1: Original extreme detection using combined dominance threshold
    v1.1 (C-v1): Separate conditions for volume confirmation, side volume
                 percentage, and directional dominance per timeframe

Example:
    >>> from config import EXTREME_RULES, HIGH_SCORE
    >>> print(f"High activity threshold: {HIGH_SCORE}")
    >>> print(f"5m extreme rules: {EXTREME_RULES['5m']}")
"""

from pathlib import Path

# =============================================================================
# SYMBOL AND TIMEFRAME CONFIGURATION
# =============================================================================

SYMBOL = "SOLUSDT"
"""Trading pair symbol being analyzed."""

BASE_TF = "5m"
"""Base timeframe for raw kline data. All other timeframes are resampled from this."""

TIMEFRAMES = ["5m", "15m", "15m", "1h", "4h"]
"""List of all timeframes to analyze, from base to higher timeframes."""

WINDOW = 200
"""
Rolling baseline length for percentile calculations.

For each candle, the percentile rank is calculated against the previous
`WINDOW` candles (excluding the current candle to prevent look-ahead bias).

Example:
    With WINDOW=200 on 5m data:
    - Each candle is compared against the prior 200 candles (~16.7 hours)
    - Candle at index t uses candles [t-200, t-1] as the baseline
"""

# =============================================================================
# ACTIVITY SCORE THRESHOLDS
# =============================================================================

INCREASED_SCORE = 50.0
"""
Threshold for 'increased_activity' label.

Candles with total_activity_score or max(buy_score, sell_score) >= 50
are labeled as increased_activity, indicating above-normal market activity.
"""

HIGH_SCORE = 75.0
"""
Threshold for 'high_activity' label.

Candles with total_activity_score or max(buy_score, sell_score) >= 75
are labeled as high_activity, indicating significantly elevated market activity.
"""

EXTREME_SCORE = 90.0
"""
Threshold reference for extreme activity levels.

Note: This constant is defined for reference but not directly used in labeling.
Extreme labels use the more sophisticated EXTREME_RULES criteria below.
"""

HIGH_BALANCED_VOLUME_PCT = 90.0
"""
Volume percentile threshold for 'high_balanced' label.

Candles with volume_pct >= 90 AND |imbalance| <= 0.20 are labeled
as high_balanced, indicating high volume with balanced buying/selling pressure.
"""

# =============================================================================
# LEGACY V1 CONSTANTS (FOR REFERENCE ONLY)
# =============================================================================

VOLUME_CONFIRMATION = 75.0
"""
Legacy v1 volume confirmation threshold.

Deprecated: Superseded by per-timeframe volume_confirmation in EXTREME_RULES.
Kept for historical reference and backward compatibility checks.
"""

DOMINANCE_THRESHOLD = 0.60
"""
Legacy v1 directional dominance threshold.

Deprecated: Superseded by per-timeframe dominance values in EXTREME_RULES.
Kept for historical reference and rule evolution tracking.
"""

BALANCED_IMBALANCE = 0.20
"""
Maximum absolute imbalance for 'high_balanced' classification.

Imbalance = (taker_buy_volume - taker_sell_volume) / total_volume
A value <= 0.20 indicates relatively balanced two-sided activity.
"""

# =============================================================================
# EXTREME LABEL RULES (VERSION 1.1 - C-v1)
# =============================================================================

EXTREME_RULE_VERSION = "C-v1"
"""
Current version identifier for extreme label detection logic.

Version C-v1 uses separate conditions:
    extreme_buy  := volume_pct >= volume_confirmation
                 AND taker_buy_volume_pct >= side_volume_pct
                 AND buy_percentage >= dominance
    
    extreme_sell := volume_pct >= volume_confirmation
                 AND taker_sell_volume_pct >= side_volume_pct
                 AND sell_percentage >= dominance
"""

EXTREME_RULES = {
    "5m": {
        "side_volume_pct": 95.0,
        "dominance": 0.65,
        "volume_confirmation": 75.0,
    },
    "15m": {
        "side_volume_pct": 90.0,
        "dominance": 0.58,
        "volume_confirmation": 75.0,
    },
    "1h": {
        "side_volume_pct": 88.0,
        "dominance": 0.55,
        "volume_confirmation": 75.0,
    },
    "4h": {
        "side_volume_pct": 90.0,
        "dominance": 0.52,
        "volume_confirmation": 75.0,
    },
}
"""
Per-timeframe extreme detection rule parameters.

Keys:
    side_volume_pct : Minimum percentile for directional volume (buy or sell)
    dominance       : Minimum buy%/sell% ratio for directional dominance
    volume_confirmation : Minimum total volume percentile required

Rationale for varying thresholds:
    - Lower timeframes (5m) require stricter criteria due to noise
    - Higher timeframes (4h) can use slightly relaxed thresholds
      as signals are more significant over longer periods

Example:
    For a 5m candle to be labeled 'extreme_buy':
    - volume_pct >= 75.0 (total volume in top 25%)
    - taker_buy_volume_pct >= 95.0 (buy volume in top 5%)
    - buy_percentage >= 0.65 (at least 65% of volume is buys)
"""

# =============================================================================
# FORWARD RETURN ANALYSIS (MANUAL REVIEW ONLY)
# =============================================================================

FORWARD_RETURN_BARS = [1, 3, 6, 12]
"""
Number of bars ahead for calculating forward returns.

Used exclusively for manual pattern review and research.
NOT used for generating trading signals or rules.

Example:
    return_next_3 = close[+3] / close[0] - 1
    Measures price change 3 bars after the event candle.
"""

# =============================================================================
# DATA PROCESSING FLAGS
# =============================================================================

DROP_INCOMPLETE = True
"""
Whether to drop incomplete higher-timeframe candles.

When True, HTF candles that don't contain the expected number of
base timeframe bars are excluded from analysis. This ensures
all analyzed candles represent complete time periods.
"""

OVERLAY_ON_HTF = True
"""
Whether to build 5m overlay tables for higher timeframe charts.

When True, creates summary statistics showing where extreme 5m
events occurred within each higher-TF candle. Useful for
multi-timeframe context in visualizations.
"""

# =============================================================================
# VISUALIZATION SETTINGS
# =============================================================================

CHART_DEFAULT_SPAN = "7D"
"""
Default time span for chart generation.

Charts will display only the most recent period specified here.
Supported formats: '7D' (7 days), '30D', '90D', etc.
"""

# =============================================================================
# FILE PATHS AND DIRECTORIES
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
"""Root directory of the project (parent of src/)."""

RAW_KLINE_PATH = PROJECT_ROOT / "data" / "5m_klines" / "SOLUSDT_5m.csv"
"""Expected path to raw 5-minute kline CSV data file."""

ANALYSIS_DIR = PROJECT_ROOT / "analysis"
"""Output directory for all analysis results (features, events, stats)."""

CHART_DIR = PROJECT_ROOT / "charts"
"""Output directory for generated HTML chart files."""

# =============================================================================
# TIMEFRAME CONVERSION UTILITIES
# =============================================================================

TF_TO_PANDAS = {
    "5m": "5min",
    "15m": "15min",
    "1h": "1h",
    "4h": "4h",
}
"""
Mapping from timeframe strings to pandas resampling frequencies.

Used by resample.py to convert base 5m data into higher timeframes.
"""

EXPECTED_5M_PER_TF = {
    "5m": 1,
    "15m": 3,
    "1h": 12,
    "4h": 48,
}
"""
Expected number of 5m candles per higher timeframe candle.

Used for:
    - Validating resampled data integrity
    - Identifying incomplete HTF candles
    - Calculating member_count during aggregation
"""

# =============================================================================
# EVENT LABEL CLASSIFICATIONS
# =============================================================================

EVENT_LABELS = [
    "extreme_buy",
    "extreme_sell",
    "high_balanced",
    "high_activity",
]
"""
List of significant event labels for extraction and review.

These labels identify candles worthy of manual analysis:
    - extreme_buy: Exceptional buying pressure with volume confirmation
    - extreme_sell: Exceptional selling pressure with volume confirmation
    - high_balanced: High volume with balanced two-sided activity
    - high_activity: Elevated activity without clear directional bias

Excluded labels (not considered 'events'):
    - warmup: Insufficient historical data for percentile calculation
    - normal: Baseline activity levels
    - increased_activity: Moderately elevated but not significant
"""
