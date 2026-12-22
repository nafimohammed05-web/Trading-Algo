# POST-HOC: arm feasibility and options (DRAFT, counts only)

**Status: POST-HOC, DRAFT.** Written after the five-year real-bias funnel was run. Nothing here is signed. No expectancy, R or P&L was computed for any arm (spec 15.2/15.6). The v2.1 amendment below is draft-only until the owner signs it.

Source: `docs/gate-funnel-5y-real-bias-oanda.txt` (OANDA, 2021-12-15 to 2026-10-30, years 1-3 = to 2024-12-14, years 4-5 from 2024-12-15). ECN results are in section 2c (full combined table: `docs/gate-funnel-5y-real-bias.txt`).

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


## 2c. Checks completed 2026-12-15 (counts and wiring only; years 4-5 untouched)
**Regression:** passed (see 2b). **ECN, years 1-3, pooled over 14 combinations:** 1,455 sweeps, 248 confirmed, 142 reach G10, 20 pass G10, 1 order, 0 fills (OANDA: 1,462 / 249 / 109 / 7 / 0 / 0).

**Cross-tab by instrument (years 1-3, OANDA; `docs/cross-tab-armed-vs-funnel-y13.txt`).** "Armed" = directional bias, direction permitted, dollar agrees, DOL exists.

| inst | TF | armed % of sessions | sweeps | confirmed | reach G10 | pass G10 |
|---|---|---|---|---|---|---|
| EURUSD | M15 / M5 | 21.7 / 22.2 | 82 / 274 | 11 / 60 | 1 / 30 | 0 / 0 |
| GBPJPY | M15 / M5 / H1 | 30.4 / 30.4 / 30.3 | 117 / 405 / 78 | 15 / 71 / 10 | 7 / 45 / 0 | 2 / 1 / 0 |
| GBPUSD | M15 / M5 | 15.8 / 16.2 | 58 / 210 | 9 / 39 | 2 / 19 | 1 / 2 |
| USDJPY | M15 / H1 | 9.9 / 10.0 | 20 / 21 | 4 / 2 | 2 / 0 | 1 / 0 |
| AUDUSD, NZDUSD, USDCAD, USDCHF (M15) | | 10.8 / 11.5 / 10.8 / 13.7 | 36 / 43 / 40 / 58 | 7 / 4 / 4 / 12 | 1 / 0 / 1 / 1 | 0 |
| XAUUSD | M15 | 5.4 | 20 | 1 | 0 | 0 |

**Correction to the premise that XAUUSD "passes G10".** It passed 7 of 7 only in the forced-bias 3-month window, where bias armed all 66 sessions. Under real bias over years 1-3 it is armed in 5.4% of sessions (42 of 775), has 20 sweeps, 1 confirmed setup (which dies at the G9 stop-width check) and nothing reaches G10. The high-armed instruments (EURUSD 22%, GBPJPY 30%) do reach G10 in numbers but fail it on cost share: stops are only a few multiples of the spread. So the two constraints bind on different instruments: bias leaves too few sessions where G10 is easy (gold), and G10 removes most setups where bias is plentiful (EUR/GBP/JPY). The funnel is multiplicative (armed share x sweeps per armed session x confirmation x G8 x G10 x score), and no instrument has a good value at every stage.

**Where directional sessions die before arming (years 1-3, directional = |B| >= 3, counts of instrument-sessions):** dollar bias disagrees in 1,031 of the 1,934 directional instrument-sessions on the eight dollar-gated instruments (incl. 72 for gold, plus 120 gold shorts discarded separately) (strict mode treats a flat dollar bias as disagreement; the dollar is flat in about 64% of sessions), 120 gold shorts are discarded by C5, and 0 die at "no DOL". `permissive` mode is the pre-registered ablation X1, not the primary. GBPJPY has no dollar gate (leg proxy only), which is why its armed share equals its directional share.

**Score table for the 7 G10 passes (all at |B| = 3, years 1-3, OANDA).** Totals 34-56 vs floors 60 or 80; none reached the floor. Four of seven were classed HRLR (floor 80, environment -10). Six of seven carried the obstructed-path penalty (-12). Divergence was absent in all seven (6 of 12 points). Cost share was 0.083-0.097 for six of the seven (0 cost points; they passed G10 narrowly). With |B| = 4 the bias term would be 2 points higher, not enough to matter. The forced XAUUSD passes (|B| = 4, NEUTRAL, no path penalty, divergence confirmed) scored 74-80. So the floor is reachable (a Tier A, nested, divergent, unobstructed, neutral setup scores about 84) but real-bias G10 passes carry at least one of HRLR, obstructed path or missing divergence. Path obstruction is an owner-decided interpretation: any opposing H1+ array overlapping the entry-to-DOL range counts, with no distance filter; with DOLs this far (RR 2-5) that overlaps almost always.

