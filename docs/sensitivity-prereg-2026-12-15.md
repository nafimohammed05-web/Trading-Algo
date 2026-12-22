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
- 2026-12-21 (decided BEFORE any S run existed; owner approved): a variant means the same setting everywhere. For GBPJPY, the GBPUSD and USDJPY leg cascades that supply its B4 proxy use the same overridden config as the main cascade (`dxy_agree_mode`, `bias_threshold`). Reason: otherwise `bias_threshold` 2 would apply to GBPJPY's own bias but not to the leg biases that feed it, mixing two settings in one run. With no `--cfg` the legs use the default config exactly as before (regression reproduced the 3-month numbers exactly after this change).
- Runner: `bash scripts/sensitivity_s123.sh ../sens 3` (resumable: skips finished JSONs; month-by-month progress lines go to `../sens/S<n>/<INST>_<TF>_oanda.json.log`; GBPJPY M5 runs last, one at a time). Outputs `../sens/S1`, `S2`, `S3`.
- Run entries (appended as each starts/finishes):
- 2026-12-21: S1, S2, S3 STARTED (after the per-year table was committed: `docs/per-year-funnel-y13.txt`). Command `bash scripts/sensitivity_s123.sh ../sens 3`, outputs `../sens/S1..S3`. Results to be appended below as each variant completes.
- 2026-12-21 (owner instruction, recorded before any S result exists): arm projections count each instrument ONCE per arm, using only that arm's timeframe for it (e.g. A1 uses EURUSD M5 and not EURUSD M15; A2 uses M15 for all). The per-year table in `docs/per-year-funnel-y13.txt` pools several timeframe combinations of the same instrument and must NOT be used as an arm trade rate. De-duplication method: for each arm, sum fills over exactly the (instrument, timeframe) members listed in `ARMS` in `scripts/gate_funnel.py report`, one JSON per member, never two timeframes of one instrument. Fills per year = total years 1-3 fills / 3; criterion remains >= 67.
- 2026-12-22: S1, S2, S3 COMPLETE (14/14 JSONs each; no errors in any log; first log line of each shows the override and a distinct config hash: S1 74c6bffc250d2752, S2 466a9a0a4778e34b, S3 3dbf46dd7f1d45cc). Pooled years 1-3 over all 14 combinations (NOT an arm rate): baseline armed 1,863 / confirmed 249 / G10 passes 7 / orders 0 / fills 0; S1 3,150 / 417 / 12 / 0 / 0; S2 2,380 / 342 / 10 / 0 / 0; S3 4,203 / 587 / 19 / 1 / 0. Arm projections (each instrument once at the arm's timeframe; `docs/arm-pool-y13.txt`, `scripts/arm_pool.py`): fills per year is 0.0 for every arm (A1, A2, C1, C2, C3) under baseline, S1, S2 and S3, against the 67 criterion. Decision rule outcome: no variant is feasible for any arm; nothing adopted. Note: C3 as defined in `ARMS` lists GBPJPY and USDJPY at two timeframes each, so it is not a valid single-timeframe arm under the de-duplication rule; all its counts are zero fills regardless.
