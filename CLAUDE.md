# FX Decision Engine v2.0 — Claude Code Context

This file is the context for any Claude Code session continuing work on this repository. Read it in full before writing any code.

**Authority:** the methodology spec (`claude/decision-engine-methodology-v2.md` in the project docs, not in this repo; "Liquidity-Driven Intraday FX Execution Framework", v2.0, 18 Nov 2026) is authoritative. If this file and the spec disagree, the spec wins. Where spec prose and Appendix A pseudocode differ, Appendix A governs. The spec ends at §17 plus Appendices A–C.

---

## Repository layout

```
Trading-Algo/
├── CLAUDE.md                    ← this file
├── README.md
├── pyproject.toml               ← pip install -e ".[dev]"
├── .env.example                 ← copy to .env, fill in, never commit
├── .gitignore
├── fx_engine/                   ← the installable package (import fx_engine.*)
│   ├── __init__.py
│   ├── config/
│   │   ├── __init__.py
│   │   └── params.py            ← ALL 43 §14 parameters; EngineConfig dataclass
│   ├── core/
│   │   ├── __init__.py
│   │   └── logging_setup.py     ← JsonFormatter, EngineLogger, setup_logging()
│   ├── adapters/                ← broker/data adapters (stub today)
│   ├── data/                    ← M1 data layer (done); store at data/store/, raw at data/raw/ (gitignored)
│   ├── engine/                  ← M2–M3: session.py (session clock, done); primitives next
│   ├── backtest/                ← M4 target (not yet created)
│   ├── paper/                   ← M6 target (not yet created)
│   └── live/                    ← M7 target (not yet created)
├── scripts/
│   ├── oanda_m1.py              ← resumable OANDA M1 download + dataset build
│   └── h10_check.py             ← interim DXY stand-in check (Fed H.10)
└── tests/
    ├── test_config.py           ← 44 M0 tests
    ├── test_data.py, test_pipeline.py, test_oanda.py   ← M1 offline tests (123 total, all passing)
```

Python target: **3.12** (CI also exercises 3.11; `requires-python >= 3.11`).

---

## Build state

| Milestone | Description (spec §17.3) | Status |
|-----------|--------------------------|--------|
| M0 | Skeleton, typed config from §14, G-parameter assertions, logging, CI, secrets handling | ✅ Done — 44/44 tests pass |
| M1 | Data layer — downloaders, raw store, QC report, resampling, spread series, s_norm, DXY source/synthetic index, dataset manifest | ✅ Done with ONE documented deviation (2026-11-20): 5y OANDA M1 bid/ask for 8 instruments + USDSEK in `data/store/`, QC clean, manifest written. The DXY reference check was passed against an independent Fed H.10 stand-in, NOT the real ICE DXY; the real-DXY check was accepted 2026-12-11 by the owner as a weekly-return interpretation (0.9945; daily 0.975), manifest `dxy.real_dxy_check_owed=false`, issue #1 closed; re-test if a Bloomberg export arrives |
| M2 | Primitives (§4.3) and time services: session clock, calendar integration, calm test, DST tests, 20 hand-labelled setups | ✅ Built; exit item OWED: the owner's 20 labels (`data/reference/setups/labels_v1.csv`, format in `docs/labelling-format.md`) |
| M3 | Bias (§6) and cascade (§8–§11) in the state machine, incl. G10, deferred placement, rejection log | 🟡 Built; exit = V1 (reproduce all labelled setups exactly, deterministic): harness `scripts/v1_check.py` ready, blocked on labels. Open: E4 breaker, OB/breaker builders, pyramiding, SD-projection runner |
| M4 | Backtester and cost model: simulated adapter, bid/ask fills, §15.4 reports, spread-sensitivity surface, null-model benchmark | 🟡 Package built and plumbing-tested (`fx_engine/backtest/`, 352 tests pass); exit = V1 no-mid-fill test + null model + sensitivity surface PRODUCED on real data: not yet run (no full-history P&L until the arm decision is signed). 5y counts-only funnel running |
| M5 | Calibration and validation V2–V4 with pre-registered arms (§15.6) | |
| M6 | Paper execution — OANDA fxTrade Practice adapter, reconciliation, heartbeat/watchdog, kill switch | |
| M7 | Live gating — governance review, scholarly guidance, V6 at 10% of permitted notional | |

Each milestone has an exit criterion that must be met before the next begins.

**Current work: five-year counts-only funnel -> arm feasibility note -> draft v2.1 amendment. Real-DXY check: DONE as owner interpretation (weekly), issue #1 closed.**

---

## M0 exit criterion (already met)

> "Config loads; setting a G value outside its range raises." — §17.3

`tests/test_config.py` has 44 tests across 5 classes:
- `TestDefaultConfig` — defaults, leverage=1.0, risk ceiling=1%, capital=£10k
- `TestGovernanceAssertions` — every G-tagged param raises `ConfigValidationError` with `[G]` in the message when set outside its governance range
- `TestFixedConstants` — `max_leverage`, `max_risk_pct` are `@property`; `EngineConfig(max_leverage=2.0)` raises `TypeError`
- `TestEParameterWarnings` — E-params warn, don't raise
- `TestConfigHash` — deterministic SHA-256[:16], changes with any value

---

## M1 — Data layer

### Exit criterion (§17.3)

> "Five years of bid/ask for the trading universe in the store; QC clean; DXY reference check passed."

The DXY reference check is: if a synthetic dollar index is used, its **return correlation against a reference copy of the real index must be ≥ 0.99** over an overlapping period, with a small mean absolute level difference (§17.2). M1 is not done until this passes. If it fails, or component feeds are stale, every dollar-dependent gate fails closed (§6.8).

### What M1 must build (§17.2 pipeline stages)

1. **Download** into an immutable raw store, **stored in UTC**, with a checksum per file. Raw files are never edited.
   - Candidate source: Dukascopy free historical tick data (as-is, usage terms apply). Community downloaders may be wrapped.
   - **Unverified, must be checked:** that bid and ask are separately available; licence terms (read and record them); data quality.
   - Need: bid and ask, 5 years, for the 8 traded instruments plus the read-only series below.
2. **Quality control** producing a report: missing bars and gaps by session, duplicate timestamps, ask below bid, spread outliers, DST transition days, weekend/holiday handling, abnormal jumps. A dataset that fails QC is not used.
3. **Resample** from tick/M1 to **M1, M5, M15, H1, H4, D1, W1** for bid, ask and mid (§4.1).
   - Raw data is UTC. Convert to **America/New_York on read** (DST-aware). Session and day boundaries follow the New York clock, not UTC (§4.1); the daily rollover is 17:00 NY (§7.3, App. B.3).
   - Structure is computed on mid; fills, stops and costs on bid/ask (§4.3).
4. **Spread series and `s_norm`** (§4.4)
   - `s_t` = ask − bid at time t, in price units, from the live quote.
   - `s_norm(t)` = **median spread within the same 5-minute time-of-day bucket over the trailing 20 sessions**, recomputed daily. A thin or event-distorted bucket falls back to the median of its two neighbouring buckets. (It is NOT spread / ATR.)
5. **Dollar index** (`dxy` source). The source is an **open decision** (§17.6): a licensed feed carrying the ICE index versus a synthetic index. Build the synthetic construction and its validity check regardless.
   - Synthetic formula (§17.2), from the published basket:
     `DXY ≈ 50.14348112 × EURUSD^-0.576 × USDJPY^0.136 × GBPUSD^-0.119 × USDCAD^0.091 × USDSEK^0.042 × USDCHF^0.036`
   - Needs **USD/SEK as a read-only feed**. USD/SEK is not a traded instrument.
6. **Dataset manifest** recording sources, date ranges, QC results and a hash, so any result can be tied to the exact data that produced it. Written atomically after all downloads succeed.

Engineering check (not a spec exit criterion): M5/M15/H1… resampled from M1 should match the same bars resampled directly from ticks.

M1 data requirements by series (§4.1): traded pair bid/ask at M1–W1 (5 yrs); DXY OHLC at M1, M5, M15, H1, D1 (5 yrs); partner pair OHLC at M5, M15; spread series at M1 (≥ 1 year of real quotes — backtests with an assumed constant spread are not admissible for V3).

### M1 progress

Built and unit-tested offline in `fx_engine/data/` (`tests/test_data.py`, synthetic data only, no network):