**Wiring and coverage (no setups or outcomes for years 4-5).** DXY: synthetic series present 2021-11-01 to 2026-10-30, `synthetic_ok` true, and the dollar bias was never `USD_FLAT_INVALID` in any session in any year, so the data never triggered fail-closed in 2025-26. The fail-closed behaviour itself is unit-tested (`tests/test_bias.py`: stale, NaN and invalid series return `USD_FLAT_INVALID` and `dollar_agrees` returns false). Events: 8 BoE, 8 BoJ, 8 ECB, 8 FOMC and 11-12 NFP per year in 2021-2026 (2025 NFP is 11: the October 2025 report has no entry). `s_norm`: 100% of 02:00-17:00 NY buckets populated for every instrument in 2022-2026 (about 55% in 2021, the warm-up before the run starts on 2021-12-15). No B1-B5 component is missing in any session; B4 is zero in 95-99% of sessions (gates, flat GBPJPY legs); B5 is never zero.

**Bug assessment (provisional).** The regression reproduced the old numbers exactly, no component or input is missing, DXY/events/`s_norm` cover 2025-26, and the score and bias behaviour matches the spec as implemented (including the owner decisions on path obstruction and HRLR). I found no bug. This is not independent proof: the regression compares the code with itself, and V1 (the 20 labelled setups) remains the real correctness test of setup detection.

**Recommendation (not a decision; nothing tuned).**
1. Treat the verdict as standing for spec v2.0 as written: V3 is not reachable on this evidence, pending the per-year table and V1.
2. Do not select a primary arm. Ask for owner sign-off to run counts-only sensitivities on years 1-3 only, each pre-declared in the amendment: ablation X1 (`dxy_agree_mode = permissive`), `bias_threshold` 2, and both together. Neither is a [G] change. Decision rule: fills per year only; no expectancy.
3. Treat option E (bias gate) as the primary lever, since it is where gold and the USD pairs lose most sessions, and the dollar gate as the largest single contributor. Wider pooled universe (B) is the second lever and only helps if new instruments are armed more often and have wider stops than the current ones.
4. Do not loosen G10 or any [G] bound.

## 2d. Per-year funnel, years 1-3 (2026-12-21; OANDA, real bias; counts only)
Determinism check: all 14 combinations in the new years 1-3 run match the earlier five-year run's years 1-3 counts exactly (0 differences).
```
Years 1-3 per-year funnel, pooled over 14 instrument/TF combos (OANDA, real bias). Session counts are instrument-sessions (9 instruments).
year   inst-sessions  |B|>=3  armed  sweeps confirmed  g8 rr g9 stop reach G10 pass G10 score deaths orders fills
2021             116      40     17      24         3      1       1         0        0            0      0     0
2022            2331     706    337     514        72     22       7        36        5            5      0     0
2023            2330     743    363     522        95     36       9        37        1            1      0     0
2024            2241     682    303     402        79     24       4        36        1            1      0     0
```
Notes: "inst-sessions", "|B|>=3" and "armed" are counted per instrument (9 instruments, one row per instrument-session) from the freeze pass; sweeps onward are pooled over the 14 instrument/timeframe combinations, so EURUSD, GBPUSD, USDJPY and GBPJPY appear more than once there. 2021 is the 17 days from 2021-12-15. Reading: the pattern is stable across 2022-2024: about 300-360 armed instrument-sessions and 400-520 sweeps a year produce 72-95 confirmed setups, 36-37 reaching G10 in 2022-24, and 1-5 passing it. 2022 is the only year with more than 1 G10 pass. No year produces an order.

## 2e. Pre-registered sensitivities S1-S3: results (2026-12-22; counts only; years 1-3; OANDA)
S1 = `dxy_agree_mode` permissive, S2 = `bias_threshold` 2, S3 = both (`docs/sensitivity-prereg-2026-12-15.md`; table in `docs/arm-pool-y13.txt`). Each instrument is counted once per arm at the arm's own timeframe.

| | confirmed (A1) | G10 passes (A1) | orders (A1 / A2) | fills (any arm) | fills per year vs 67 |
|---|---|---|---|---|---|
| baseline | 202 | 4 | 0 / 0 | 0 | 0.0 |
| S1 permissive dollar | 341 | 7 | 0 / 0 | 0 | 0.0 |
| S2 threshold 2 | 272 | 5 | 0 / 0 | 0 | 0.0 |
| S3 both | 465 | 10 | 0 / 1 | 0 | 0.0 |

