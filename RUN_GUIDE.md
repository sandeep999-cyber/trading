# How to Run SOLUSDT Market Activity Indicator

## Prerequisites

- Python 3.8+
- Required packages: `pandas`, `numpy`, `plotly`

```bash
pip install pandas numpy plotly
```

## Step 1: Obtain Market Data

The pipeline requires 5-minute kline (candlestick) data for SOLUSDT. You need to download this data first.

### Option A: Download from Binance Vision (Recommended)

Binance provides free historical data at https://data.binance.vision/

**For Windows (PowerShell):**
```powershell
# Navigate to workspace directory
cd C:\path\to\workspace

# Download 5m data for all months in 2024
.\dl_klines.ps1 5m
```

**For Linux/Mac (Manual Download):**
```bash
# Create data directory
mkdir -p /workspace/SOLUSDT/data/5m_klines

# Download monthly zip files (example for January 2024)
wget https://data.binance.vision/data/futures/um/monthly/klines/SOLUSDT/5m/SOLUSDT-5m-2024-01.zip -P /workspace/SOLUSDT/data/5m_klines/

# Extract CSV files
unzip /workspace/SOLUSDT/data/5m_klines/SOLUSDT-5m-2024-*.zip -d /workspace/SOLUSDT/data/5m_klines/
```

### Option B: Use Existing Data

If you already have kline data, place it at:
```
/workspace/SOLUSDT/data/5m_klines/SOLUSDT_5m.csv
```

**Required CSV columns:**
- `open_time` (or `time`, `timestamp`)
- `open`, `high`, `low`, `close`
- `volume`
- `taker_buy_volume` (or `taker_buy_base_asset_volume`)
- `number_of_trades` (or `trades`, `count`)

## Step 2: Combine Monthly Files (if needed)

If you downloaded multiple monthly files, combine them into one:

```python
import pandas as pd
from pathlib import Path
import glob

data_dir = Path("/workspace/SOLUSDT/data/5m_klines")
csv_files = sorted(glob.glob(str(data_dir / "*.csv")))

# Read and concatenate all CSVs
dfs = [pd.read_csv(f) for f in csv_files]
combined = pd.concat(dfs, ignore_index=True)

# Remove duplicates and sort by time
combined = combined.drop_duplicates(subset=['open_time']).sort_values('open_time')

# Save combined file
combined.to_csv(data_dir / "SOLUSDT_5m.csv", index=False)
print(f"Combined {len(combined)} candles")
```

## Step 3: Run the Pipeline

```bash
cd /workspace/SOLUSDT/src
python run_pipeline.py
```

This will:
1. Load raw 5m kline data
2. Resample to 15m, 1h, 4h timeframes
3. Calculate rolling percentile features (200-candle baseline)
4. Label activity patterns (extreme, high, increased, normal)
5. Generate output files in `/workspace/SOLUSDT/analysis/`

**Expected output:**
```
Finished 5m: XXXXX rows, XXXX events
Finished 15m: XXXXX rows, XXXX events
Finished 1h: XXXXX rows, XXXX events
Finished 4h: XXXXX rows, XXXX events
Pipeline complete.
```

## Step 4: View Results

### A. Check Statistics

View summary statistics for each timeframe:

```bash
# 5m stats
cat /workspace/SOLUSDT/analysis/5m/activity_stats.json

# 15m stats
cat /workspace/SOLUSDT/analysis/15m/activity_stats.json

# etc.
```

Example output:
```json
{
  "timeframe": "5m",
  "label_counts": {
    "extreme_buy": 522,
    "extreme_sell": 777,
    "high_balanced": 1234,
    "high_activity": 5678,
    "increased_activity": 12345,
    "normal": 80000,
    "warmup": 200
  }
}
```

### B. Analyze Events CSV

Open the events files in Excel, Google Sheets, or any CSV viewer:

```
/workspace/SOLUSDT/analysis/5m/activity_events.csv
/workspace/SOLUSDT/analysis/15m/activity_events.csv
/workspace/SOLUSDT/analysis/1h/activity_events.csv
/workspace/SOLUSDT/analysis/4h/activity_events.csv
```

