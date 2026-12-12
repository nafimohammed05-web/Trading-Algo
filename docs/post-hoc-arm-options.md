# POST-HOC: arm feasibility and options (DRAFT, counts only)

**Status: POST-HOC, DRAFT.** Written after the five-year real-bias funnel was run. Nothing here is signed. No expectancy, R or P&L was computed for any arm (spec 15.2/15.6). The v2.1 amendment below is draft-only until the owner signs it.

Source: `docs/gate-funnel-5y-real-bias-oanda.txt` (OANDA, 2021-12-15 to 2026-10-30, years 1-3 = to 2024-12-14, years 4-5 from 2024-12-15). ECN sensitivity was still running when this was written and is NOT included; update this note when it lands.

## 1. Requirement (owner-supplied spec 15)
V2 (years 1-3): >= 200 trades (~67/yr). V3 (years 4-5): >= 150 trades (~75/yr), plus expectancy/PF/drawdown/1.5x-spread tests that are moot without the sample.

## 2. Result, years 1-3, OANDA (decisions use this table only)
Pooled over all 14 instrument/timeframe combinations: 249 confirmed setups; 109 reached the G10 cost gate; 7 passed G10; all 7 then died at the conviction-score floor; **orders placed 0, fills 0**. Per arm (A1 as written, A2 M15-for-all, and the three XAUUSD/GBPJPY/USDJPY candidate sets) the projected fills are **0 per year against 67 required: not reachable (shortfall is unbounded, not a finite factor)**. Years 4-5 totals are also 0 fills and 0 orders for every arm; they were not used for any decision.

Binding stages (years 1-3, pooled): bias leaves few armed sessions (1,462 sweeps across all combos in years 1-3), G10 removes ~94% of setups that reach it (the 3-month study already showed stops of ~4-5 pips against a 1.5 pip spread), and the score floor removes the rest.


## 2b. Sanity check in progress (2026-12-12, INTERIM; no conclusion drawn)
The zero-fill result above is NOT yet treated as a finding. Diagnostics only (counts, no P&L, no default or [G] changes):
- **Regression passed.** The new five-year script, run on XAUUSD M15 OANDA, 1 May-1 Aug 2026 with forced long bias, reproduced the earlier 3-month numbers exactly: 22 sweeps, 8 confirmed, 4 orders placed, 3 score deaths, 7 G10 passes, 1 fill.
- **Real vs forced bias, same window:** real bias gave 4 armed sessions of 66, 3 sweeps and 0 confirmed setups; forced bias gave 22 sweeps and 8 confirmed. The setup loss happens at the bias gate (G2), not at G10.
- **Score floor was not the problem in the forced run (|B| = 4).** The 4 passes cleared the floor of 60 by 14-20 points. The 3 deaths had clear causes: two HRLR classifications (floor 80, environment -10) and one with no divergence plus the obstructed-path penalty (-12). A real |B| of 3 costs 2 bias points versus |B| = 4, so margin is not what blocks real-bias setups.
- **Still running / not yet read:** score breakdown for the 5 combinations with G10 passes (years 1-3 only), per-year funnel, |B|>=3 share per year and instrument, B1-B5 default checks, DXY / event / s_norm coverage for 2025-26 (wiring facts only). Resume: `bash scripts/sanity_resume.sh`.

## 4b. Additional option (POST-HOC, not selected): review the bias gate
**E. Is the bias gate too strict by design, or just doing its job?** Possible structural causes to measure (not to tune): components cancelling (B1 mean-reversion vs B2/B5 trend), B3 tracking the Asian range (position inside the range at the 02:00 freeze), and |B| >= 3 being needed out of a typical range of 0-6. Any change to `bias_threshold` or to the B components follows the same rule as every other option: decided on **years 1-3 feasibility counts only**, never on P&L or expectancy, and signed off by the owner. Nothing has been or will be tuned before that.

## 3. Verdict
Under spec v2.0 as written, with real bias, on OANDA retail quotes, **no arm can reach the V2 or V3 sample**. "V3: cannot be satisfied, insufficient trades" is a valid M5 verdict and is the current finding. Pooling more of the same instruments does not close a gap of this size: ~7 G10 passes in 3 years across 14 combinations would have to become ~200 fills (a ~30x or greater increase), and even those 7 produced no order.

## 4. Options (POST-HOC; none selected; none loosens G10 or any [G] bound)
- **A. Accept the verdict.** Record "V3: cannot be satisfied, insufficient trades" and stop M5 for this spec version. Zero further tuning.
- **B. v2.1: wider pooled universe.** Add instruments (e.g. further JPY/EUR/AUD crosses, other metals) to the traded set. Feasibility test = counts of fills per year per instrument, years 1-3 only. Honest expectation from section 3: needs an order-of-magnitude more *productive* instruments; the data above does not support that, so this is only worth running if the new instruments have structurally wider stops relative to spread (check cost share, not P&L).
- **C. v2.1: signal timeframe / entry construction.** Wider stops are the lever (cost share = spread/R). Candidates are higher signal timeframes (H1 for the JPY pairs, already counted above and also 0) or a different stop construction. This changes the strategy, not the count of instruments, and must be defined on feasibility only.
- **D. Venue.** ECN adds about one G10 pass in the 3-month study; expected not to change the verdict. Confirm when the ECN column finishes.

## 5. Draft v2.1 amendment (new primary arm) — NOT SIGNED
- Primary arm: <to be filled after the owner chooses A/B/C; instruments, TF_s per instrument, venue = OANDA retail>.
- Cost parameters: measured OANDA quotes; ECN remains a sensitivity column only.
- [G] parameters and G10 unchanged. No [E] parameter is changed unless named here with its range.
- Selection rule: arm chosen from years 1-3 feasibility counts only (fills/yr >= 67); years 4-5 untouched; no expectancy used.
- Sign-off: owner signature and date: ____________
