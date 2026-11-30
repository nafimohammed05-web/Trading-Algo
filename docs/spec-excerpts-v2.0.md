# FX Decision Engine v2.0 - spec excerpts (verbatim, pasted by the project owner 2026-11-29)

Source: "Liquidity-Driven Intraday FX Execution Framework" v2.0 PDF. Only the sections below are held in the repo.
Where Appendix A and the body differ, Appendix A governs. Tags: [G] governance, [E] engineering default, [C] corpus-asserted.

## 7.2 Session window schedule (NY local time)

| Window | Time | Class | Score | Note |
|---|---|---|---|---|
| London Open | 02:00-05:00 | Primary | 7 | |
| London Silver Bullet | 03:00-04:00 | Premium | 15 | sub-window of London Open |
| London lull | 05:00-07:00 | Blocked | - | no entries |
| New York AM | 07:00-09:00 | Primary | 7 | |
| NY AM Silver Bullet | 08:00-09:00 | Premium | 15 | sub-window |
| Macro 09:50 | 09:50-10:10 | Secondary | 12 | FX only when DXY active and directional; weight halved otherwise |
| Macro 10:50 | 10:50-11:10 | Secondary | 12 | as above |
| NY lunch | 12:00-13:30 | Blocked | - | |
| PM Silver Bullet | 14:00-15:00 | Secondary | 12 | reduced size (11.2); only when the morning session produced no trade |
| Final-hour macro | 15:15-15:45 | Blocked | - | inside the no-new-entry period; management only |

Window boundaries: C. Score weights: E.

## 7.3 Hard temporal limits

| Time | Action |
|---|---|
| 02:00 | Compute and freeze session bias and dollar bias; map all pools |
| 15:30 | Cancel all resting orders; no new entries |
| 16:55 | Liquidate all positions at market |
| 17:00 | Assert flat; log any breach as a critical fault |

## 4.3 Primitive definitions
Structural primitives are computed on mid prices; fills, stops and costs on bid/ask. All structural confirmation is on CLOSING prices (body-close rule, [G]).

- 4.3.1 Swing: bar i is a swing high if high[i] > high[i-k] and > high[i+k] for all k in {1,2} (k=3 option). Confirmed only after k bars have closed beyond it; never act on an unconfirmed swing.
- 4.3.2 Pools. Tier A (C): previous day H/L; previous week H/L; Asian session H/L; London session H/L - extreme of the period, closed bars only, un-breached since formation. Tier B (E): two or more confirmed same-type swing points within 0.15 x ATR(14, M15) of one another, none breached by a body close. Tier C (E): any confirmed swing on TF_c not already A or B. A pool is consumed once price has traded beyond it by more than 0.05 x ATR(14, M15); consumption is permanent within the session.
- 4.3.3 Inefficiency (FVG): bullish at bar i when low[i] > high[i-2]; bearish when high[i] < low[i-2]. Interval between the two prices; midpoint is the CE. Admissible only if height >= 0.15 x ATR(14, TF_s) [E]. Live until price closes fully through it in the opposing direction, then it inverts.
- 4.3.4 Order block: last down-close bar before an upward displacement leg that breaks structure (bearish symmetrical). Mean threshold = midpoint of the bar's full range. Breakers use bodies, not wicks.
- 4.3.5 Inverted inefficiency: confirmed when a bar body closes beyond the far edge by >= 0.10 x ATR(14, TF_s) [E].
- 4.3.6 CISD: bullish when a bar closes above the high of the most recent consecutive run of down-close bars; bearish when it closes below the low of the most recent run of up-close bars.

## 4.4 Spread notation
s_norm(t) = median spread in the same 5-minute time-of-day bucket over the trailing 20 sessions, recomputed daily; a thin or event-distorted bucket falls back to the median of its two neighbours. cost_rt = s_t + k_c + f_conv; c = cost_rt / R.

## 7.4 Macroeconomic event blackout

| Phase | Window | Behaviour |
|---|---|---|
| Pre-event | T-60 -> T | No new entries; positions reduced to 50% with stop to entry (default: close them); resting limits cancelled |
| Impulse | T -> T+15 (min) | Complete stand-down; structure formed here is discarded |
| Settling | T+15 until Calm(t) first holds, no later than T+120 | Stand-down until calm passes; if not calm by T+120 the pair is blocked for the rest of the session |
| Re-engagement | 30 min from first calm bar | 0.5x size, only a complete Stage 3-6 sequence formed entirely on bars at which Calm holds |
| Normal | thereafter | Full rules, subject to session windows |

