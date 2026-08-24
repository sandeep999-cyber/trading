# SOLUSDT Market Activity Pipeline — QA Audit Report

Audit run: 2026-08-24T11:28:23+00:00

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
| F | Labels and events | 32 | 32 | 0 | 0 | 0 |
| G | Higher-TF context merge | 10 | 10 | 0 | 0 | 0 |
| H | Overlay correctness | 12 | 12 | 0 | 0 | 0 |
| I | Chart existence and content | 6 | 6 | 0 | 0 | 0 |
| J | Forward returns isolation | 9 | 9 | 0 | 0 | 0 |
| K | Extreme event diagnosis | 4 | 4 | 0 | 0 | 0 |
| L | Threshold sensitivity table (legacy v1 diagnostic) | 1 | 1 | 0 | 0 | 0 |
| M | Event count sanity | 9 | 9 | 0 | 0 | 0 |
| N | Post-change v1.1 verification | 23 | 21 | 0 | 0 | 2 |
| **Total** | | **199** | **196** | **0** | **0** | **3** |

## 4. Failed checks

None.

## 5. Extreme events under v1.1 rule (C-v1)

Extreme labels now follow the separate-condition per-timeframe rule in
`EXTREME_RULES` (see `analysis/qa/rule_change_v1.1.md`). Before/after:

| timeframe | v1 buy | v1 sell | v1.1 buy | v1.1 buy rate % | v1.1 sell | v1.1 sell rate % |
|---|---|---|---|---|---|---|
| 5m | 0 | 0 | 522 | 0.4962 | 777 | 0.7385 |
| 15m | 0 | 0 | 385 | 1.102 | 710 | 2.0323 |
| 1h | 0 | 0 | 44 | 0.5126 | 159 | 1.8523 |
| 4h | 0 | 0 | 13 | 0.6513 | 61 | 3.0561 |

Scores, panels, and all other labels are unchanged; only extreme labeling moved.
Full statistics: see `analysis/qa/extreme_diagnosis.md`.

## 6. Rule parameters and diagnostics

| timeframe | side_volume_pct >= | dominance >= | volume_confirmation >= |
|---|---|---|---|
| 5m | 95 | 0.65 | 75 |
| 15m | 90 | 0.58 | 75 |
| 1h | 88 | 0.55 | 75 |
| 4h | 90 | 0.52 | 75 |

`analysis/qa/extreme_threshold_sensitivity.csv` is retained as a legacy v1
product-rule diagnostic (336 combinations); it no longer describes production behavior.

## 7. Final verdict

Checks run: 199. Passed: 196. Failed: 0. Warnings: 0.

All structural, mathematical, and consistency checks passed under the
v1.1 extreme rule (C-v1). Score columns verified bit-identical to the v1
snapshot; only extreme labeling changed.

QA PASS