| Module | Does | Notes |
|--------|------|-------|
| `instruments.py` | 8 traded + reference series, timeframes, DXY exponents, Dukascopy point values | point values UNVERIFIED |
| `timeutil.py` | UTC→NY, 17:00-NY anchored H4/D1/W1 bar starts, session label (closing date), DST dates | wall-clock bins; fall-back day repeated hour shares one H4 bin |
| `resample.py` | ticks→M1→M5/M15/H1/H4/D1/W1, bid/ask/mid OHLC, `ticks`, `spread` | M1 `spread` = ask_close − bid_close |
| `store.py` | immutable parquet store, sha256 sidecar, atomic write, verified read | |
| `snorm.py` | §4.4 `s_norm`: pooled median, same 5-min NY bucket, trailing 20 sessions, no look-ahead, neighbour fallback, NaN (fail closed) when history is short | event-distorted mask is a hook; needs the M2 calendar |
| `dxy.py` | synthetic DXY (§17.2), stale-component fail-closed, reference check (corr ≥ 0.99) | level-MAE threshold 0.5 is MY placeholder, spec says only "small" |
| `qc.py` | gaps, weekend-aware, duplicates, crossed quotes, spread outliers, jumps, DST-day coverage, pass/fail | thresholds are engineering placeholders, not §14 params |
| `manifest.py` | manifest + dataset hash; atomic write; refuses if any QC failed | |
| `oanda.py` | OANDA v20 M1 `price=BA` candles: parser, paging, token from env | chosen source; mid OHLC = avg of bid/ask OHLC; 401 retried |
| `dukascopy.py` | URL builder, `.bi5` decoder, hourly fetch, per-day immutable download | **never run against the real server** |

`pipeline.py` (source-agnostic): M1 frames from any source → QC → all timeframes + `s_norm` to the immutable store → DXY reference check → manifest (written only if every instrument passes QC and the DXY check passes; failed-QC instruments are not written).

**Status 2026-11-20:** 5 years (Nov 2021 - Oct 2026) of OANDA M1 bid/ask downloaded for the 8 instruments + USDSEK (`scripts/oanda_m1.py download`, raw in `data/raw/`, gitignored); `build` ran, all 9 pass QC (pass/fail uses missing minutes inside 02:00-17:00 NY, limit 3% = placeholder; gold's 17:00-18:00 NY break excluded - CONFIRMED from data: zero XAUUSD bars at NY hour 17 Mon-Thu, Sunday open 18:00). Synthetic DXY built and checked against the interim stand-in (below); manifest written. Measured median M1 spread, 02:00-17:00 NY, 5y (practice account quotes): EURUSD 1.5 pip (1.4 bp), GBPUSD 1.8 pip, USDJPY 1.7 pip, USDCHF 1.5, AUDUSD 1.3, USDCAD 1.8, NZDUSD 1.5, XAUUSD $0.36 (5y) / $0.67 (last 12m), USDSEK 0.0032 - i.e. well above the third-party ~0.9 pip claim; practice vs live pricing not compared. DXY source: OANDA v20 has no DXY instrument (checked the account's 123 instruments). ICE licenses DXY history commercially. Investing.com forbids storing the data. Stooq terms could not be read (fetch returned empty) so it is NOT cleared. FRED's trade-weighted indices are not the ICE DXY. INTERIM DECISION (user, 2026-11-20): option 3 - stand-in check against Fed H.10 noon-NY rates (federalreserve.gov DDP package `Output.aspx?rel=H10&filetype=zip`, Board site 'public domain, cite the Board'; FRED not used because its terms forbid storing/scripted access). `scripts/h10_check.py`: 1249 days 2021-11 to 2026-10, return corr 0.9989, level MAE 0.012, max 0.11 (OANDA noon-NY M1 mid vs H.10; validates OANDA data + formula, not the match to ICE DXY). Real check owed: TradingView Plus export (Basic plan cannot export), ICE licence, or an MT5 demo USDX series. The DDP package is being retired 31 Mar 2027; H.10 data stays on the release pages.

Original to-do list: (1) resolve the data-source/licensing question above; (2) one-hour smoke test of whichever source is chosen (URL/record layout, scaling, bid+ask present; web sources agree on the 20-byte big-endian `.bi5` record layout but none confirms the JPY/gold scaling of 1000); (3) run the pipeline over 5 years of the 8 instruments + USDSEK; (4) decide the dollar-index source and obtain a real DXY reference series so the ≥ 0.99 check can pass; (5) ≥ 1 year of real quotes for the spread series (comes with a bid/ask source).

### Traded instruments (Table 2.1)

```python
INSTRUMENTS = [
    "EURUSD", "GBPUSD", "USDJPY", "USDCHF",
    "AUDUSD", "USDCAD", "NZDUSD",
    "XAUUSD",          # LONG ONLY (C5); short signals discarded at Stage 0
]
# Read-only reference series (never traded):
REFERENCE = ["DXY", "USDSEK"]   # USDSEK only to build the synthetic DXY
```

Notes from the spec: USD/CHF and EUR/USD are never held together in identical directions (P3); NZD/USD is Tier-2 (thin). Signal timeframe default M5 for EUR/USD and GBP/USD, M15 for the rest (§4.2). Pair partner for divergence: EUR/USD↔GBP/USD.

### Store layout (gitignored; local only)

```
data/raw/<INST>/M1/YYYY-MM.parquet     ← immutable OANDA M1 bid/ask, UTC, sha256 sidecars
data/store/<INST>/<TF>/bars.parquet     ← M1, M5, M15, H1, H4, D1, W1 (bid/ask/mid OHLC, ticks, spread)
data/store/<INST>/snorm.parquet         ← s_norm table (session x 5-min bucket)
data/store/DXY/M1/bars.parquet          ← synthetic index (mid close)
data/store/qc/<INST>.json, manifest.json
data/reference/                         ← Fed H.10 package + stand-in result
```

---

## The 43-parameter register (§14)

All parameters live in `fx_engine/config/params.py` as fields on `EngineConfig`. "Nothing in the engine may reference a magic number that does not appear here." 43 entries: 40 tunable, 3 fixed. Only the 26 tagged E may be optimised, max 5 per cycle, chosen in advance (§15.2).

### Tag meanings
- **[G]** governance — risk/control constraint. Assertion, not a setting. May be made stricter at any time; loosening needs a spec revision. Never optimised.
- **[G] fixed** — `@property` on the dataclass; `EngineConfig(max_leverage=2.0)` → `TypeError`.
- **[G] strict-only** — must remain at or below (or at or above) its default.
- **[E]** engineering default — tunable within range; `warnings.warn("[E] ...")` if outside range.
- **[C]** corpus-asserted — `w_weekly_profile` only; stays 0.0 until validated (§6.6).

### [G] fixed constants

| Name | Value | Governs |
|------|-------|---------|
| `MAX_RISK_PCT` | 0.01 | absolute per-trade risk ceiling (1% of equity) |
| `MAX_LEVERAGE` | 1.0 | C4: notional ≤ equity at all times |
| `CAPITAL_BASE_GBP` | 10_000.0 | reference account size |

### [G] tunable governance parameters

| Name | Default | Range | Governs |
|------|---------|-------|---------|
| `rho_kill` | 0.35 | 0.25–0.45 | §7.5 decoupling suspension: \|ρ60\| vs DXY below this for >30 bars suspends the pair |
| `max_stop_atr_h1` | 1.00 | 0.60–1.00 | §12.2 reject trade if stop > this × ATR(14, H1). 0.60 is pre-registered sensitivity X2 |
| `max_slippage` | 0.15 | 0.10–0.25 | §10.5 execution-fault threshold, **in ATR units** (not pips) |
| `spread_gate_pct` | 0.10 | 0.05–0.10 | G10 max all-in cost as share of R (strict-only: smaller) |
| `spread_rel_max` | 1.50 | 1.25–1.50 | G10 live spread vs `s_norm` (strict-only: smaller) |
| `spread_spike_mult` | 3.00 | 2.00–3.00 | §10.6.4 lockout trigger (strict-only: smaller) |
| `spread_lock_min` | 10 | 10–30 | §10.6.4 lockout minutes (strict-only: larger) |
| `base_risk_pct` | 0.005 | 0.0025–0.0075 | §12.1 risk-per-trade **ceiling**, not a target |
| `min_rr` | 2.0 | 1.8–3.0 | G8 minimum reward-to-risk, R net of spread |
| `daily_loss_limit` | 2.0 | 1.5–3.0 | §12.8 daily realised loss halt, **in R** |
| `weekly_loss_limit` | 5.0 | 4.0–8.0 | §12.8 weekly realised loss halt, **in R** |
| `max_positions` | 2 | 1–3 | P1 concurrency (in practice 1 while the notional cap binds) |
| `rho_portfolio_cap` | 0.70 | 0.60–0.80 | P2 correlation halving threshold |

### [E] engineering defaults (§14, Table 14.1)