Calm(t) is TRUE at M1 bar t if, for each of the last calm_bars (5) consecutive M1 bars: (a) s_t <= calm_spread_mult (1.5) x s_norm(t); (b) mean TR_M1 over the last 5 bars <= calm_range_mult (1.5) x TR_base. TR_base = median M1 true range over [T-90, T-60], falling back to the trailing 20-session median at that time of day when that window is contaminated by another event. If Calm fails on any bar during re-engagement the pair returns to settling and any sequence including a non-calm bar is discarded. Evaluated per currency in the pair; both must be calm.

Tier-1 events (blackout applies to both currencies of the pair): USD CPI, NFP, FOMC decision and statement, FOMC minutes, PCE, advance GDP, ISM Manufacturing; EUR ECB decision and press conference, flash HICP, German ZEW/Ifo; GBP BoE decision and minutes, CPI, labour-market report; JPY BoJ decision and outlook report, any MoF intervention statement; AUD/NZD/CAD RBA/RBNZ/BoC decisions, CAD employment, and for USD/CAD EIA crude inventories; XAU is blacked out on the USD list.
Escalation: two Tier-1 events for the same pair within 90 minutes -> the whole session is blocked for that pair.

## Appendix A (implementation notes, from the pasted pseudocode)
- Stage order in on_bar_close: kill switch -> compliance -> 16:55 liquidate -> 15:30 cancel/manage -> bias at 02:00 (G2, dollar agrees) -> temporal (G3 window, G4 blackout + calm, 7.5 rho kill) -> sweep (G5) -> displacement (G6) -> entry array/gates/score -> size/place.
- TF_s = M5 for EURUSD and GBPUSD, M15 for all others; TF_c one step above (M15 / H1).
- Loss limits in R: daily halt 2.0R, weekly 5.0R. Max slippage 0.15 x ATR(14, TF_s). The dollar index fails closed when missing, stale > 2 signal bars, or failing its validity check.
- Full pseudocode for bias, environment classification, ladder, sizing and kill switch was pasted but is not reproduced here; it belongs to M3+.

---
## Added 2026-11-29 (second paste)

### 4.3.2 session hours for Tier A
London session H/L = 02:00-05:00 NY window, closed bars, cleared at the 17:00 rollover. Asian session: spec gives no explicit hours ([C]); default [E] window 19:00 NY (prior day) -> 02:00 NY pending corpus study (§18) (the paste also mentions the conventional 19:00-00:00 but says to use 19:00->02:00). Previous day/week H/L at the 17:00 rollover, closed bars.

### 8 Sweep (S1-S6)
S1 pool un-consumed since formation [C]; S2 excursion >= 0.05 x ATR(14,TF_s) [E]; S3 excursion <= 0.75 x ATR [E]; S4 a bar closes back on the origin side within N_sweep=3 bars of the excursion [E]; S5 direction opposes bias (buy-side sweep -> short only) [C]; S6 sweep inside an approved window [G]. On qualification: SWEPT, sweep_extreme = max/min of excursion bars, tier A/B/C, expiry = bar_index+12. Tier consequences: A score 20 full size runner; B score 13 full size runner only if score>=75; C score 7, 0.5x size, no runner, full exit at TP2. Multiple: one excursion sweeping several pools -> highest tier; two same-direction sweeps with no displacement between -> only the latest live; opposite directions within 6 bars -> ROTATIONAL, both discarded [E]. SWEPT expiry: Stage 4 not complete within 12 bars -> ARMED, pool marked consumed, no extension [G].

### 9 Displacement (all within N_conf=12 bars of the sweep, same leg)
D1 body-close beyond most recent opposing confirmed swing (BOS) or the CISD run-extreme; wicks never qualify [C]. D2 leg range (sweep_extreme -> leg terminal extreme) >= 1.5 x ATR(14,TF_s) [E]. D3 >=1 qualifying inefficiency (height >= 0.15 ATR) inside the leg [C]. 9.2 E_d = |close[b]-close[a]| / sum(high-low, a..b); >=0.50 LRLR (+12, full size); 0.30-0.50 NEUTRAL; <0.30 HRLR (-10, half size, score floor 80, no runner). 9.3 K = live opposing PD arrays on TF_c+, P = un-breached opposing Tier A/B pools between price and DOL; LRLR if K+P<=1 and E_d>=0.5 and dxy aligned; HRLR if K+P>=3 or E_d<0.3 or dxy opposes; else NEUTRAL.