Key columns:
- `open_time`: Event timestamp
- `activity_label`: Type of activity detected
- `total_activity_score`: Overall activity intensity (0-100)
- `buy_score`: Buying pressure score
- `sell_score`: Selling pressure score
- `return_next_3`: Price return over next 3 candles (for review only)

### C. View Full Features

Complete feature set with all calculated metrics:

```
/workspace/SOLUSDT/analysis/5m/activity_features.csv
/workspace/SOLUSDT/analysis/15m/activity_features.csv
/workspace/SOLUSDT/analysis/1h/activity_features.csv
/workspace/SOLUSDT/analysis/4h/activity_features.csv
```

### D. Generate Charts (Optional)

To create interactive HTML visualizations:

```bash
cd /workspace/SOLUSDT/src
python generate_chart.py
```

This creates:
- `/workspace/SOLUSDT/charts/index.html` - Navigation page
- `/workspace/SOLUSDT/charts/dashboard.html` - Multi-timeframe view
- `/workspace/SOLUSDT/charts/5m/market_activity.html` - 5m detailed chart
- etc.

Open `charts/index.html` in your web browser to view interactive charts with:
- Candlestick price charts with event markers
- Volume percentile indicators
- Taker buy/sell volume bars
- Activity score overlays

## Step 5: Interpret Results

### Activity Labels Explained

| Label | Meaning | When to Pay Attention |
|-------|---------|----------------------|
| `extreme_buy` | Exceptional buying pressure | Potential breakout/bullish momentum |
| `extreme_sell` | Exceptional selling pressure | Potential breakdown/bearish momentum |
| `high_balanced` | High volume, balanced two-sided | Significant interest, direction unclear |
| `high_activity` | Elevated activity (score ≥75) | Above-normal market attention |
| `increased_activity` | Moderate elevation (score ≥50) | Worth monitoring |
| `normal` | Baseline activity | No special action needed |

### Multi-Timeframe Analysis

For strongest signals, look for **confluence across timeframes**:
- Example: `extreme_buy` on both 5m AND 15m = stronger signal
- Example: `extreme_sell` on 4h but `normal` on 5m = higher-timeframe dominance

Use the overlay files for cross-timeframe context:
```
/workspace/SOLUSDT/analysis/15m/overlay_from_5m.csv
/workspace/SOLUSDT/analysis/1h/overlay_from_5m.csv
/workspace/SOLUSDT/analysis/4h/overlay_from_5m.csv
```

## Troubleshooting

### Error: "FileNotFoundError: SOLUSDT_5m.csv"
**Solution:** Download the data first (see Step 1).

### Error: "Missing required column: taker_buy_volume"
**Solution:** Ensure your CSV has the correct column names. Check `load_data.py` for supported aliases.

### Error: "No events detected"
**Solution:** This could mean:
1. Data quality issues (check `data_validation.json`)
2. Very low volatility period
3. Incorrect threshold settings in `config.py`

### Pipeline runs but outputs are empty
**Solution:** 
1. Verify data has sufficient history (need 200+ candles for percentiles)
2. Check `data_validation.json` for data quality flags
3. Ensure timestamps are properly formatted (UTC, milliseconds or ISO)

## Configuration Options

Edit `/workspace/SOLUSDT/src/config.py` to customize:

```python
WINDOW = 200                    # Rolling baseline (candles)
INCREASED_SCORE = 50.0          # Threshold for "increased" label
HIGH_SCORE = 75.0               # Threshold for "high" label
HIGH_BALANCED_VOLUME_PCT = 90.0 # Volume %ile for balanced label
DROP_INCOMPLETE = True          # Remove incomplete HTF candles
```

## Next Steps

1. **Pattern Review**: Use the events CSV to manually review historical patterns
2. **Backtesting**: Export signals and test against your strategy
3. **Real-time Integration**: Adapt the pipeline for live data feeds
4. **Custom Alerts**: Build notification system for extreme events

---

**⚠️ Disclaimer**: This tool is for research and analysis only. It does NOT provide trading signals or financial advice. Always conduct your own research before making trading decisions.