| Name | Default | Range | Governs |
|------|---------|-------|---------|
| `swing_fractal_k` | 2 | 2–3 | swing point confirmation |
| `atr_period` | 14 | 10–21 | all volatility scaling |
| `req_gap_min` | 0.15 | 0.08–0.30 | inefficiency qualification (× ATR) |
| `req_eq_tol` | 0.15 | 0.08–0.25 | relative-equal-highs clustering (× ATR) |
| `inversion_conf` | 0.10 | 0.05–0.20 | inefficiency inversion (× ATR) |
| `bias_threshold` | 3 | 2–4 | minimum \|B\| to trade |
| `cisd_staleness` | 10 | 5–20 | D1 CISD decay, trading days |
| `dol_asymmetry` | 0.75 | 0.60–0.90 | B3 nearer-pool test |
| `rho_min_smt` | 0.60 | 0.50–0.75 | divergence admissibility |
| `dxy_bias_threshold` | 3 | 2–4 | minimum \|B_usd\| for a directional dollar bias |
| `dxy_agree_mode` | "strict" | strict / permissive | whether flat dollar bias passes (§6.8); permissive = ablation X1 |
| `calm_spread_mult` | 1.5 | 1.25–2.0 | calm test spread vs `s_norm` (§7.4) |
| `calm_range_mult` | 1.5 | 1.25–2.0 | calm test M1 range vs pre-event baseline |
| `calm_bars` | 5 | 3–10 | consecutive M1 bars required |
| `delta_min` | 0.05 | 0.02–0.10 | min sweep penetration (× ATR) |
| `delta_max` | 0.75 | 0.50–1.20 | breakout exclusion (× ATR) |
| `n_sweep` | 3 | 2–5 | rejection promptness, bars |
| `n_conf` | 12 | 8–20 | setup expiry, bars |
| `disp_min_atr` | 1.5 | 1.0–2.5 | displacement magnitude (× ATR) |
| `eff_lrlr` | 0.50 | 0.40–0.65 | low-resistance efficiency threshold |
| `eff_hrlr` | 0.30 | 0.20–0.40 | high-resistance efficiency threshold |
| `stop_buffer` | 0.10 | 0.05–0.20 | stop buffer (× ATR) |
| `order_expiry` | 20 | 10–30 | limit order lifetime, bars |
| `sd_confluence_tol` | 0.20 | 0.10–0.35 | projection-to-level confluence (× ATR(H1)) |
| `score_min` | 60 | 50–75 | minimum conviction score |
| `score_min_hrlr` | 80 | 70–90 | minimum score in HRLR environments |

### [C] corpus-asserted

| Name | Default | Governs |
|------|---------|---------|
| `w_weekly_profile` | 0.0 | weekly profile modifier (B6). Raised to 1.0 only if own walk-forward test confirms at p<0.05 across ≥100 weeks (§6.6) |

### Venue cost and session-timing fields (read from `params.py`)

