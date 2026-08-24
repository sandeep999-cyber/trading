# SOLUSDT Market Activity Pipeline — QA Audit Report

Audit run: 2026-08-24T10:51:32+00:00

## 1. Project summary

Multi-timeframe market activity indicator for SOLUSDT. Base 5m klines for full-year 2024
are resampled to 15m/1h/4h. Each timeframe computes rolling-percentile volume metrics against
the previous 200 same-timeframe candles (current candle excluded), derives buy/sell activity
scores from side-volume percentile x taker dominance, labels activity tiers under locked
thresholds, extracts review events with forward returns, attaches higher-TF context to 5m
events without look-ahead, builds 5m overlays inside higher-TF candles, and renders static HTML charts.

## 2. Dataset summary

- Raw 5m rows: 105408 (2024-01-01 00:00 to 2024-12-31 23:55 UTC)
- Timeframes: 5m=105408, 15m=35136, 1h=8784, 4h=2196
- 5m events: 27793; context file rows: 27793
- Validation: 0 negative volumes, 0 taker_buy>volume, 0 inverted candles

## 3. QA checks table

| Section | Description | Checks | Pass | Fail | Warn | Info |
|---|---|---|---|---|---|---|
| A | File structure and output existence | 24 | 24 | 0 | 0 | 0 |
| B | Raw 5m data integrity | 11 | 10 | 0 | 0 | 1 |
| C | Resampling integrity | 9 | 9 | 0 | 0 | 0 |
| D | Percentile engine correctness | 21 | 21 | 0 | 0 | 0 |
| E | Feature math | 28 | 28 | 0 | 0 | 0 |
| F | Labels and events | 28 | 28 | 0 | 0 | 0 |
| G | Higher-TF context merge | 10 | 10 | 0 | 0 | 0 |
| H | Overlay correctness | 12 | 12 | 0 | 0 | 0 |
| I | Chart existence and content | 6 | 6 | 0 | 0 | 0 |
| J | Forward returns isolation | 9 | 9 | 0 | 0 | 0 |
| K | Extreme event diagnosis | 4 | 4 | 0 | 0 | 0 |
| L | Threshold sensitivity table | 1 | 1 | 0 | 0 | 0 |
| M | Event count sanity | 8 | 8 | 0 | 0 | 0 |
| **Total** | | **171** | **170** | **0** | **0** | **1** |

## 4. Failed checks

None.

## 5. Extreme event diagnosis

Zero `extreme_buy` / `extreme_sell` events across all timeframes is mathematically forced by the locked scoring formula:

```text
buy_activity_score = taker_buy_volume_pct x buy_percentage
taker_buy_volume_pct <= 100, buy_percentage <= 1.0
=> score >= 90 requires buy_percentage >= 90 / taker_buy_volume_pct >= 0.90
   (even at a perfect percentile of 100)
```

So despite the configured dominance gate of 0.60, the effective requirement is dominance >= 0.90
while simultaneously volume_pct >= 75. Joint counts of that region per timeframe (post-warmup):

| timeframe | dom>=0.90 & vp>=75 (buy) | dom>=0.90 & vp>=75 (sell) | max buy score | max sell score |
|---|---|---|---|---|
| 5m | 0 | 0 | 84.92 | 83.56 |
| 15m | 0 | 0 | 76.02 | 70.36 |
| 1h | 0 | 0 | 60.86 | 61.23 |
| 4h | 0 | 0 | 53.08 | 55.57 |

Full statistics: see `analysis/qa/extreme_diagnosis.md`.

## 6. Threshold sensitivity highlights

Alternative rule combinations that would produce nonzero extreme counts on 5m (locked values unchanged):

| side | score >= | dom >= | events | rate % |
|---|---|---|---|---|
| buy | 60 | 0.55 | 1594 | 1.5151 |
| sell | 60 | 0.55 | 2292 | 2.1785 |
| buy | 60 | 0.60 | 1594 | 1.5151 |
| sell | 60 | 0.60 | 2292 | 2.1785 |
| buy | 60 | 0.65 | 995 | 0.9457 |
| sell | 60 | 0.65 | 1428 | 1.3573 |
| buy | 60 | 0.70 | 336 | 0.3194 |
| sell | 60 | 0.70 | 531 | 0.5047 |
| buy | 60 | 0.80 | 12 | 0.0114 |
| sell | 60 | 0.80 | 15 | 0.0143 |
| buy | 65 | 0.55 | 504 | 0.4791 |
| sell | 65 | 0.55 | 769 | 0.7309 |

Full table: `analysis/qa/extreme_threshold_sensitivity.csv` (all timeframes, 336 combinations).

Notable lowest-threshold combos per timeframe:
- 5m buy score>=60 dom>=0.55: 1594 events (1.5151%)
- 5m sell score>=60 dom>=0.55: 2292 events (2.1785%)
- 5m buy score>=60 dom>=0.60: 1594 events (1.5151%)
- 15m buy score>=60 dom>=0.55: 83 events (0.2376%)
- 15m sell score>=60 dom>=0.55: 198 events (0.5668%)
- 15m buy score>=60 dom>=0.60: 83 events (0.2376%)
- 1h buy score>=60 dom>=0.55: 1 events (0.0116%)
- 1h sell score>=60 dom>=0.55: 4 events (0.0466%)

## 7. Final verdict

Checks run: 171. Passed: 170. Failed: 0. Warnings: 0.

All structural, mathematical, and consistency checks passed. The zero-extreme finding
is a property of the locked scoring definition, documented above, not an implementation bug.

QA PASS