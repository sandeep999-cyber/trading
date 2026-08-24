from pathlib import Path

SYMBOL = "SOLUSDT"
BASE_TF = "5m"
TIMEFRAMES = ["5m", "15m", "1h", "4h"]

# Rolling baseline length per timeframe.
# For each candle, compare against the previous 200 candles of that timeframe.
WINDOW = 200

# Activity score thresholds.
INCREASED_SCORE = 50.0
HIGH_SCORE = 75.0
EXTREME_SCORE = 90.0

# High balanced activity threshold.
HIGH_BALANCED_VOLUME_PCT = 90.0

# Extreme buy/sell must also have meaningful total volume.
# Legacy v1 constant. Kept for reference only; superseded by
# volume_confirmation inside EXTREME_RULES below.
VOLUME_CONFIRMATION = 75.0

# Extreme buy/sell dominance threshold.
# Legacy v1 constant. Kept for reference only; the extreme label rule
# is now driven by EXTREME_RULES below (v1.1, rule C-v1).
DOMINANCE_THRESHOLD = 0.60

# Balanced activity threshold.
BALANCED_IMBALANCE = 0.20

# v1.1 extreme label rule: per-timeframe separate-condition definition.
# extreme_buy  := volume_pct >= volume_confirmation
#             and taker_buy_volume_pct >= side_volume_pct
#             and buy_percentage >= dominance
# extreme_sell := volume_pct >= volume_confirmation
#             and taker_sell_volume_pct >= side_volume_pct
#             and sell_percentage >= dominance
EXTREME_RULE_VERSION = "C-v1"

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

# Forward returns are only for manual review, not trading rules.
FORWARD_RETURN_BARS = [1, 3, 6, 12]

# Drop incomplete higher-TF candles for historical analysis.
DROP_INCOMPLETE = True

# Build 5m overlay tables for higher timeframes.
OVERLAY_ON_HTF = True

# Default visible chart span.
CHART_DEFAULT_SPAN = "7D"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_KLINE_PATH = PROJECT_ROOT / "data" / "5m_klines" / "SOLUSDT_5m.csv"
ANALYSIS_DIR = PROJECT_ROOT / "analysis"
CHART_DIR = PROJECT_ROOT / "charts"

TF_TO_PANDAS = {
    "5m": "5min",
    "15m": "15min",
    "1h": "1h",
    "4h": "4h",
}

EXPECTED_5M_PER_TF = {
    "5m": 1,
    "15m": 3,
    "1h": 12,
    "4h": 48,
}

EVENT_LABELS = [
    "extreme_buy",
    "extreme_sell",
    "high_balanced",
    "high_activity",
]
