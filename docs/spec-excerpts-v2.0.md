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
