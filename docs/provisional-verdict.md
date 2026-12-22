# Provisional verdict (2026-12-22): "V3 cannot be satisfied, insufficient trades"

**Status: PROVISIONAL, pending V1.** The primary arm of the v2.1 amendment is left blank; nothing here is signed. Counts only: no P&L, expectancy or drawdown was computed anywhere.

## What the spec needs
About 67 trades a year pooled across the universe in years 1-3 (200 total, V2) and 75 a year in years 4-5 (150 total, V3), plus the profit tests, which only matter once there are enough trades.

## What was tested
- The full engine as specified (v2.0 defaults, OANDA retail quotes, real bias) over five years on the eight instruments plus GBPJPY: arm A1 (M5 for EURUSD, GBPUSD and GBPJPY, M15 for the rest), arm A2 (M15 for all) and candidate sets (gold on M15, GBPJPY and USDJPY on H1).
- Years 1-3 (to 2024-12-14) were used for every decision. Years 4-5 were run once as totals only (0 orders, 0 fills) and not otherwise looked at.
- Three pre-registered sensitivities on years 1-3: permissive dollar mode (S1), `bias_threshold` 2 (S2), both (S3). ECN costs (assumed, unconfirmed) as a separate column.
- Result: **0 fills a year in every arm and every setting, against 67.** Opening the bias gate roughly doubled the setups that got armed and confirmed (249 to 587 across all combinations), but only 7 (baseline) to 19 (S3) ever got past the cost gate, and all but one of those died at the conviction-score floor. The one order placed (S3, arm A2) never filled.

## Where the G10 passers died (existing outputs, counts only)
| setting | passed G10 | died at score floor | order placed | filled |
|---|---|---|---|---|
| baseline | 7 | 7 | 0 | 0 |
| S1 | 12 | 12 | 0 | 0 |
| S2 | 10 | 10 | 0 | 0 |
| S3 | 19 | 18 | 1 | 0 |

No setup died at reward-to-risk (G8) after passing G10: in this engine G8 is checked before G10, so G8 removed 83 to 196 setups earlier (baseline 83, S3 196). For the baseline seven, the score breakdown shows 4 classed HRLR (floor 80) and 3 against the floor of 60; 6 of 7 carried the obstructed-path penalty. What happened to the single S3 order after placement is not recorded in the outputs (it did not fill); finding out would need a new run, which was not done.

## What was NOT tested (limits of this verdict)
- **H1 was tried on only two pairs** (GBPJPY and USDJPY). Other pairs on H1, or H4, were not run.
- **Score floors** (60, and 80 in high-resistance environments) were never varied, and neither was the path-obstruction penalty (the owner decided to leave it as is; logged as an open design question).
- Other bias thresholds (4), `dxy_bias_threshold`, stop buffer, order expiry and the other [E] parameters were not varied. No [G] bound, G10 included, was touched.
- Instruments beyond the nine, other venues' real costs (ECN numbers are assumptions) and any intraday-management changes.
- The cascade itself is not yet validated: V1 (the 20 hand-labelled setups) has not run.

## What would overturn the verdict
1. **V1 finds detection bugs** that were suppressing setups (for example sweeps, displacements or entry arrays the engine misses or kills wrongly). The funnel and sensitivities would then be rerun and re-pooled.
2. **A signed v2.1 amendment** that redefines the strategy in a way that structurally raises trade count (a much wider universe, or wide-stop timeframes shown by feasibility counts on years 1-3), pre-registered before any run. The data so far gives no sign these close a gap of 20 times or more.
3. **Real venue costs** (a confirmed broker with materially lower cost per R than the assumed ECN figures) shown on years 1-3 counts.
Any of these needs the owner's signature and decisions on years 1-3 counts only; none of them should use P&L or years 4-5.
