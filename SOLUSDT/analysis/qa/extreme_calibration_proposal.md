# Extreme Event Calibration Proposals

Baseline: full-year 2024 SOLUSDT. Denominators are post-warmup candles:
5m=105,208 | 15m=34,936 | 1h=8,584 | 4h=1,996.
All rates = share of post-warmup candles. Production code untouched.

## Structural finding (applies to every option)

Taker dominance compresses as candles aggregate (law of large numbers).
Conditional on volume_pct >= 75:

| TF | buy% q90 | buy% q99 | buy% max | sell% max |
|-----|---------|---------|----------|-----------|
| 5m  | 0.610   | 0.709   | 0.864    | 0.857     |
| 15m | 0.569   | 0.632   | 0.772    | 0.740     |
| 1h  | 0.532   | 0.575   | 0.634    | 0.641     |
| 4h  | 0.513   | 0.540   | 0.551    | 0.557     |

Consequence: any absolute dominance gate >= 0.60 can never fire on 4h
(all-year max is 0.551) and almost never on 1h. Any multiplicative
score = pct x dominance inherits the same ceiling.

---

## Option A — Keep formula, lower EXTREME_SCORE (dom >= 0.60, vol_pct >= 75 kept)

Rule change: EXTREME_SCORE 90 -> T. Nothing else moves.

| TF | T=60 buy | T=60 sell | T=62 buy | T=62 sell |
|----|----------|-----------|----------|-----------|
| 5m  | 1,594 (1.52%) | 2,292 (2.18%) | 1,050 (1.00%) | 1,524 (1.45%) |
| 15m |    83 (0.24%) |   198 (0.57%) |    32 (0.09%) |    94 (0.27%) |
| 1h  |     1 (0.01%) |     4 (0.05%) |     0 (0.00%) |     0 (0.00%) |
| 4h  |     0         |     0         |     0         |     0         |

Recommended: T=60 (global). 5m and 15m land inside the 0.1–2% band.

Pros:
- Minimal change; identical semantics, only the cutoff moves.
- No new columns, no chart/score changes beyond more markers.

Cons:
- 1h effectively dead (max possible score all year was 61.2); 4h
  structurally impossible (max 55.6). No T fixes this: T<=55 floods
  5m (>=3.2%/4.4%) while 4h stays at zero until T=50, which yields 0.

Changes indicator meaning: NO (same definition, looser cutoff).

---

## Option B — Keep formula, change DOMINANCE_THRESHOLD only (EXTREME_SCORE stays 90)

Rule change: DOMINANCE_THRESHOLD 0.60 -> {0.55, 0.60, 0.65, 0.70}.

Sensitivity-table result at score >= 90, all timeframes, all dominances:

| dominance | 5m buy | 5m sell | 15m | 1h | 4h |
|-----------|--------|---------|-----|-----|-----|
| 0.55–0.90 | 0 | 0 | 0 | 0 | 0 |

Mathematically inert: score = pct x dom <= 100 x dom forces
dom >= 0.90 whenever score >= 90, so the configured gate never binds.
Lowering it changes nothing; raising it changes nothing.

Verdict: FAILS the goal as a standalone change. Dominance only becomes
a live lever once the score threshold is also lowered — i.e. Option B
is only meaningful as "Option A + dominance tuning", e.g. T=62 with
D=0.65 halves 5m counts vs D=0.60 (1,050 -> ~500 range).

Changes indicator meaning: NO (but also produces no effect alone).

---

## Option C — Separate conditions instead of multiplication

Rule change (recommended variant):

```text
extreme_buy  := taker_buy_volume_pct  >= P  AND buy_percentage  >= D  AND volume_pct >= 75
extreme_sell := taker_sell_volume_pct >= P' AND sell_percentage >= D' AND volume_pct >= 75
```

Scores/panels stay exactly as they are; only the extreme LABEL rule changes.

### Global single-parameter attempts (no per-TF tuning)

| Pair | 5m b/s | 15m b/s | 1h b/s | 4h b/s |
|------|--------|---------|--------|--------|
| P=95 D=0.65 | 0.50/0.74% | 0.04/0.11% | 0/0 | 0/0 |
| P=90 D=0.58 | 3.05/4.05% | 1.10/2.03% | 0.08/0.32% | 0/0 |

One global pair cannot satisfy all four TFs because the 4h dominance
ceiling (0.551) sits far below the 5m scale. Per-timeframe D is required.

### Recommended per-timeframe parameterization

| TF | Rule | buy events | buy rate | sell events | sell rate |
|----|------|-----------|----------|-------------|-----------|
| 5m  | P=95, D=0.65 |   522 | 0.50% |   777 | 0.74% |
| 15m | P=90, D=0.58 |   385 | 1.10% |   710 | 2.03% |
| 1h  | P=88, D=0.55 |    44 | 0.51% |   159 | 1.85% |
| 4h  | P=90, D=0.52 |    13 | 0.65% |    61 | 3.06% |

Every TF now produces events inside or near the 0.1–2% band. The one
overshoot is 4h sell (3.1%): taker-sell dominance spikes are inherently
stronger on crypto dumps; tightening sell-only to D=0.55 gives
buy 0.05% / sell 0.40% if strict symmetry to the band is preferred.

Alternative C-variant tested (blended score w*pct+(1-w)*100*dom >= 90,
w=0.7): 5m 0.14/0.24% but 15m <=0.03%, 1h/4h = 0 — blends still demand
high absolute dominance, so they die on HTFs exactly like Options A/B.
Not recommended.

Pros:
- Only scheme that achieves the target on ALL timeframes.
- Percentile leg auto-adapts to each TF's regime; dominance leg keeps
  the "one-sided flow" requirement explicit and interpretable.
- Buy/sell, per-TF knobs stay decoupled and easy to reason about.

Cons:
- Changes the extreme definition (semantic change, see below).
- Two new calibrated constants per timeframe (P, D) instead of one.
- 4h needs D <= 0.55 forever due to its dominance ceiling; if future
  regimes shift dominance upward/downward the fixed gate may need review.

Changes indicator meaning: YES — "extreme" becomes "side-volume in the
top P% of its own history AND dominant flow", not "product-score >= 90".
Activity scores, percentiles, panels, and other labels are untouched;
only extreme_buy/extreme_sell labels, event tables, and overlay counts
gain rows.

---

## Comparison

| Criterion | A (T=60) | B (any) | C per-TF |
|-----------|----------|---------|----------|
| 5m in band       | yes        | no events | yes      |
| 15m in band      | yes        | no events | yes      |
| 1h in band       | below band | no events | yes      |
| 4h in band       | zero       | no events | yes/near |
| Semantic change  | none       | none      | yes      |
| New constants    | 1          | 1 (inert) | 2 per TF |

Recommendation: Option C if you want working extremes on every
timeframe and accept redefining "extreme"; Option A (T=60) if you want
zero semantic drift and can live with silent 1h/4h tiers.