Opening the bias gate does what it should upstream (armed instrument-sessions rise from 1,863 to 4,203 and confirmed setups from 249 to 587 across all combinations) but almost nothing survives G10 and the score floor: even S3 passes G10 about 10 times in three years for A1. Fills per year is 0.0 for A1, A2, C1, C2 and C3 under all four settings.

## 3b. Recommendation (NOT a decision; the primary arm stays BLANK)
1. **Does any arm or variant reach 67 fills a year?** No. Every arm is at 0.0 fills a year under baseline, S1, S2 and S3, so the shortfall is unbounded (not a finite factor). Even as an upper bound, counting every G10 pass as a fill, A1 under S3 gives 10 in three years, about 3.3 a year: at least 20 times short of 67.
2. **Plain verdict on this evidence: "V3 cannot be satisfied: insufficient trades"** for spec v2.0 as written, including the pre-registered bias-gate sensitivities. Standing caveat: this rests on a cascade that has not yet passed V1 on the owner's labels.
3. **Options that only raise trade count (none loosens G10 or any [G] bound):** (a) a much wider pooled universe: A1 gets about 1 G10 pass per instrument per three years, so closing a 20x gap would need on the order of 100+ comparable instruments, which is not a realistic amendment; (b) signal timeframes and instruments where stops are structurally wide relative to spread. The H1 candidates (GBPJPY, USDJPY) were included and also produce 0 fills, so this is not supported by the data so far; (c) accept the verdict, record it as the M5 outcome, and put the effort into V1 and the paper-trading/plumbing milestones, treating v2.1 as a strategy redesign rather than a count-raising amendment. My recommendation is (c) unless V1 shows detection bugs, in which case the funnel must be rerun first.
4. **For you to decide, one line:** should the -12 path-obstruction penalty keep counting any opposing H1+ array that overlaps entry-to-target regardless of distance? It fired on 6 of 7 baseline G10 passes, and I changed nothing. (Even removing it entirely cannot rescue the trade rate: S3 has 19 G10 passes in three years across all combinations, so the ceiling is a few a year.)
5. Primary arm for the v2.1 amendment: BLANK until you choose and sign.

## 3. Verdict
Under spec v2.0 as written, with real bias, on OANDA retail quotes, **no arm can reach the V2 or V3 sample**. "V3: cannot be satisfied, insufficient trades" is a valid M5 verdict and is the current finding. Pooling more of the same instruments does not close a gap of this size: ~7 G10 passes in 3 years across 14 combinations would have to become ~200 fills (a ~30x or greater increase), and even those 7 produced no order.

## 4. Options (POST-HOC; none selected; none loosens G10 or any [G] bound)
- **A. Accept the verdict.** Record "V3: cannot be satisfied, insufficient trades" and stop M5 for this spec version. Zero further tuning.
- **B. v2.1: wider pooled universe.** Add instruments (e.g. further JPY/EUR/AUD crosses, other metals) to the traded set. Feasibility test = counts of fills per year per instrument, years 1-3 only. Honest expectation from section 3: needs an order-of-magnitude more *productive* instruments; the data above does not support that, so this is only worth running if the new instruments have structurally wider stops relative to spread (check cost share, not P&L).
- **C. v2.1: signal timeframe / entry construction.** Wider stops are the lever (cost share = spread/R). Candidates are higher signal timeframes (H1 for the JPY pairs, already counted above and also 0) or a different stop construction. This changes the strategy, not the count of instruments, and must be defined on feasibility only.
- **D. Venue.** ECN (assumed 0.3x OANDA median spread plus commission; unconfirmed) lifts years 1-3 G10 passes from 7 to 20 and orders placed from 0 to 1, still 0 fills. It does not change the verdict.

## 5. Draft v2.1 amendment (new primary arm) — NOT SIGNED
- Primary arm: <to be filled after the owner chooses A/B/C; instruments, TF_s per instrument, venue = OANDA retail>.
- Cost parameters: measured OANDA quotes; ECN remains a sensitivity column only.
- [G] parameters and G10 unchanged. No [E] parameter is changed unless named here with its range.
- Selection rule: arm chosen from years 1-3 feasibility counts only (fills/yr >= 67); years 4-5 untouched; no expectancy used.
- Sign-off: owner signature and date: ____________