### 10 Entry
Resting LIMIT into the retracement only. 10.1 priority E1 FVG (CE; stop far edge+buffer), E2 order block (range midpoint; far extreme+buffer), E3 inverted FVG (CE from the new side; far edge+buffer), E4 breaker (body-to-body midpoint; beyond body extreme+buffer). 10.2 stop_buffer = 0.10 x ATR(14,TF_s) beyond the far edge; if the far edge is nearer to entry than sweep_extreme, stop goes beyond sweep_extreme; stop distance > 1.00 x ATR(14,H1) -> reject the trade [G], never tighten. 10.3 G7: EQ_d = midpoint of sweep_extreme <-> leg terminal extreme; long entry <= EQ_d, short >= EQ_d; wrong-half arrays rejected, wait for a lower-priority array in the right half; absolute. 10.4 lifecycle: order expiry 20 bars; cancel on adverse body close through the array, DOL consumed, window close, 15:30; spread > 3 x s_norm -> lockout 10 min + cancel. 10.5 fill <60% = treat as full at filled qty; slippage > 0.15 ATR -> close at market, execution_fault [G]. 10.6 G10: cost_rt/R <= 0.10 AND s <= 1.5 x s_norm; R from literal order prices with spread inside (ask at long entry, bid at long stop); backtests filling on mid are inadmissible [G].

### 11.1 Scorecard (10 factors + path penalty, clip 100, floor 60; HRLR floor 80)
1 swept tier 20/13/7; 2 temporal (silver bullet/macro/other) 15/12/7; 3 HTF nesting (H4-D1/H1/TF_s only) 15/9/3; 4 cross-asset divergence (confirmed/absent/contradicted) 12/6/-15; 5 environment 12/0/-10; 6 displacement >=2.5 ATR/1.5-2.5 ATR 10/6; 7 target geometry (Tier-A DOL & RR>=3 / RR 2-3) 10/6; 8 bias strength |B|>=5/4/3 6/4/2; 9 weekly profile 0; 10 cost efficiency c<=.04/.04-.07/.07-.10 6/3/0; P path obstruction -12.

### Event calendar & setups
17.2 points to a news-integration architecture doc (`claude/news-integration-architecture.md`, project docs) that was NOT pasted. Interim: manual CSV `ts_utc,currency,name`. s_norm bucket masking by event deferred to M3. 17.3: 20 hand-labelled setups (user task) with sweep/D1-D3/array/G7/state-transition labels; engine must reproduce them exactly (V1).

---
## Added 2026-11-29 (third paste): §6 Bias engine
dealing_range = two most recent confirmed swings of opposite type (D1; H4 for B5); EQ = midpoint; EQ_TOL = 0.15 x ATR(14, TF) [E]. B = B1+B2+B3+B4+B5+W_WEEKLY x B6 (W_WEEKLY = 0 [C]); +3 LONG, -3 SHORT, else FLAT (dormant all session); computed once at 02:00 NY, frozen, mid-session flip prohibited [G].
B1 (+-2, D1, [C]): px < EQ-tol +2; px > EQ+tol -2; else 0. B2 (+-1, [E]): most recent D1 CISD, 0 if older than 10 trading days. B3 (+-1, [E]): distances in ATR(14,H1) to nearest un-breached Tier-A pool above/below; d_up < 0.75 d_down -> +1; d_down < 0.75 d_up -> -1; else 0. B4 (+-1, [E/C]): gate 1 |rho60| >= 0.60 on TF_s (log-returns vs DXY); gate 2 divergent swing inside an H1+ PD array or within 0.25 ATR(H1) of the DOL; lookback 20 TF_s bars: pair lower low + DXY fails higher high +1; pair higher high + DXY fails lower low -1; both confirm 0; USD-base pairs "invert the signs"; rho_kill 0.35 sign-flip kill [G]. B5 (+-1, [C]): px vs H4 EQ, exact midpoint. B6: wired, weight 0.
6.8 dollar bias: B1+B2+B3+B5 on DXY (no B4); >= +3 USD long, <= -3 USD short, else flat. Strict agreement: USD-quote pair LONG needs USD short, SHORT needs USD long; USD-base pairs (JPY, CHF, CAD) LONG needs USD long, SHORT needs USD short; flat dollar fails (permissive mode allows it). Fails closed on missing/stale(>2 signal bars)/invalid DXY. Gold long-only (C5).

Interpretations in `engine/bias.py`: B5 px (prose H4 close vs Appendix D1 close -> Appendix default, switchable); "lower low" = new 20-bar extreme at the last bar; USD-base divergence mirrors the DXY series (a literal sign inversion would score confirmations as divergences - CONFIRM); two different kill readings of G1 (B4 sign-flip kill vs stage-2 decoupling |rho| < 0.35) both implemented separately.

