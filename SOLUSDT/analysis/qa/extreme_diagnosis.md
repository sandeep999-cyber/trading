# Extreme Event Diagnosis

## Why zero extreme events occur under the locked definition

Locked extreme rule (per side): side_activity_score >= 90 AND volume_pct >= 75 AND side_percentage >= 0.60.

Mathematical constraint: side_activity_score = side_volume_pct x side_percentage, with
side_volume_pct <= 100 and side_percentage <= 1.0. Therefore score >= 90 requires
side_percentage >= 90 / side_volume_pct >= 0.90 even when side_volume_pct is exactly 100.
The effective dominance floor is 0.90, not the configured 0.60.

Additionally, side_volume_pct near 100 AND dominance near 1.0 must co-occur with
total volume_pct >= 75, which makes the joint event extremely rare in practice.

## Per-timeframe statistics (post-warmup)

| timeframe | candles_after_warmup | max_buy_score | max_sell_score | buy_p99 | buy_p999 | sell_p99 | sell_p999 | max_buy_percentage | max_sell_percentage | n_buy_dom_ge_090 | n_sell_dom_ge_090 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 5m | 105208 | 84.92 | 83.56 | 62.31 | 71.18 | 63.95 | 72.49 | 0.8747 | 0.8851 | 0 | 0 |
| 15m | 34936 | 76.02 | 70.36 | 55.98 | 61.83 | 58.39 | 64.45 | 0.8747 | 0.7823 | 0 | 0 |
| 1h | 8584 | 60.86 | 61.23 | 51.42 | 55.93 | 54.23 | 58.09 | 0.6348 | 0.6585 | 0 | 0 |
| 4h | 1996 | 53.08 | 55.57 | 49.54 | 52.38 | 51.85 | 55.09 | 0.5599 | 0.5845 | 0 | 0 |

### Joint-condition counts

| timeframe | n_buy_pct_ge_95_and_dom_ge_080 | n_sell_pct_ge_95_and_dom_ge_080 | n_volpct_ge_75_and_buy_score_ge_80 | n_volpct_ge_75_and_sell_score_ge_80 | n_buy_dom_ge_060_and_volpct_ge_75 | n_sell_dom_ge_060_and_volpct_ge_75 | n_buy_dom_ge_080_and_volpct_ge_75 | n_sell_dom_ge_080_and_volpct_ge_75 | n_buy_dom_ge_090_and_volpct_ge_75 | n_sell_dom_ge_090_and_volpct_ge_75 |
|---|---|---|---|---|---|---|---|---|---|---|
| 5m | 8 | 10 | 6 | 5 | 3355 | 4720 | 12 | 15 | 0 | 0 |
| 15m | 0 | 0 | 0 | 0 | 312 | 630 | 0 | 0 | 0 | 0 |
| 1h | 0 | 0 | 0 | 0 | 1 | 13 | 0 | 0 | 0 | 0 |
| 4h | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Conclusion

The score product form caps achievable scores: with dominance d and side-volume percentile p,
score = p x d <= 100d. The locked threshold of 90 therefore implies d >= 0.90 regardless of the
configured 0.60 dominance gate. Candles satisfying dominance >= 0.90 together with volume_pct >= 75
(the region where extremes could fire) are counted above per timeframe; they are effectively absent
in this dataset, so zero extreme events is mathematically consistent, not a pipeline bug.
