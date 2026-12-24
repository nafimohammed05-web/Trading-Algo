# Owner's trading style vs the written rules (v2.0)

Written 2026-12-23. Source: the owner's trading journal (16 trades, GBPJPY wherever the instrument is stated, journal entries from August to December 2026). I used only the trade details and the owner's own chart labels. The grades and comments in the journal were written by an AI, so I ignored them. The journal PDF is not in the repo.

**Limits.** All of these trades fall in years 4–5, the held-out period, so they are not evidence for or against the spec:
- No engine run.
- No tuning.
- No use of outcomes or win rate.

This note only describes differences. It recommends no rule changes, and the labelled setups are untouched.

**Clock.** For the 11 GBPJPY backtests, I checked journal times against the raw OANDA M1 bars. The chart clock fits UTC+1 throughout June–August, even where the chart label reads "UTC" (#008 onwards):
- At UTC+1, every price falls inside its bar's range at the logged minute: 20 of 20 events, with #007's times only approximate.
- At UTC, 2 of 20 fit (#013 entry, #016 exit).

New York times below use that fit (journal time minus 5 hours). The offset is a measurement and is not hardcoded anywhere.

| Topic | Owner's journal practice | Written rule (spec v2.0) |
|---|---|---|
| Bias | Chart label ("BS bias" / "SS bias"). It is set from intraday structure, sometimes "1 Hr" or "4hr". | B1–B5 composite: B1 is the D1 dealing range, B5 is the H4 midpoint. It is frozen at 02:00 NY, needs \|B\| ≥ 3 and a dollar bias that does not contradict (GBPJPY uses the GBPUSD/USDJPY legs). |
| Sessions | Entries in NY time: #004 08:51, #005 13:35, #006 08:08, #008 09:56, #009 09:48, #010 06:29, #011 08:05, #013 06:58, #014 14:52, #016 10:57 (#007 unresolved). Exits as late as 17:10 NY (#005). Some trades close at a 17:00 line drawn on the chart. | Allowed windows: London 02:00–05:00, NY AM 07:00–09:00, macros 09:50–10:10 and 10:50–11:10 (only when DXY is active), PM Silver Bullet 14:00–15:00 (conditional). Blocked: 05:00–07:00 and 12:00–13:30. No new entries after 15:30; flat by 16:55. By clock alone, 6 of the 10 entries fall in a window, 2 in a blocked period (#010, #013) and 2 between windows (#005, #009). |
| Sweep | Labelled "LQ sweep", "Liq sweep", "4hr SSL sweep", "Fakeout LQ Sweep" and "Partial Liq swept". Some are labelled hours before entry, and some trades have no sweep label. | Tier A/B/C pool. The excursion must be 0.05–0.75 × ATR(14, M5), with a close back within 3 bars, inside an approved window. Displacement must follow within 12 M5 bars, or the setup expires. A buy-side sweep allows shorts only, and vice versa. |
| Confirmation | A 5m "BOS to BS/SS", then a 1-minute BOS as the trigger. Once (#014): "consecutive bearish candles". | Displacement on M5 only. It needs a body-close BOS or CISD, a leg of at least 1.5 × ATR(M5) and at least one inefficiency of at least 0.15 ATR. There is no 1-minute trigger; M1 is used only for spreads and fills. |
| Entry | Market order on the 1m BOS (one limit order, #014). Entry is at an FVG, an order block, or the 0.5 of a Gann box drawn by hand over a chosen swing. | Resting limit only, at the array's price: FVG midpoint (consequent encroachment), order-block midpoint, inverted FVG, or breaker. Premium/discount (G7) is measured on the displacement range, from the sweep extreme to the end of the leg. The order expires after 20 bars. |
| Stop | Beyond a swing high/low or a pool, 16–68 pips. Moved by hand before any target in #008, #010 and #016, and closed by hand early in #004, #005 and #007. | Far edge of the array + 0.10 × ATR, or beyond the sweep extreme if that is further from entry (corrected 2026-12-24; this line previously said "nearer"). Rejected if wider than 1.0 × ATR(14, H1) (not computed here). The stop is not moved before TP1; then breakeven, then the TP1 level, only toward profit. |
| Cost | OANDA spread at the entry minute was 2.5–3.7 pips, about 5–18% of the planned stop. 4 of 10 trades were under 10% (approximate; the Traders Casa feed may differ). | G10: all-in cost ≤ 10% of R, and spread ≤ 1.5 × s_norm. |
| Target | One target: the nearest opposing pool, a line drawn on the chart, or the end of the Gann box. | Ladder: TP1 (the nearest of +2R, the 25% quadrant, or the first opposing H1+ array), TP2 (the 50% quadrant), then a runner to the draw on liquidity (DOL) or a confluent projection. Sizes 50/25/25 or 50/50. |
| Minimum R:R | Planned R:R from 1.2 to 3.32, typically about 1.4. 2.0 or more in 4 of 16 trades (#001, #002, #007, #011). | G8: at least 2.0R to the first target, net of spread. |
| Size | About $10 risk on about $1,000, so about 1% per trade. | base_risk_pct 0.5% ceiling ([G] range 0.25–0.75%); 1% absolute maximum. Halved for HRLR, Tier C, PM Silver Bullet and re-entry. |
| Score | No score. | 10-factor scorecard, floor 60 (80 in HRLR); −12 when the path to target is obstructed. |

**Not compared:**
- Event blackouts (G4) and calm tests: the journal says nothing about news.
- Portfolio caps: there is one instrument and one trade at a time.
- The two Trading 212 demo trades (#012, #015): a different feed, not in the clock check.