---
## Added 2026-11-29 (fourth paste): owner decisions, DOL, K/P, §12 targets
Owner decisions: B5 uses the H4 close (§6.5 prose authoritative; Appendix D1 line is a copy-paste error). USD-base divergence mirror confirmed. G1 kill: |rho60| > 0.35 with flipped sign kills the ENTIRE cascade for the instrument this session [G]; rho_min_smt (0.60) only zeroes B4 [E]. "Lower low"/"higher high" = new 20-bar extreme at the current TF_s bar.
DOL: selected once at Stage 1, frozen; nearest un-breached pool in the bias direction by PRICE DISTANCE (not tier rank) over prev week/day, London, Asian, Tier B, Tier C; pools within 0.20 x ATR(H1) merge into one composite whose DOL is the outer extreme [E]; consumed when price trades beyond it -> next qualifying pool; none left -> MANAGING (trail only).
K: un-filled opposing arrays (OB, FVG, inverted gap, breaker) at/above min_tf (H1; the paste says H4 for TF_s=M15 instruments - conflicts with TF_c=H1 there, caller passes min_tf) whose range overlaps the path price->DOL. P: un-breached Tier A/B pools the trade passes through; Tier C excluded.
§12 targets: TP1 = nearest of entry +- 2.0R [G], 25% quadrant of entry->DOL, first opposing H1+ array; TP2 = 50% quadrant; runner = nearest confluent SD projection beyond TP2 or the DOL, whichever closer (confluent = within 0.20 ATR(H1) of a discrete pool or HTF array); SD method 2: anchor A = leg origin, B = sweep extreme, project at 1.0-3.5 multiples, confluence required [C]. Ladder 50/25/25 with runner (not HRLR, not tier C, tier A or score >= 75), else 50/50; tranches under venue minimum merge into the preceding one (logged). Stops [G]: no move before TP1; TP1 -> breakeven; TP2 -> TP1 level; only toward profit. Pasted build_ladder has `sign = +1 if entry < stop` labelled long - BACKWARDS; code uses entry > stop for long.
§12.6 re-entry: one per instrument per session at 0.5x; DOL unbreached, bias unchanged, dollar agrees, fresh Stage 3-6 sequence after the stop, G10 afresh. §12.7 pyramiding: beyond TP1, fresh same-direction sequence, aggregate risk <= original, own stop, fits notional budget, max two additions, into retracements only; normally inactive at current capital.

---
## Added 2026-11-30 (fifth paste): owner decisions, §11.2 PM silver bullet, §13 correlation cap, M4 requirements
Cost gate: expected behaviour (stop must be >= 10 x spread at spread_gate_pct 0.10; micro-structure setups should reject).
Path obstruction: an opposing H1+ array obstructs when its high-low range overlaps [entry, DOL]; distance is irrelevant (no ATR proximity filter).
§11.2 PM silver bullet: window 13:00-14:00 NY [E] (CONFLICTS with the §7.2 table's 14:00-15:00 [C] and overlaps the 12:00-13:30 lunch block - code keeps 14:00-15:00, owner to resolve). Conditions: price has not reached the DOL; daily loss limit not hit; original AM setup valid (stages 1-6 passed); fresh Stage 3-4 sequence in the window, same bias direction; entry Tier-A/B only (Tier C excluded) [E]; size 0.5x base_risk_pct [E]; no re-entry after a PM SB stop-out; score floors as AM.
§13 correlation cap (G9): for each open position rho = rolling 60-bar H1 correlation; |rho| > rho_portfolio_cap (0.70 [G]) -> reject (config docstring says "halve each position" - owner's latest instruction is reject). Directional check (net long > 2x net short or inverse): [E], warn only.
M4: fills on bid/ask (long entry/partials at ask... exits on bid; short entry at bid, exits on ask); stop long at bid / short at ask; slippage uniform [0, max_slippage]; ladder: TP1 -> stop to entry, TP2 -> stop to TP1, stops never move against the position [G]; 16:55 market close + compliance_flat event; daily/weekly R tracking, circuit_breaker -> HALTED, weekly halt persists until weekly reset (Monday 00:00 NY); trade record fields entry_time, entry_price, stop, tp1, tp2, runner, fill_spread, slippage, realised_r, exit_reason in {tp1, tp2, runner, stop, compliance_flat, circuit_breaker, re_entry_stop, manual}. NOTE the brief calls the daily/weekly limits "G6/G7", which clash with Appendix A gate numbering (G6 displacement, G7 premium/discount).
