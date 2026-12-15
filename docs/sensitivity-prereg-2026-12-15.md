# Pre-registration: counts-only bias sensitivities (written 2026-12-15, BEFORE any run)

Purpose (spec 15.2): document exactly what will be run and how it is judged, so no undocumented tuning run exists. Owner approved these runs **in principle** on 2026-12-15; they have NOT been started. They start only after the per-year years 1-3 table has landed (`scripts/funnel_y13.sh`, then `scripts/y13_report.py`).

## Runs (three, and only these three)
| id | change from defaults | everything else |
|---|---|---|
| S1 | `dxy_agree_mode = "permissive"` (pre-registered ablation X1) | defaults |
| S2 | `bias_threshold = 2` ([E], range 2-4) | defaults |
| S3 | both of the above | defaults |
Baseline for comparison: the existing default run on the same window (`../fun_y13/*_oanda.json`). No [G] parameter, `spread_gate_pct` (G10), `min_rr`, score floors, path-obstruction logic or HRLR logic is touched. Config defaults in `params.py` stay unchanged; overrides apply only inside the run via `dataclasses.replace` (flag `--cfg key=value` to be added to `scripts/gate_funnel.py`, no effect when absent).

## Scope
- Window: 2021-12-15 to 2024-12-15 (exclusive), i.e. **years 1-3 only**. Years 4-5 are not loaded, run or reported.
- Venue: OANDA retail quotes (ECN not run).
- Combinations: the same 14 instrument/timeframe combinations as the baseline (A1 and A2 members plus the H1/gold candidates), real bias, `scripts/gate_funnel.py run ... --split 2024-12-15`.
- Outputs recorded: sessions, armed sessions, sweeps, confirmed, G8/G9/G10 counts, score survivors, orders, fills, per calendar year. **No R, P&L, expectancy, profit factor or drawdown is computed.**

## Decision rule (fixed in advance)
For each of A1, A2, C1-C3 (arm definitions in `scripts/gate_funnel.py` ARMS) and each of S1-S3: fills per year in years 1-3 (total / 3) compared with the V2 requirement of 67 a year (200 trades). A variant is "feasible" for an arm only if fills per year >= 67. If no variant is feasible for any arm, that is recorded as a negative result and nothing is adopted. A feasible variant is not adopted automatically: it only becomes the basis of a v2.1 amendment, which requires the owner's written signature. No variant is chosen on expectancy; none is re-run with different values after seeing results (no iteration; any further variant needs a new pre-registration with its own date).

## Log
Every run is listed here with its date and output path when it is executed:
- (none yet)
