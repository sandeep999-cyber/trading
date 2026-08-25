# SOLUSDT Market Activity Indicator

A professional-grade market analysis pipeline for detecting unusual trading activity across multiple timeframes using rolling percentile-based volume analysis.

## Overview

This system analyzes SOLUSDT (Solana/USDT) candlestick data to identify periods of abnormal market activity by comparing current volume patterns against historical baselines. The core innovation is **look-ahead bias prevention**: each candle's activity is measured against the previous 200 candles, excluding itself from its own baseline calculation.

## Key Features

- **Multi-Timeframe Analysis**: Simultaneously analyzes 5m, 15m, 1h, and 4h timeframes
- **Look-Ahead Bias Prevention**: Rolling percentiles exclude current candle from baseline
- **Activity Classification**: Seven-level hierarchy from "warmup" to "extreme_buy/sell"
- **Directional Detection**: Separates buying pressure from selling pressure
- **Balanced Activity Recognition**: Identifies high-volume two-sided interest
- **Interactive Visualizations**: HTML charts with Plotly for manual pattern review
- **Comprehensive QA Audit**: 199 automated validation checks

## Installation

```bash
# No external dependencies beyond standard scientific Python stack
pip install pandas numpy plotly
```

## Quick Start

**⚡ New User?** See the complete [Run Guide](../RUN_GUIDE.md) for step-by-step instructions.

```python
# Run the complete analysis pipeline
cd SOLUSDT/src
python run_pipeline.py
```

This executes the full workflow:
1. Load raw 5m kline data
2. Resample to 15m, 1h, 4h timeframes
3. Calculate rolling percentile features
4. Label activity patterns
5. Generate statistics and event exports
6. Build overlay tables for multi-timeframe context

## Project Structure

```
SOLUSDT/
├── data/
│   └── 5m_klines/
│       └── SOLUSDT_5m.csv          # Raw input data (required)
├── src/
│   ├── config.py                   # Configuration constants
│   ├── load_data.py                # Data loading & validation
│   ├── resample.py                 # Timeframe aggregation
│   ├── calculate_features.py       # Rolling percentile calculations
│   ├── detect_activity.py          # Activity labeling logic
│   ├── overlay.py                  # Multi-timeframe overlays
│   ├── generate_chart.py           # HTML chart generation
│   ├── run_pipeline.py             # Main pipeline orchestrator
│   └── qa_audit.py                 # Quality assurance tests
├── analysis/                       # Output directory
│   ├── 5m/, 15m/, 1h/, 4h/        # Per-timeframe results
│   │   ├── activity_features.csv   # All calculated features
│   │   ├── activity_events.csv     # Filtered significant events
│   │   └── activity_stats.json     # Summary statistics
│   └── qa/                         # Audit reports
└── charts/                         # Interactive HTML visualizations
    ├── dashboard.html              # Multi-timeframe view
    ├── index.html                  # Navigation page
    └── {tf}/market_activity.html   # Individual timeframe charts
```

## Activity Labels

The system classifies each candle into one of seven categories:

| Label | Priority | Description |
|-------|----------|-------------|
| `extreme_buy` | Highest | Exceptional buying pressure with volume confirmation |
| `extreme_sell` | Highest | Exceptional selling pressure with volume confirmation |
| `high_balanced` | High | High volume with balanced two-sided activity (|imbalance| ≤ 0.20) |
| `high_activity` | Medium-High | Significantly elevated activity (score ≥ 75) |
| `increased_activity` | Medium | Moderately elevated activity (score ≥ 50) |
| `normal` | Low | Baseline activity levels |
| `warmup` | N/A | Insufficient history for percentile calculation (first 200 candles) |

### Extreme Detection Rules (v1.1)

**Extreme Buy:**
- Total volume percentile ≥ 75% (top 25% by volume)
- Taker buy volume percentile ≥ side_volume_pct (timeframe-dependent)
- Buy percentage ≥ dominance threshold (52-65% depending on TF)

