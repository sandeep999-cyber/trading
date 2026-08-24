# Extreme Event Summary (v1.1 rule C-v1)

Rule: extreme := volume_pct >= volume_confirmation AND side_volume_pct >= P
AND dominance >= D, with per-timeframe parameters from EXTREME_RULES.

| timeframe | rule (P / D / volconf) | valid rows | ext_buy | buy rate % | ext_sell | sell rate % |
|---|---|---|---|---|---|---|
| 5m | 95 / 0.65 / 75 | 105208 | 522 | 0.4962 | 777 | 0.7385 |
| 15m | 90 / 0.58 / 75 | 34936 | 385 | 1.102 | 710 | 2.0323 |
| 1h | 88 / 0.55 / 75 | 8584 | 44 | 0.5126 | 159 | 1.8523 |
| 4h | 90 / 0.52 / 75 | 1996 | 13 | 0.6513 | 61 | 3.0561 |

Historical note: under the legacy v1 product-score rule all of these
counts were 0 (see git tag v1-locked and rule_change_v1.1.md).
