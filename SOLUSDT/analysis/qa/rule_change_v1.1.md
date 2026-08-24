# Rule Change v1.1 — Extreme Label Redefinition (Option C)

```text
extreme_rule_version: C-v1

extreme_rule:
  5m:  {side_volume_pct: 95.0, dominance: 0.65, volume_confirmation: 75.0}
  15m: {side_volume_pct: 90.0, dominance: 0.58, volume_confirmation: 75.0}
  1h:  {side_volume_pct: 88.0, dominance: 0.55, volume_confirmation: 75.0}
  4h:  {side_volume_pct: 90.0, dominance: 0.52, volume_confirmation: 75.0}
```

## Old rule (v1, locked at git tag `v1-locked`)

```text
extreme_buy  := buy_activity_score  >= 90
            and volume_pct >= 75
            and buy_percentage  >= 0.60

extreme_sell := sell_activity_score >= 90
            and volume_pct >= 75
            and sell_percentage >= 0.60
```

with `buy_activity_score = taker_buy_volume_pct x buy_percentage`.

Because the product form forces `dominance >= 0.90` whenever `score >= 90`,
the v1 rule produced zero extreme events on every timeframe in the
full-year 2024 dataset (see analysis/qa/extreme_diagnosis.md).

## New rule (v1.1, C-v1)

For each timeframe TF:

```text
extreme_buy  := valid
            and volume_pct             >= EXTREME_RULES[TF]["volume_confirmation"]
            and taker_buy_volume_pct   >= EXTREME_RULES[TF]["side_volume_pct"]
            and buy_percentage         >= EXTREME_RULES[TF]["dominance"]

extreme_sell := valid
            and volume_pct              >= EXTREME_RULES[TF]["volume_confirmation"]
            and taker_sell_volume_pct   >= EXTREME_RULES[TF]["side_volume_pct"]
            and sell_percentage         >= EXTREME_RULES[TF]["dominance"]
```

Label priority order is unchanged (extremes still override all other labels).

## Reason for change

The multiplicative v1 definition was mathematically incapable of firing:
score = percentile x dominance capped at 100x dominance implies a de-facto
90% dominance floor, while realized taker dominance compresses toward 0.5
as candles aggregate (4h all-year max dominance = 0.551). The separate-
condition definition keeps the same intent — "unusually high side-volume
AND clearly one-sided flow" — while letting each timeframe's percentile
leg adapt to its own regime.

## Before/after event counts (full-year 2024)

| TF | valid rows | v1 ext_buy | v1 ext_sell | v1.1 ext_buy | v1.1 buy rate | v1.1 ext_sell | v1.1 sell rate |
|----|-----------|------------|-------------|--------------|---------------|---------------|----------------|
| 5m  | 105,208 | 0 | 0 |   522 | 0.496% |   777 | 0.739% |
| 15m |  34,936 | 0 | 0 |   385 | 1.102% |   710 | 2.032% |
| 1h  |   8,584 | 0 | 0 |    44 | 0.513% |   159 | 1.852% |
| 4h  |   1,996 | 0 | 0 |    13 | 0.651% |    61 | 3.056% |

Notes:
- Per-timeframe total event counts are conserved vs v1 (each new extreme
  label converted exactly one prior high_activity/high_balanced row),
  e.g. 5m events remain 27,793.
- 4h sell rate (3.06%) sits above the informal 0.1–2% target band; this
  is accepted for v1.1 because taker-sell dominance spikes are structurally
  stronger on crypto dumps and the alternative (raising dominance to 0.55)
  collapses buy-side counts to near zero.

## Semantic warning

This changes the semantic definition of "extreme". Under v1 an extreme
meant "product-score >= 90" (effectively impossible); under v1.1 it means
"side-volume in the top P% of its own timeframe history AND flow dominant
by D". Historical comparisons between v1 outputs and v1.1 outputs are not
like-for-like.

## What did NOT change

- Percentile engine, resampling, feature math, activity scores
- All score columns (verified bit-identical against the v1 snapshot by QA)
- high_balanced / high_activity / increased_activity / normal / warmup rules
- Overlay logic, higher-TF context merge, forward returns
- Charts and panels (only event markers gain extreme dots)