**Extreme Sell:**
- Total volume percentile ≥ 75% (top 25% by volume)
- Taker sell volume percentile ≥ side_volume_pct (timeframe-dependent)
- Sell percentage ≥ dominance threshold (52-65% depending on TF)

Per-timeframe thresholds:
- **5m**: Strictest (side=95%, dominance=0.65)
- **15m**: Moderate (side=90%, dominance=0.58)
- **1h**: Relaxed (side=88%, dominance=0.55)
- **4h**: Most relaxed (side=90%, dominance=0.52)

## Configuration

Edit `src/config.py` to customize:

```python
WINDOW = 200                    # Rolling baseline length
INCREASED_SCORE = 50.0          # Threshold for increased_activity
HIGH_SCORE = 75.0               # Threshold for high_activity
HIGH_BALANCED_VOLUME_PCT = 90.0 # Volume %ile for high_balanced
BALANCED_IMBALANCE = 0.20       # Max imbalance for balanced label
DROP_INCOMPLETE = True          # Drop incomplete HTF candles
CHART_DEFAULT_SPAN = "7D"       # Default chart display window
```

## Input Data Format

Expected CSV columns (case-insensitive, aliases supported):

| Column | Aliases | Description |
|--------|---------|-------------|
| `open_time` | time, timestamp | Candle open (UTC epoch ms or ISO string) |
| `open` | - | Opening price |
| `high` | - | Highest price |
| `low` | - | Lowest price |
| `close` | - | Closing price |
| `volume` | - | Total trading volume |
| `taker_buy_volume` | taker_buy_base_asset_volume | Volume from market buys |
| `number_of_trades` | trades, count | Trade count in candle |

## Output Files

### activity_features.csv
Complete feature set for every candle:
- OHLCV data
- Rolling percentiles (volume_pct, buy_volume_pct, sell_volume_pct)
- Activity scores (total, buy, sell)
- Price context (return, range, close_location)
- Activity label

### activity_events.csv
Filtered subset containing only significant events (extreme_buy, extreme_sell, high_balanced, high_activity) with forward returns for manual review.

### activity_stats.json
Summary statistics including label counts and rule configuration.

## Quality Assurance

Run the QA audit to verify pipeline integrity:

```bash
python qa_audit.py
```

Checks include:
- File existence and completeness
- Timestamp parsing and sorting
- Aggregation accuracy verification
- Percentile rank unit tests
- Label assignment validation
- Look-ahead bias prevention confirmation

## Visualization

Open `charts/index.html` in a browser to access:
- **Dashboard**: Aligned multi-timeframe view
- **Individual Charts**: Detailed single-timeframe views with:
  - Candlestick price panel with event markers
  - Volume percentile indicator
  - Taker buy/sell volume bars
  - Activity score overlays

## API Usage

```python
from load_data import load_klines
from resample import resample_to_tf
from calculate_features import add_activity_features
from detect_activity import label_activity, extract_events

# Load and process data
raw = load_klines("path/to/data.csv")
df_5m = resample_to_tf(raw, "5m")
df_featured = add_activity_features(df_5m, window=200)
df_labeled = label_activity(df_featured, "5m")
events = extract_events(df_labeled)

# Analyze results
print(events.groupby('activity_label').size())
print(f"Average return after extreme_buy: {events[events['activity_label']=='extreme_buy']['return_next_3'].mean()}")
```

## Important Notes

⚠️ **Research Tool Only**: This system is designed for market research and pattern analysis. It does NOT generate trading signals or recommendations.

⚠️ **Forward Returns**: Included purely for manual pattern review. Not validated for predictive power and should not be used for strategy development without further research.

⚠️ **Data Requirements**: Requires clean, continuous 5m kline data with accurate taker buy volume information. Gaps or errors in source data will affect results.

## License

MIT License - See LICENSE file for details.

## Contributing

Contributions welcome! Please ensure all changes pass the QA audit before submitting.