Venue cost (both `float`, default `0.0`, tagged "E — venue measurement": set to the chosen venue's measured cost, never tuned to improve a backtest):
- `k_commission` — round-turn commission per unit, price units (zero on a spread-only venue)
- `f_conv_price_units` — expected currency-conversion charge per round turn, price units

Session timing, NY-time `"HH:MM"` strings (not in the §14 table):

| Field | Default |
|-------|---------|
| `t_london_open_start` / `t_london_open_end` | "02:00" / "05:00" |
| `t_london_sb_start` / `t_london_sb_end` | "03:00" / "04:00" |
| `t_ny_am_start` / `t_ny_am_end` | "07:00" / "09:00" |
| `t_ny_sb_start` / `t_ny_sb_end` | "08:00" / "09:00" |
| `t_manage_only` | "15:30" |
| `t_hard_flat` | "16:55" |

Added in M2 (2026-11-28) from this file's earlier reading of §7.2/§7.3, **to be verified against the spec text**: `t_macro1_*` 09:50–10:10, `t_macro2_*` 10:50–11:10, `t_pm_sb_*` 14:00–15:00, blocked `t_lull_*` 05:00–07:00, `t_lunch_*` 12:00–13:30, `t_final_macro_*` 15:15–15:45, `t_bias_freeze` 02:00, `t_rollover` 17:00. Tier-1 event timings are not yet encoded.

### M2 progress (started 2026-11-28)

| Item | Status |
|------|--------|
| Session clock `fx_engine/engine/session.py` | Done, 26 tests. Window times verified against spec §7.2/§7.3 (2026-11-29): all match. Not yet modelled: Macro windows only when DXY active/directional (weight halved otherwise), PM Silver Bullet only when morning produced no trade (state-dependent, M3) |
| Spec excerpts | `docs/spec-excerpts-v2.0.md` holds §4.3, §4.4, §7.2-7.4 and Appendix A notes (pasted 2026-11-29). Full pseudocode (A.1-A.5) NOT in repo |
| Primitives `engine/primitives.py`: ATR (Wilder), swings, Tier A (prev period)/B/C pools, pool consumption, inefficiencies + inversion, CISD | Done, 20 tests. Interpretations flagged in docstrings (Wilder ATR, doji breaks a run, CISD fires on first close beyond run extreme, B-cluster = greedy) |
| Stage blocks `engine/stages.py` (2026-11-29): sweep S1-S6, tier resolution, rotation; displacement D1-D3, E_d, environment; entry arrays E1/E2/E3, stop rule, G7, max-stop, literal order prices, G10 cost gate, spread lockout. Tier-A London/Asian/prev-day/prev-week pools in `primitives.py` | Done, 29 tests (`tests/test_stages.py`) on a hand-built bearish setup. Interpretations in docstrings |
| `engine/scoring.py` (§11.1 scorecard, floors, size multiplier, runner rule) and `engine/lifecycle.py` (SWEPT expiry, pending-order fate table, fill/slippage rules) | Done (2026-11-29), `tests/test_scoring_lifecycle.py`. Not yet: E4 breaker (stub), per-bar cascade driver + bias/dollar-bias (K count of opposing PD arrays |
| `engine/bias.py` (§6, A.2): dealing range, B1-B5 (+B6 pinned 0), composite bias, dollar bias, strict/permissive agreement, gold long-only, closed-bar helper | Done (2026-11-29), `tests/test_bias.py` (25). Open: B4 gate-2 location needs H1+ PD arrays + DOL selection (caller supplies `location_ok`); interpretations listed in the spec-excerpts file |
| `engine/targets.py` (2026-11-29): DOL selection/merge/consumption, K and P counting, ladder (TP1/TP2/runner, SD projections, min-tranche merge), stop management, re-entry and pyramiding predicates | Done, `tests/test_targets.py` (27). B5 now defaults to the H4 close and `g1_cascade_kill` added (owner decisions). Open: OB/breaker array builders, per-bar cascade driver |
| `engine/cascade.py` + `engine/dataprep.py` (2026-11-29): per-instrument per-bar cascade driver (stages 0-7, G1-G10, 02:00 freeze of bias/dollar bias/B4/DOL, rejection log with gate/inst/bar_time/config_hash, M1 spread monitor, pending-order lifecycle) and a store -> `InstrumentData` builder | Done through PENDING/fill, `tests/test_cascade.py` (16, synthetic setup, hooked Stage 1). Smoke run on real EURUSD Mar 2024: runs, ~5 s per session, 0 orders: **G10 rejects everything - stops ~4-5 pips vs 1.5 pip OANDA spread = cost share ~0.3-0.4 vs the 0.10 gate**. Open: position management (M4: ladder fills, stop moves, 16:55 liquidation), 4 setup-quality items below |
| `engine/execution.py` (M4, 2026-11-30): bid/ask fill simulator, ladder execution, stop progression (never against the position), 16:55 compliance flat, circuit breaker exit, `TradeRecord` (§15.4); cascade now drives it from M1 bid/ask rows (`InstrumentData.m1`), tracks realised R, halts (daily 2.0R / weekly 5.0R), PM silver bullet rules (§11.2), portfolio correlation cap (G9, 0.70) with exposure-imbalance warning | Done, `tests/test_execution.py` (23) + PM tests. Real-data smoke (EURUSD/GBPUSD/USDJPY/XAUUSD, Mar-Apr 2024): still 0 trades (cost gate; bias flat 60-75% of sessions) so fills are only exercised on synthetic data. Open: PM SB window conflict (13:00-14:00 vs 14:00-15:00), slippage on limit fills is off by default (interpretation), no pyramiding, no `manual` exit path, SD-projection runner not wired into the driver |
Driver notes: gate numbers follow Appendix A comments (owner's brief numbered stages 5-8 differently); PM SB size 0.5x is a PLACEHOLDER (§11.2 not supplied); §13 portfolio rules (correlation cap, P2/P6) not supplied - only max_positions + unleveraged notional enforced; DXY store holds M1 closes only so DXY high/low are extremes of minute closes; path-obstruction = opposing H1+ array near edge within 1.0 ATR(H1) of entry (interpretation); re-engagement requires every bar of the sequence calm (M1 calm sampled at each bar's last minute); pools stay dynamic after the freeze (only bias/dollar/B4/DOL frozen).
| Calm test + blackout state machine `engine/events.py` | Done, 13 tests. Event SOURCE (decided 2026-11-29: hand-maintained CSV `data/events/tier1_events.csv`, empty - dates must be entered by the user; live feed later): spec 17.2 points to `claude/news-integration-architecture.md` (not seen); only a CSV loader (`ts_utc,currency,name`). Escalation (2 events in 90 min) implemented; "event-distorted" s_norm buckets still unmasked |
| 20 hand-labelled setups | Scanner `scripts/scan_setups.py` done (2026-11-29): 20,123 sweep candidates over 8 instruments / 5y, 4,562 with displacement, 4,023 with an admissible entry array. 60-setup sample + charts + gallery in `data/reference/setups/` (gitignored). **Waiting on the user's verdicts** (`human_verdict` column) -> becomes the golden replay fixture. Displacement now dies if price trades beyond the sweep extreme first (interpretation) |

Other facts about the code: `max_risk_pct`, `max_leverage` and `capital_base_gbp` are properties backed by module constants `MAX_RISK_PCT`, `MAX_LEVERAGE`, `CAPITAL_BASE_GBP`. `base_risk_pct` is checked both as a [G] bound (hard error) and in the [E] soft range check.

### Session boundary (17:00 New York)

The spec says day boundaries follow the New York clock (§4.1). The daily boundary is the **17:00 NY rollover** (§7.3, App. B.3), not midnight: D1 bars and "previous day" levels run 17:00 NY to 17:00 NY. **Raw data is stored in UTC and converted to America/New_York on read** (DST-aware); never store NY-local timestamps.

---

## The decision cascade (§5, Table 5.1)

Evaluated on the close of every signal-timeframe bar, never intra-bar. All **ten hard gates** must pass; one failure ends evaluation. Stage 6 is a score, Stage 7 is risk/exit. Cheap, high-rejection gates run first.

| Stage | Name | Gate(s) |
|-------|------|---------|
| 0 | Admissibility | G1 |
| 1 | Bias (§6) | G2 |
| 2 | Time (§7) | G3, G4 |
| 3 | Liquidity event / sweep (§8) | G5 |
| 4 | Displacement / CISD (§9) | G6 |
| 5 | Entry array, order placement, cost control (§10) | G7, G10 |
| 6 | Conviction score (§11) | score ≥ 60 (80 in HRLR) |
| 7 | Risk, sizing, management, exit (§12–13) | G8, G9 |

### The 10 hard gates (Table 5.1)

| Gate | Condition | Failure means | Spec |
|------|-----------|---------------|------|
| G1 | Compliance and account state admissible; operator kill switch not set; candidate direction permitted for the instrument (gold: long only) | System halt (a forbidden direction is simply discarded) | §2.3, §12.10 |
| G2 | \|Bias score\| ≥ 3, candidate direction equals bias direction, **and the standalone dollar bias agrees** | No conviction, or dollar contradicts; stand down for the session | §6.7, §6.8 |
| G3 | Current time inside an approved session window | Wait for the next window | §7.2 |
| G4 | No Tier-1 event blackout for either currency, **and the market has measurably calmed** after any recent event | Wait for blackout to clear and calm to hold | §7.4 |
| G5 | A qualified sweep of an un-breached pool has completed | No trigger; keep monitoring | §8.1 |
| G6 | Displacement with body-close CISD, leaving ≥ 1 qualifying inefficiency | Sweep unconfirmed; setup expires after N bars | §9.1 |
| G7 | Entry price in discount (long) or premium (short) of the displacement range | Chasing; reject | §10.3 |
| G8 | Reward-to-risk to first target ≥ 2.0R, R measured net of spread | Geometry insufficient | §12.4 |
| G9 | Daily loss limit intact; concurrent-position, correlation and notional caps respected | Portfolio-level block | §12.8, §13 |
| G10 | Cost gate: all-in cost ≤ 10% of R **and** live spread ≤ 1.5× `s_norm` | Do not place, or cancel if pending | §10.6 |

Other binding rules: the body-close rule (structure confirmed on closes only, never wicks) is [G]; bias and dollar bias are computed once at 02:00 NY and frozen for the session; 15:30 NY cancel all resting orders, 16:55 NY liquidate, 17:00 NY assert flat (a position at 17:00 is a critical fault); loss limits are 2.0R daily and 5.0R weekly. Notional ≤ equity (P6) is asserted in code before every order and after every fill.

---

## Instrument state machine (§5.3, per instrument)

| State | Exits to |
|-------|----------|
| DORMANT | ARMED at window open with valid bias |
| ARMED | SWEPT on qualified sweep; DORMANT at window close |
| SWEPT | CONFIRMED on displacement + CISD; ARMED on expiry (12 bars) |
| CONFIRMED | PENDING once the limit order is placed; ARMED if the array expires. Order may be deferred here if G10 fails (§10.6.2) |
| PENDING | IN_TRADE on fill; ARMED on expiry (20 bars), invalidation, or cancel-on-widen with no valid re-placement |
| IN_TRADE | MANAGING after the first scale-out fills |
| MANAGING | DORMANT on final exit |
| HALTED | Daily/weekly loss limit, circuit breaker, or operator kill switch. Manual reset only (kill switch: operator alone, with a logged reason) |

Every transition is logged with its triggering condition.

---

## Logging schema (§15.4, §17.4)

Every log event is a JSON line with mandatory fields. See `fx_engine/core/logging_setup.py`.

Mandatory fields: `ts`, `event`, `instrument`, `timeframe`, `config_hash`, `bar_time`

Event types: `state_transition`, `rejection`, `trade_entry`, `trade_exit`, `scale_out`, `kill_switch`, `circuit_breaker`, `spread_lockout`, `cost_fault`, `execution_fault`, `compliance_flat`, `critical_fault`

The rejection log is mandatory (§11.2): every candidate that reaches Stage 6 below 60 is logged with its factor breakdown; every G10 rejection with spread, `s_norm` and cost share c.

**SECURITY**: API tokens and secrets must NEVER appear in log output. (§17.7)

---

## One code path rule (§17.1)

> The decision engine is one code path. The function that takes bars and state and returns actions is identical in backtest, paper and live. Only the adapters around it change (data source, order execution, clock).

Target shape: `on_bar_close(state, bars, session) → (state, actions)` plus the M1-close spread monitor. A `BrokerAdapter` interface with three implementations: simulated (backtest), practice (paper), live (§17.4). Never fork the cascade logic.

---

## Security rules (§17.7) — NEVER VIOLATE

1. API tokens live in the **environment or a secrets store**, never in the repository, logs or configuration files
2. `.env` is in `.gitignore` — never commit it
3. `.env.example` shows variable names with placeholder values — this IS committed
4. Never log credential values, even at DEBUG level
5. Never print credential values in error messages or stack traces
6. Paper and live use different credentials and config files; the adapter refuses to start live without an explicit, logged governance flag

---

## Open decisions (§17.6)

| Item | Needed by | Status / notes |
|------|-----------|----------------|
| **Dollar-index source** | M5 (real check owed) | **Partly resolved.** Synthetic index from the six pairs (§17.2) built; checked only against an independent Fed H.10 stand-in (corr 0.9989). The spec's real-DXY reference check is OWED before M5: TradingView Plus export, ICE licence, or an MT5 demo USDX series. Tracked as a GitHub issue |
| **Data licensing / source — DECIDED: OANDA v20 (2026-11-18)** | M1 | Dukascopy site Terms of Use (read 2026-11-18, undated page, can change at any time): downloads licensed "ONLY for your own personal, non-commercial use"; no "scraper/robot/bot/spider/data mining" access without prior express written consent; site information "may not be used to construct a database of any kind". A scripted downloader and a local raw store are what those clauses restrict, so `dukascopy.download_*` refuse unless `terms_cleared=True`. DECISION: use OANDA v20 M1 `price=BA` via `fx_engine/data/oanda.py` (parser + paging built, tested offline; needs `OANDA_API_TOKEN` in `.env`; 5-year M1 depth unverified; mid OHLC = avg of bid/ask OHLC). Dukascopy stays gated. Rejected options: written consent from Dukascopy; manual use of their Historical Data Export tool. OANDA is the spec's own venue-consistent candidate. Not legal advice. |
| Scholarly guidance | Before M7, ideally before M6 | Issue 2 (hand-to-hand exchange) for the chosen product, and gold. May narrow the universe (§2.3) |
| Practice and live venue | M6 / M7 | Candidate: OANDA fxTrade Practice. Third-party spread figure (~0.9 pip EUR/USD) is unverified and must be measured. Funded-account requirement and regional availability to be checked at sign-up. Trading 212 dropped (no forex API) |
| Currency-conversion charge | M4 | One source lists 0.50%. Whether it applies to realised P&L, margin or full notional must be confirmed; on full notional it would be about £50 on £10,000 and exceed any realistic edge |
| Hosting and uptime | M6 | Engine must run from before 02:00 to after 17:00 NY every trading day, with reliable time sync |
| `w_weekly_profile` | Validation | Held at 0.0 until own walk-forward test confirms (§6.6) |

---

## Environment setup

```bash
# Install
pip install -e ".[dev]"           # core + tests
pip install -e ".[dev,data]"      # + pandas/numpy/pyarrow for M1+

# Run tests
pytest tests/ -v

# Environment
cp .env.example .env
# edit .env with real values — NEVER commit .env
```

Python 3.12 target (≥ 3.11 required).

---

## Spec cross-references

Spec: `claude/decision-engine-methodology-v2.md` (project docs; not stored in this repo). Key sections:

- §2 — Scope, universe, binding constraints; compliance gates C1–C5; capital and leverage model (§2.5)
- §4 — Data requirements, notation, primitive definitions, spread/cost notation (§4.4)
- §5 — Decision cascade, gate table, state machine
- §6 — Bias engine (Stage 1), incl. standalone dollar bias (§6.8)
- §7 — Temporal admissibility, event blackout and calm test, correlation kill
- §8 — Liquidity event / sweep detection
- §9 — Displacement, CISD, environment classification
- §10 — Entry array, order lifecycle, cost gate (§10.6)
- §11 — Conviction scorecard
- §12 — Risk, sizing, exits, circuit breakers, kill switch (§12.10)
- §13 — Portfolio constraints P1–P6
- §14 — Parameter register
- §15 — Validation V1–V6, governance, falsification, pre-registered arms
- §16 — Limitations and risks
- §17 — Implementation architecture, build order and exit criteria, open decisions, security
- Appendix A — reference pseudocode (governs over prose)


## Status 2026-11-30 (end of day)
- M4 committed (a99a5cb). Owner rulings: PM SB window 14:00-15:00 (§7.2); halts logged as circuit_breaker with gate G6 (daily) / G7 (weekly); G9 correlation = reject; "AM setup valid" = order placed (Stage 5), fill not required.
- `data/events/tier1_events.csv` seeded with 2024 NFP/FOMC/ECB/BoE (UTC, DST-corrected; ECB 11 Apr 2024 missing).
- Smoke runs (`scripts/smoke_run.py INST START END`), Mar-Jun 2024 EURUSD/GBPUSD with events: 0 orders. Top rejections: bias_flat, G7 chasing, G10 cost_gate_deferred, outside window.
- Next: inspect cost-gate deferrals on NFP/FOMC days (stop, spread, cost share); `circuit_breaker` events should carry gate G6/G7 field (verify).
- Owed from owner: 20 labelled setups (data/reference/setups/setups_to_label.csv), real-DXY check before M5 (issue #1).

## Status 2026-12-02
- Cost gate is structural on EURUSD/GBPUSD: median R is 2.7-3.1x the quoted spread, only ~1-2% of scanner candidates pass 0.10 at OANDA spreads (USDJPY 17%, XAUUSD 39%). G10 formula is (spread+k_c+f_conv)/R, no double count; stop construction matches §10.2. Governance blocks loosening spread_gate_pct (G-bounds 0.05-0.10). Open: owner to state real venue spread/commission (k_commission is a venue measurement, §17.6). Uncommitted experiment: `spread_factor` in dataprep.
- Real DXY (MarketWatch/ICE daily, `data/reference/real_dxy_2019_2024.csv`, from owner's other session): check vs synthetic = corr 0.988 on 248 days (16:59 NY bar), 0.958 on 822 days (last M1 close at/before 17:00 NY), 0.883 (midnight alignment); FAILS 0.99. Worst days are single-day offsets and zero-return rows in the reference (e.g. 2022-10-05), so reference glitches likely dominate - issue #1 stays open pending a cleaned comparison.
- ECB 2024-04-11 added at 12:15 UTC (14:15 CEST; the pasted 11:15Z was wrong).

## Status 2026-12-03
- Venue: owner will likely fund a raw-spread ECN first (Scenario B: ~0.3 pip EURUSD + ~$7/lot round trip); OANDA retail kept as Scenario A. Not yet modelled in config.
- DXY: weekly return corr 0.9945 raw / 0.996 cleaned (daily 0.975 cleaned) -> passes 0.99 on weekly; owner-chosen interpretation, see `data/reference/real_dxy_weekly_check_result.json`. Manifest `real_dxy_check_owed` not changed yet.
- Smoke Mar-Jun 2024 USDJPY/XAUUSD (with events): 0 orders; G2 bias_flat ~75% of sessions (64/65 of ~85) is the dominant blocker, not the cost gate.
- Trader thesis received (owner trades GBPJPY, M5 entry chart, 1m BOS trigger). GBPJPY is NOT in the store/universe (Table 2.1); decision pending. base_risk_pct 1% is outside [G] 0.25-0.75%.

## Next session (2026-12-03 end of day)
1. Owner decisions pending: add GBPJPY to universe (and dollar-bias rule for crosses)? pre-fill setup labels as a provisional column?
2. Investigate G2 bias_flat (~75% of sessions on USDJPY/XAUUSD Mar-Jun 2024): print B1-B5 components on sample sessions.
3. Model venue Scenario B (ECN: spread ~0.3 pip + k_commission ~0.7 pip RT) via config, never loosening G-bounds.
4. Owner still owes: 20 setup labels (data/reference/setups/gallery.html), venue confirmation, textbook trade examples.
5. Dropped the uncommitted `spread_factor` experiment (venue cost belongs in k_commission / quoted spreads).

## Status 2026-12-04
- Owner decisions: GBPJPY added to TRADED (deviation from Table 2.1's 8); dollar bias for GBPJPY via USDJPY/GBPUSD proxy for B4 (NOT yet implemented in cascade - bias/dollar-agreement code still USD-pair only); provisional setup labels (`scripts/prelabel_setups.py` -> `label_provisional`/`label_basis`, rule-based, human_verdict untouched); venue = OANDA retail primary, ECN as M5 sensitivity.
- GBPJPY M1 download started via `scripts/oanda_m1.py download` (resumable; raw only). `build` NOT yet run (it rebuilds every instrument + manifest). `dataprep.gbp_per_quote_fn` handles GBPJPY (1/GBPJPY).
- Bias diagnosis (USDJPY Mar-Jun 2024, 85 sessions): B1 is 0 on only 4 sessions (+-2 otherwise), B2 never 0 (+-1), B3 mostly +1, B4 almost always 0 (3/85), B5 +-1. |B|>=3 on 25% of sessions = bias_flat 75%. G2 behaves as specified (max |B| 6, threshold 3); not a B1 bug.

## Status 2026-12-05
- GBPJPY: downloaded, built (QC PASS), copied into data/store (manifest backed up as `manifest.pre_gbpjpy.json`; `data/store_build/` holds the full rebuild and can be deleted). Signal TF M5 (owner). Cross proxy in cascade: B4 from GBPUSD x USDJPY leg biases (`Cascade.leg_bias`, `_cross_b4`; both LONG -> +1, both SHORT -> -1, else 0); dollar gate for crosses = "not contradicted" (flat/mixed legs pass); no DXY rho tests for crosses. JPY events (BoJ) are not in `tier1_events.csv`.
- Bias threshold 2 vs 3 (USDJPY Mar-Jun 2024): directional sessions 21 -> 26 of 85; default left at 3.
- GBPJPY July 2026 smoke (with legs): 0 trades. Daily bias is FLAT on owner's trade dates (13/20/23/31 Jul): B1 = -2 on 17 straight sessions (price in D1 premium during an uptrend) while owner went long. Spec B1 is a D1 dealing-range mean-reversion score; owner's discretionary entry uses a short-term Gann box -> methodology gap to discuss.

## Status 2026-12-10
- Owner: keep spec D1 B1 (4 trades too small a sample); a shorter-range B1 goes in as an M5 sensitivity run next to the ECN scenario, default unchanged. Owner does the 20 labels separately.
- BoJ MPM end dates added to `data/events/tier1_events.csv` as JPY/BoJ at 03:00 UTC (approx. announcement time, varies): 2024 (8) and 2026 (8) read from boj.or.jp/en/mopo/mpmsche_minu (past.htm, index.htm). July 2026 meeting is 30-31 Jul, so decision day = trade #014 date (31 Jul); announcement (~03:00 UTC) precedes the trade.
- GBPJPY July 2026 validation (scratch: ../jul_diag.py, ../jul_diag2.py): at threshold 3 all four trade dates die at G2 bias_flat (|B|=1 on each). Diagnostic at threshold 1 (NOT a config change): bias sign matches owner on #010 (long) and #013 (short), opposes on #011 and #014; setups then die at G7 chasing / G10 cost gate / G3 windows.
- 2026-12-10 owner-requested checks: BoJ 2024/2026 dates re-verified by hand against boj.or.jp (past.htm, index.htm; weekday-consistent), all 16 match the CSV. Stage-by-stage detection with gates off and bias forced to the owner's direction (scratch ../stage_diag.py): sweeps/displacements detected on all four dates but not near the journal entry times; owner's journal times (NY): #010 07:29, #011 09:05, #013 07:58, #014 15:52. Raw B1..B5 per trade date: 13 Jul -2/+1/+1/0/+1, 20 Jul -2/+1/+1/0/-1, 23 Jul -2/+1/+1/0/-1, 31 Jul +2/-1/+1/0/-1. bias_threshold untouched.
- 2026-12-10 B3 audit (scratch ../b3_diag.py): B3 is spec-literal and symmetric (strict 0.75 asymmetry, ties 0; one-sided pool set -> the lone side wins). At the 02:00 freeze the nearest Tier-A pool above AND below is the Asian H/L in 100% of sessions, so B3 = position inside the Asian range. Split +1/0/-1: USDJPY Mar-Jun 2024 54/12/20 (86 sessions); GBPJPY Jul 2026 13/3/7; GBPJPY 8 Jul-12 Aug 2024 (falling) 11/4/10. Goes negative on falls; no bullish default. Design question only; unchanged.
- Owner levels vs cascade (July 2026 GBPJPY, scratch ../diag3.py): #013 entry 218.372 = E2 OB mid (218.371) of the 02:35 setup (sweep of prev-day high, stop 218.430, rr 1.585 -> G8); owner stop 218.536 matches the later 04:10 setup (stop 218.530). 04:45 setup: cost gate defers it (cost share ~0.31-0.35), order_expiry 40/60 changes nothing; with cost gate off it dies at score 33 < floor 80 (HRLR). #010: entry 216.963 inside the E2 OB (216.662-217.056) but above EQ_d 216.923 (G7 chasing); E2 rr 1.293 -> G8. #011 band has unswept Tier-A Asian low 218.331 between entry and stop. #014 band holds only Tier-C swing highs. Journal times do not line up with prices in the data (entry prices were touched hours earlier).
- 2026-12-10 journal timezone: the owner's journal times fit the data at journal-minus-1h (NY), 4/4 within <=0.2 pip at the single M1 bar; the London (-5h) hypothesis fits only #014 (1/4). Converted NY times: #010 06:29 (lull block), #011 08:05 (ny_am/ny_sb; tier-A London-low sweep detected exactly at 08:05, extreme violated 08:20), #013 06:58 (lull block), #014 14:52 (pm_sb; no sweep in window). Chart timezone still to be confirmed by owner.
- `scripts/gate_funnel.py` = standard M5 gate funnel by venue (oanda quoted spreads vs ecn sensitivity: spread scaled to --ecn-spread, k_commission = --ecn-comm; ECN numbers are ASSUMPTIONS, config defaults untouched; forced-bias long+short union is diagnostic).

## Status 2026-12-10 (funnel sensitivity)
- `scripts/gate_funnel.py` now takes `--tf` (sensitivity override via `build_instrument_data(tf_s=)`; defaults unchanged, H1 -> TF_c H4 allowed only as an override) and auto ECN assumptions (header printed in the report). Results for 2026-05-01..08-01, forced-bias long+short union, in `docs/gate-funnel-2026-05-to-08.txt`. 2026 US/EUR/GBP Tier-1 events are NOT in the events CSV (2024 + BoJ only), so the window is slightly optimistic.
- Passing G10: FX majors on M5/M15 pass 0 of 7-30 setups on both venues; USDJPY M15 1 (score floor then fails); GBPJPY M5 0/23 oanda, 1/38 ecn; GBPJPY M15 0/8, 0/11; GBPJPY H1 1/1 and 2/2 (then score floor); XAUUSD M15 7/7 oanda, 8/8 ecn (long only). First real-data trade (diagnostic, forced long): XAUUSD 2026-05-21 11:15, -1.16R stop (4 orders placed, 1 filled).

## Status 2026-12-11
- Owner decisions: universe/timeframe changes must be decided on FEASIBILITY only (counts, cost share), never expectancy/P&L, and only via a signed v2.1 amendment (spec 15.6: arms are never used to select among variants); venue = OANDA retail primary, ECN sensitivity column only (ECN adds about one pass; wide stops are the lever); owner puts the OANDA practice token in `.env` himself (never ask for it); real-DXY check accepted on weekly returns (recorded in `data/store/manifest.json` dxy.real_dxy_check and `docs/dxy-check-record.md`, issue #1 closed); Tier-1 events sourced from official calendars (`data/events/SOURCES.md`, `scripts/build_events.py`, 263 rows 2021-2026).
- 17.3 exit criteria (owner): M3 = V1, reproduces all hand-labelled setups exactly and runs deterministically; M4 = V1 cost-model test passes (no mid fills) + null model + sensitivity surface produced; M5 = a V3 verdict whichever way it falls; M6 = all V1 drills pass on the practice account + two clean weeks before the V5 clock starts; M7 = governance review signed off in writing.
- Built: `fx_engine/backtest/` (costmodel V1 no-mid-fill check, reports, sensitivity surface, null model, v1_replay), `Cascade.setup_log` / `cost_samples` audit hooks (no decision effect), `scripts/v1_check.py`, `scripts/m4_plumbing.py`, label format `docs/labelling-format.md` + `docs/labels_v1_template.csv`. Plumbing only: no full-history P&L run.
- Spec 15 numbers were later supplied by the owner (see Decisions in force); the full 15.4 field list is still not in the repo, so reports use a generic field set.
- `gate_funnel.py` records COUNTS ONLY (no R/P&L); 5-year real-bias funnel results in `docs/` when finished.

## Decisions in force (2026-12-11, end of day)
- Venue: OANDA retail PRIMARY; ECN is a sensitivity column only. G10 and ALL [G] bounds untouched; defaults (incl. bias_threshold 3) untouched.
- DXY: weekly-return check (0.9945) accepted by owner as an interpretation; issue #1 closed; re-test if a Bloomberg export arrives.
- Spec 15 numbers (owner-supplied): V1 = reproduce all 20 labelled setups + no reviewer-rejected setup + look-ahead/determinism/cost-model(no mid fills)/kill-switch drills. V2 (years 1-3, calibration only) >= 200 trades. V3 (years 4-5, never examined) >= 150 trades, expectancy > +0.15R, PF > 1.25, max DD < 12R, expectancy > 0 at 1.5x spread; report break-even spread multiple at 0.5/1.0/1.5/2.0x. 15.2: any undocumented tuning run invalidates OOS. Need ~67/yr (V2) and 75/yr (V3), pooled across the universe.
- Universe/timeframe choices come from YEARS 1-3 COUNTS ONLY (years 4-5 split at 2024-12-15; report y4-5 as totals only). No expectancy/P&L on candidate arms. "V3: cannot be satisfied, insufficient trades" is a valid M5 verdict. If every arm falls short, the amendment may only raise trade count (wider pooled universe, more instruments), NEVER loosen G10.
- The v2.1 amendment is DRAFT-ONLY until the owner signs it.
- Owner's journal (Traders Casa) chart clock = UTC+1 (raw-data fit 20/20, see Status 2026-12-23). Chart timezone item CLOSED by the owner 2026-12-23. Still do not hardcode the offset.
- Never ask for the OANDA token; owner puts it in `.env`.

## Status 2026-12-12 (sanity check, INTERIM)
- 5y OANDA real-bias funnel (`docs/gate-funnel-5y-real-bias-oanda.txt`): 0 orders, 0 fills in every arm. NOT yet treated as a finding: the owner asked for a bug check first. `docs/post-hoc-arm-options.md` records it with option E (bias gate review).
- Regression PASSED: `gate_funnel.py` on XAUUSD M15 OANDA 1 May-1 Aug 2026, forced long, reproduces the 3-month numbers exactly (22 sweeps, 8 confirmed, 4 orders, 3 score deaths, 7 G10 passes, 1 fill). Real bias same window: 4 armed sessions / 66, 3 sweeps, 0 confirmed. Forced-run score passes cleared the floor by 14-20 pts; 3 deaths = 2 HRLR (floor 80) + 1 no-divergence/path-obstructed. Open question: is the bias gate too strict by design (components cancel, B3 = Asian range position, |B|>=3) or just doing its job. Any change to bias_threshold / B components = years 1-3 feasibility counts only, owner sign-off, never P&L. Nothing tuned.
- New diagnostics: `scripts/gate_funnel.py --score-log`, `scripts/bias_coverage.py` (freeze-only per-session bias records + DXY coverage), `scripts/bias_report.py`, `scripts/sanity_resume.sh` (resumes everything).

## Status 2026-12-15
- ECN (assumed 0.3x OANDA median spread + commission, unconfirmed) years 1-3 pooled: 20 G10 passes vs 7 on OANDA, 1 order, still 0 fills. Years 4-5 totals: 0 orders, 0 fills (not used for decisions).
- XAUUSD armed in 5.4% of years 1-3 sessions (42/775); 20 sweeps, 1 confirmed (dies at stop width), nothing reaches G10. The forced-bias 7/7 G10 passes came from arming every session.
- Cost gate binds on EUR/GBP/JPY pairs (armed 16-30% of sessions, stops only a few x spread); bias binds on gold. Strict dollar mode (flat dollar = disagree; dollar flat ~64% of sessions) kills 1,031 of 1,934 directional sessions on the 8 dollar-gated instruments. See `docs/post-hoc-arm-options.md` 2c and `docs/cross-tab-armed-vs-funnel-y13.txt`.
- All 7 G10 passes sat at |B|=3, scores 34-56 vs floors 60 or 80 (4 HRLR, 6 with the -12 path penalty, divergence absent in all 7). A neutral, nested, divergent, unobstructed Tier A setup scores about 84, so the floor is reachable.
- No bug found (regression exact; no component missing; DXY/events/s_norm cover 2025-26). This is not independent proof: V1 on the owner's labels is the real correctness test.
- OPEN QUESTION (log only, logic untouched): path-obstruction penalty (-12) fires on 6 of 7 passes; owner decision has no distance filter, and DOLs are far (RR 2-5), so an opposing H1+ array almost always overlaps the path. Ask next session whether this is intended to be that broad.
- Owner approved IN PRINCIPLE counts-only sensitivities S1 permissive dollar, S2 bias_threshold 2, S3 both, years 1-3 only, OANDA, decision rule = fills per year vs 67. Pre-registered in `docs/sensitivity-prereg-2026-12-15.md` (written before any run; log section must be filled when run). NOT STARTED; start only after the per-year table lands.
- Amendment v2.1 primary arm stays BLANK; draft-only until owner signs.

## Status 2026-12-21
- Per-year funnel years 1-3 is in (`docs/per-year-funnel-y13.txt`, `docs/post-hoc-arm-options.md` 2d). Determinism check: all 14 combos in `../fun_y13` match the earlier five-year run's years 1-3 counts exactly. No year produces an order; 2022 has 5 G10 passes, 2023 and 2024 one each.
- `gate_funnel.py` has `--cfg key=value` (repeatable; defaults untouched when absent; [G] violations still raise; regression exact). Leg-config decision (owner approved, logged in the prereg file BEFORE any S run): GBPUSD/USDJPY leg cascades inherit the same override as the main cascade.
- S1-S3 STARTED 2026-12-21 (`bash scripts/sensitivity_s123.sh ../sens 3`, outputs `../sens/S1..S3`, month progress in each job's `.log`). At wrap-up (19:34) S1 only: 0 of 14 finished (S1 EURUSD M15 near done; EURUSD M5 and GBPUSD M5 about 27% through); S2 and S3 not started; GBPJPY M5 runs last. Do not read or draw conclusions from partial S results.
- Arm-projection rule (owner, 2026-12-21): count each instrument once per arm using only that arm's timeframe; the per-year table pools combos and is not an arm trade rate. Recorded in the prereg file.
- Labels: owner is doing the 20 labels next (`data/reference/setups/labels_v1.csv` did not exist at 2026-12-21).

## Status 2026-12-22
- S1-S3 COMPLETE (14/14 each, no errors; logged in `docs/sensitivity-prereg-2026-12-15.md`; table `docs/arm-pool-y13.txt` via `scripts/arm_pool.py`). Fills per year = 0.0 for every arm (A1, A2, C1-C3) under baseline, S1, S2, S3 vs 67 required. Upstream improves (armed 1,863 -> 4,203, confirmed 249 -> 587 all combos) but A1 under S3 has only 10 G10 passes in 3 years. Recommendation written in `docs/post-hoc-arm-options.md` 2e/3b: no arm reaches 67; verdict "V3 cannot be satisfied, insufficient trades" on this evidence, pending V1; primary arm BLANK; path-obstruction (-12) question left for the owner. C3 in ARMS double-lists GBPJPY/USDJPY (two TFs): not a valid single-TF arm.
- Labels still absent (`data/reference/setups/labels_v1.csv`).

## Next session (start here)
1. If `data/reference/setups/labels_v1.csv` exists: `python scripts/v1_check.py` FIRST and report.
2. Owner decisions pending: path-obstruction penalty question; whether to accept the verdict (option c) or commission a v2.1 redesign; amendment primary arm stays blank until signed.
3. If V1 shows detection bugs: fix, then rerun the funnel (`scripts/funnel_y13.sh`, `scripts/sensitivity_s123.sh`) and re-pool (`scripts/arm_pool.py`).
4. M4 plumbing when wanted: `python scripts/m4_plumbing.py` (diagnostic window and synthetic data only; load is light now). Open build: E4 breaker, OB/breaker builders, pyramiding, SD-projection runner.
5. Owner-owed: 20 labels (gates V1), SOURCES.md spot-check, Bloomberg DXY export, OANDA practice account (token in `.env` by the owner; never ask for it).
- Scratch outside the repo (`C:\\Users\\nafim\\work\\`): KEEP `sanity/`, `fun5y/`, `fun_y13/`, `sens/`, `cal/`, `events_2024_manual_backup.csv`, `venv/`; everything else listed in earlier notes is deletable one-offs (`fun/`, `fun2/`, `fun5y_old/`, `patch*.py`, `*_diag*.py`, `smoke*`, `build*.log`, etc.).

## Status 2026-12-22 (later)
- Owner decisions: path-obstruction -12 penalty LEFT AS IS (open design question, no variant run). Verdict recorded as PROVISIONAL in `docs/provisional-verdict.md` ("V3 cannot be satisfied, insufficient trades", pending V1); primary arm BLANK; no new arms, sensitivities or parameter changes.
- G10 passers' deaths (existing outputs): baseline 7/7, S1 12/12, S2 10/10 died at the score floor; S3 18/19 at the floor, 1 order placed, 0 fills. G8 precedes G10 in the engine, so nothing dies at R:R after G10.
- Labelling: the old gallery (`data/reference/setups/gallery.html`) is NOT blind (captions and chart lines show engine classification; `setups_to_label.csv` has `label_provisional`). Use `scripts/make_blind_gallery.py` -> `data/reference/setups_blind/gallery_blind.html`, fill `docs/labels_v1_template.csv`, save `data/reference/setups/labels_v1.csv`. No human_verdict suggested or pre-filled.

## Status 2026-12-23
- Owner's trading journal (PDF, 16 trades; NOT in the repo; AI-written grades ignored) received as background only. Trades are years 4-5: no engine run, no tuning, outcomes/win rate not evidence, never used for the 20 labels.
- Clock check (raw OANDA GBPJPY M1 lookups only; scratch script outside the repo): for Traders Casa backtests #004-#011, #013, #014, #016, logged prices fall inside the M1 bar range at the logged minute on 20/20 events at UTC+1 vs 2/20 at UTC (corrected 2026-12-23; was mis-stated as 3), including #008+ whose chart label reads "UTC". #007 times are approximate and fit neither (exit price traded only 12:37-12:49 UTC). Entries in NY: #004 08:51, #005 13:35, #006 08:08, #008 09:56, #009 09:48, #010 06:29, #011 08:05, #013 06:58, #014 14:52, #016 10:57. Measurement only; offset NOT hardcoded.
- `docs/journal-vs-spec.md`: one-page style-vs-rules comparison (differences only, no recommended rule changes).
- Next session: unchanged from the 2026-12-22 list (labels first; if `labels_v1.csv` exists run `scripts/v1_check.py` first).
- Labelling made hand-doable (owner request 2026-12-23):
  - `docs/labelling-guide.md` states every rule in plain English: pools A/B/C, sweep, BOS vs CISD, qualifying gap, E1/E2/E3, stop, G7, G8 via the DOL, G10, the 20-bar limit and final_state. It includes a column checklist and a worked example with invented prices (ABCUSD).
  - `scripts/make_blind_gallery.py` was rewritten to show raw data only:
    - Charts: an overview, two zooms and an ATR panel. Every chart shows the same reference levels (prev day/week, Asian, London), shaded windows and Tier-1 events, with nothing marked as swept.
    - Per setup: a level table and `data/<id>_bars.csv` (NY times, mid OHLC, ATR signal/M15/H1, spread, s_norm, rho60, window), plus `<id>_tfc.csv` (context timeframe, 300 bars back).
  - ATR, rho and levels use independent code. Cross-checked against the engine's data prep: ATR matches within 5e-7 (rounding) and levels match exactly on 2 setups.
  - Optional `IDS` args refresh single setups without rewriting the page. A full run takes about 7.5 min.
- OPEN, owner decision (not changed): the score (Stage 6) and the event calm test cannot be judged by hand. Options are in `docs/labelling-guide.md` §10 (leave final_state blank for setups that pass G10, add a "reaches score" value, choose setups that die earlier; avoid the 4 event sessions, etc.). V1 requirements are unchanged.

## Status 2026-12-23 (later): owner decisions on labelling
- Score: option (b). New `final_state` value `SCORE` means the setup passed every gate through G10. `v1_replay.final_state_matches` accepts PENDING, or ARMED via score_below_floor. **V1 labels do NOT validate the score stage.** Tests are in `tests/test_v1_replay.py`.
- Calm test: option (a). Sessions S10334, S18590, S18770 and S19535 each have a pair Tier-1 event between the session start and one hour after it ends, so they were removed from `docs/labels_v1_template.csv` (now 56 rows). The gallery page still shows all 60 until it is rebuilt.
- Pilot:
  - `docs/labelling-order.csv` is made by `scripts/make_label_order.py`: seed 20261223 over the sorted template ids, with no engine results used.
  - The pilot is S10513, S18595, S14099, S14735 and S13411; it is saved to `data/reference/setups/labels_pilot.csv`.
  - `v1_check.py` reports fewer than 20 labels as "PILOT, not a V1 pass" (exit 3).
- Separate score check: `scripts/score_check.py` writes `docs/score-check-baseline-y13.txt`.
  - Coverage: the 7 baseline G10-passers, a written-table mapping from logged inputs. None of them falls in a labelling session.
  - The only gap: written factor 7 has no value for a non-A DOL with RR>=3, and the engine gives 6 (GBPJPY M5 2022-05-23). The outcome is unchanged (52 or 46, both below 60).
  - Reported only; nothing was fixed. Inputs such as nesting, divergence, environment and path were taken from the log, not recomputed.
- Next session: if `labels_pilot.csv` exists, run `python scripts/v1_check.py data/reference/setups/labels_pilot.csv` first and report.
- OPEN SPEC QUESTION (owner 2026-12-23; leave as is): scorecard factor 7 (target geometry) is written as "Tier-A DOL & RR>=3 -> 10 / RR 2-3 -> 6". It gives no value for a non-Tier-A DOL with RR>=3. The engine scores that case 6, which is not changed. Evidence: `docs/score-check-baseline-y13.txt` (GBPJPY M5 2022-05-23, outcome unaffected).
- `data/reference/setups/labels_pilot.csv` created (gitignored): the 5 pilot rows, with only the pre-filled columns filled. `v1_check.py` and `load_labels` now accept Excel output: BOM/UTF-8/cp1252, and UK DD/MM/YYYY [HH:MM[:SS]] dates normalised to ISO. Unreadable cells stop the run with `LABEL FILE ERROR` naming the row id and column (exit 2). Tests are in `tests/test_v1_replay.py`.

## Status 2026-12-24: strategy v3 DRAFT (v2.0 frozen)
- Owner asked for a looser v3 based on their own style; `docs/strategy-v3.md` is a DRAFT, unsigned, no v3 code and no v3 backtest. GBPJPY only, M5 structure + M1 BOS market entry, single target at opposing liquidity, min R:R 1.3 gross (net reported), stop beyond the further of sweep extreme / last M5 swing + 0.25 ATR(M5), never moved; cost limit 15% of R (owner approved) + 1.5x s_norm; score grades only.
- Conflicts listed in its section 1, NOT applied: removing D1/H4 premium-discount leaves the v2.0 bias max |B|=2 (threshold 3 unreachable) -> needs owner's bias answer (Q1); no leverage caps GBPJPY risk at ~0.10% (median stop) per trade; 1.3 gross = 0.96 net at the 15% limit; [G] loosenings (min_rr, spread_gate_pct, TP1 ladder, max stop cap 1.5 proposed) need the owner's signature on section 10; May-Aug 2026 proposed as "already seen" (earlier GBPJPY diagnostics touched May 2026 too).
- 8 multiple-choice questions for the owner in section 9 (bias, sweep timing, pool tiers, 5m break strength, entry location, P/D range, target, USD news for GBPJPY). Do not build v3 until answered and signed.
- Spread report + stop-room proxy (GBPJPY years 1-3 only, no outcomes): `scripts/v3_spread_report.py` -> `docs/v3-spread-report-y13.txt`. Median spread 2.8-2.9 pips 02:00-16:00 NY (17:00 hour 13.6), min stop at 15% ~16-17 pips; proxy stops exceed 1.0 x ATR(H1) 22% of the time (p90 1.41) -> proposed cap 1.5.
- CPI (US/UK/JP) from official calendars in `data/events/dates/cpi_*.csv`, built ONLY into `data/events/events_v3.csv` (`scripts/build_events.py --v3 --write`). `tier1_events.csv` unchanged (byte-identical after regeneration). Sources in `data/events/SOURCES.md`.
- `docs/journal-vs-spec.md` stop row corrected: v2.0 stop goes beyond the sweep extreme when that is FURTHER from entry.
- Next: owner answers section 9 and signs section 10; then step 0 of the test plan (build + checks, no market results). Labels (v2.0 V1) remain owed separately.

## Status 2026-12-24 (later): strategy v3 revision 2 (owner's answers), still UNSIGNED
- `docs/strategy-v3.md` rewritten with the owner's Q1-Q8 answers (they replace earlier v3 choices): bias = sign of last body-close BOS points H4 +-2, H1 +-2, D1 +-1 at 02:00 (never flat); Tier-A sweeps from 19:00 the evening before; 5m BOS + FVG (no leg size, OB logged); pullback into the H1 swing-range half, entry <= 0.25 ATR(M5) past the midpoint; 1m BOS or three 1m candles, enter next 1m open; setup lives to 15:30; nearest opposing pool any tier, next one out if < 1.3R; skip if an unswept Tier-A level sits between entry and stop or within 0.20 ATR(H1) beyond it; 09:00-12:00 is an entry window (macros keep score points); GBPJPY news list GBP BoE/CPI/labour, JPY BoJ/CPI, USD CPI/NFP/FOMC/ISM/adv GDP.
- 16 open questions R1-R16 in section 10 (swing rules, timing of the 5m break, range fixing, confirmation details, re-use after rejection/trade, target for the death rule, score points, 90-min boundary, sweep limits). Do NOT build, count trades or look at results until answered and section 11 is signed.
- Events: UK labour market (ONS), ISM Manufacturing (ISM releases via PR Newswire; ismworld.org login-walled; 2021-11-01 missing), US advance GDP (BEA) added to `data/events/dates/` and ONLY to `events_v3.csv` (611 rows); `tier1_events.csv` byte-identical. Yen interventions logged in `data/events/jpy_intervention_info.csv` (info only, MoF).
- Double-event rule, years 1-3, v3 GBPJPY list (`scripts/v3_double_events.py` -> `docs/v3-double-events-y13.txt`, calendar only): 3 sessions blocked (2022-04-01, 2023-09-01, 2024-11-01), all NFP+ISM exactly 90 min apart (inclusive boundary). v2.0 list: 0.
- Sweep limit 0.75 x ATR(M5) = about 4-9 pips by hour (Asian hours tightest); options S-a..S-f in section 6, unchanged.

## Status 2026-12-26: strategy v3 revision 3 (owner's R1-R16 answers), still UNSIGNED
- `docs/strategy-v3.md` §2/§6/§8/§10 carry the owner's R1-R16 answers (table in §10.1): bias swings k=2, last break always counts; Tier-A sweep limits = spread (S-f) to 1.20 x ATR(M5) (S-c); 5m BOS only (CISD logged), closes at/after 02:00, any time before 15:30 while the sweep extreme holds (12-bar expiry dropped); H1 range fixed at the 5m break; reach = wick; 1m BOS k=2 or three close>open candles after the reach bar; setup survives a gate rejection (fresh confirmation needed); after a trade a new sweep + 5m break, max one re-entry only after a stop-out; death level = nearest opposing Tier A level fixed at the 5m break; latest 5m break wins; score factor 6 kept 10/6/0, bias strength 2/4/6, R:R 10/6/0; 90-min rule inclusive.
- §1.4 lists all 7 [G] loosenings (spread gate 0.15, min_rr 1.3 gross, no stop steps, max stop 1.5 proposed, S6 sweep outside windows, G7 tolerance + H1 range, SWEPT 12-bar expiry) plus G3 (5m break outside windows, not [G]-tagged).
- Open before sign-off: R17 fresh confirmation, R18 re-entry size/DOL analogue, R19 PM Silver Bullet conditions (revision 2 misquoted v2.0 §11.2; corrected), R20 death-level details, R21 spread for S-f, R22 coding draft readings (warm-up, swing choice, ATR timing, etc.). Do NOT build, count trades or look at results until answered and §11 signed.
- ISM dates each checked on their own PR Newswire release page (`data/events/dates/ism_mfg_check.csv`): 61/62 confirmed, 2021-11-01 added (events_v3 now 612 rows), 2025-09-02 NOT confirmed (page 404; secondary sources agree, row kept). `tier1_events.csv` byte-identical. Double-event count unchanged (3 sessions).

## Status 2026-12-26 (later): strategy v3 revision 4 (R17-R22 answered), still UNSIGNED
- `docs/strategy-v3.md` now opens with a one-page plain-English rule summary. R17-R22 built into sections 2/6/8/10: fresh confirmation = new reach of the half + an M1 swing confirmed after the rejected bar; re-entry 0.5x (0.5R), only if the stopped trade's target not reached, never in PM SB; PM SB = entry window at 0.5x, only if no earlier trade that session; death level = wick, unswept Tier A only, none -> no death by level; S-f uses the stored spread of the M5 bar that made the extreme and replaces 0.05 x ATR; all eight R22 readings confirmed. Owner reads the body-close rule as structure breaks only.
- Section 12 now states half-size accounting (no limit changed): every trade counts 1 towards the 100/50 minimums; R size-weighted (half stop = -0.5R); expectancy = sum of weighted R / number of trades; PF, DD, 1.5x spread and loss limits on weighted R; random entries copy the matched trade's size. Note: v2.0 code adds UNWEIGHTED R, so this is a deliberate v3 difference.
- Final read found two open points that change which trades are taken, asked as R23 (does a sub-spread touch consume a level under the v2.0 0.05 x ATR(M15) consumption rule) and R24 (new same-side sweep while a setup is live: replace at once vs keep until a newer 5m break). Coding readings applied closest to v2.0 are listed in section 10.4 (C1-C9) for the owner to see before signing.
- Do NOT build, count trades or look at results until R23/R24 are answered and section 11 is signed.
