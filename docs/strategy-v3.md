# Strategy v3: DRAFT (not signed, not built)

Status: **draft for the owner's review, written 2026-12-24.** v2.0 stays frozen: no v2.0 code, parameter, events file or label is changed by this document. There is no v3 strategy code and no v3 backtest. Nothing here may be run until the owner has answered the questions in §9 and signed §10.

Basis: the owner's instructions of 2026-12-24 and `docs/journal-vs-spec.md` (how the owner trades vs v2.0). Where this draft had to choose something the owner did not state, it says **[draft choice]**. Where an instruction clashes with another rule or breaks part of v2.0, it is listed in §1 and **not** resolved silently.

Instrument: **GBPJPY only** for the first test. Structure on M5, trigger on M1.

---

## 1. Conflicts and breakages to settle before anything changes

Each item needs the owner's answer or sign-off. None has been applied.

1. **Removing premium/discount from D1 and H4 breaks the v2.0 bias score.** v2.0 bias is B1 (D1 dealing range, ±2) + B2 (D1 CISD, ±1) + B3 (Asian-range position, ±1) + B4 (dollar divergence, ±1) + B5 (H4 midpoint, ±1), needing |B| ≥ 3. Without B1 and B5, and with the dollar as log only (B4 goes too), the most left is |B2 + B3| = 2. The threshold of 3 can never be met. v3 needs a new bias rule: **question Q1**.
2. **No leverage caps risk per trade far below 1%.** With notional ≤ equity, the most a GBPJPY trade can lose is (stop distance ÷ price) of equity. In years 1–3 GBPJPY averaged about 175. A 16.6-pip stop (the median proxy stop, §6) risks at most **about 0.10%** of equity, and a 45.8-pip stop (p90) about 0.27%. The 0.5% risk ceiling only binds for stops wider than about 86 pips. The journal's ~1% per trade is not possible without leverage. The rule is kept: no leverage. Results are judged in R, so this changes money risk, not the test. Expect small money results.
3. **A 1.3 minimum R:R before spread can be below 1:1 after spread.** At the 15% cost limit the stop is 5.67 × spread. A 1.3 trade then nets (1.3 × 5.67 − 1) ÷ (5.67 + 1) = **0.96R reward per 1R risked**. At a 10% cost share it nets about 1.07. This is what the owner asked for (gross minimum, net reported), but it means the lowest band of trades needs a win rate above about 51% just to break even.
4. **Adding CPI to the events file would change v2.0.** The v2.0 engine, the labelling gallery and every logged v2.0 count read `data/events/tier1_events.csv`. Adding CPI there would change frozen v2.0 results. So CPI went into a **separate file, `data/events/events_v3.csv`** (v2.0 events + CPI), and `tier1_events.csv` was regenerated and checked byte-identical. Note that US and UK CPI are on the v2.0 spec's own Tier-1 list but were never in its events file. That is a v2.0 coverage gap, left alone because v2.0 is frozen.
5. **Several changes loosen [G] governance bounds.** Under v2.0 these need a signed spec revision. v3 is a new spec, so the owner's signature on §10 covers them:
   - `spread_gate_pct` 0.10 → 0.15 (owner approved 2026-12-24);
   - `min_rr` 2.0 → 1.3, measured before spread (v2.0 range 1.8–3.0, measured net);
   - TP1 at +2R [G] and the TP1/TP2 stop steps are removed (single target, stop never moves);
   - `max_stop_atr_h1` 1.0 → 1.5 proposed (§6), outside the v2.0 range 0.60–1.00.

   Unchanged [G] items: no leverage, 1% absolute ceiling, the 0.5% risk ceiling, body-close rule, 1.5 × s_norm spread check, daily 2R / weekly 5R loss limits, 15:30 no new entries, 16:55 flat, 17:00 assert flat.
6. **Path obstruction is counted twice in v2.0**, and "count it once" needs a choice of which count stays. The same opposing H1+ array adds to K in the environment class (K + P ≥ 3 makes it HRLR, −10) and also triggers the separate −12. **[draft choice]**: keep it inside the environment count and drop the −12. The −12 has no distance filter and fired on 6 of the 7 v2.0 setups that passed the cost gate.
7. **The dollar as log only also removes it from two other places.** It drops out of the environment class ("DXY aligned" for LRLR, "DXY opposes" for HRLR). It also drops the v2.0 condition that the 09:50 and 10:50 macro windows count only when the dollar is "active and directional". **[draft choice]**: both macro windows are open unconditionally, and environment uses only E_d and K + P.
8. **No divergence partner exists for GBPJPY.** Scorecard factor 4 (cross-asset divergence) would score "absent" on every trade. **[draft choice]**: drop it for GBPJPY.
9. **Years 4–5 are not fully unseen for GBPJPY.** Earlier sessions ran GBPJPY diagnostics on 1 May–1 Aug 2026 (v2.0 gate counts) and on the July 2026 journal dates. The owner asked to mark June–August 2026 as seen. **[draft choice]**: mark **May–August 2026** as seen, because May 2026 was also looked at. Earlier v2.0 five-year funnels reported year 4–5 *totals* (counts only, all zero orders). Those were v2.0 counts, not v3 outcomes.

---

## 2. What stays from v2.0

- **Sweep first.** A liquidity pool is swept before any setup (pool tiers per v2.0 §4.3.2; which tiers count is Q3). Excursion is 0.05–0.75 × ATR(14, M5), with a close back inside within 3 M5 bars. Rotational double sweeps (opposite directions within 6 bars) are discarded. A buy-side sweep allows shorts only, and vice versa.
- **Body-close confirmation [G].** Every structure break counts on closes, never wicks, on M5 and on M1.
- **Premium/discount at entry only** (range: Q6). Not on D1 or H4.
- **Session windows (NY):** London 02:00–05:00 (Silver Bullet 03:00–04:00), NY AM 07:00–09:00 (Silver Bullet 08:00–09:00), macros 09:50–10:10 and 10:50–11:10, PM Silver Bullet 14:00–15:00 (only if the morning produced no trade). Blocked: 05:00–07:00, 12:00–13:30, 15:15–15:45. No new entries after 15:30.
- **News blackout and calm test** per v2.0 §7.4, from `data/events/events_v3.csv`. For GBPJPY the blackout applies to GBP and JPY events (v2.0 rule; whether USD events also count is Q8). The file has these events:
  - GBP: BoE and CPI;
  - JPY: BoJ and national CPI;
  - USD: NFP, FOMC and CPI;
  - EUR: ECB.

  Missing: the UK labour-market report and Japan MoF statements (unscheduled). Japan CPI is not on the v2.0 Tier-1 list; it is added on the owner's instruction.
- **No leverage**: notional ≤ equity, checked before every order and after every fill. Risk per trade = min(0.5% of equity, the notional cap); see §1.2.
- **Flat by 16:55 NY**; nothing is held through the 17:00 rollover. The 17:00 hour is costly on GBPJPY: the median spread is 13.6 pips vs 2.9 in the day (§7).
- **Loss limits** 2R daily, 5R weekly.
- **v2.0 re-entry rule** [draft choice]: at most one re-entry per session after a stop-out, needing a fresh sweep → 5m BOS → 1m BOS sequence.

## 3. Setup sequence (v3)

1. **Bias**: set as the owner answers Q1, once per session, before the first window.
2. **Sweep** of a pool against the bias side (buy-side sweep for shorts, sell-side for longs). Timing rule per Q2.
3. **5m structure**: an M5 body close beyond the most recent opposing confirmed M5 swing (k = 2), or the CISD equivalent, within 12 M5 bars of the sweep. Any trade beyond the sweep extreme first kills the setup (v2.0 rule). Whether leg size and a gap are also needed is Q4.
4. **Entry location**: price must be in discount (long) or premium (short) of the range in Q6, and at a 5m array if Q5 says so.
5. **1m trigger**: an M1 body close beyond the most recent opposing confirmed M1 swing (k = 2), in the trade direction, inside an approved window. **Entry at market** at the next M1 open (ask for longs, bid for shorts). This replaces v2.0's resting limit orders.
6. **Gates at the trigger bar**, cheapest first: R:R ≥ 1.3 (§4), stop ≤ cap (§6), cost ≤ 15% of R and spread ≤ 1.5 × s_norm (§5). Any failure means no trade on that trigger. A later 1m BOS in the same setup may be tried until the 5m setup expires or the window closes.
7. **Score** (§8) is recorded as a grade; it does not block in the first test.

## 4. Target and R:R

- **Single target**: the nearest opposing liquidity pool not yet consumed, beyond entry, at the trigger bar ("opposing" = buy-side for longs, sell-side for shorts). Which pools count is Q7, and so is what happens when the nearest one gives R:R under 1.3. Pools within 0.20 × ATR(H1) merge (v2.0 rule); the target is the merged level.
- **Exit**: at the target, at the stop, or at market at 16:55 NY, whichever comes first. No partial exits.
- **R:R on chart prices, before spread**: (|target − entry|) ÷ (|entry − stop|), using mid prices. **Minimum 1.3.**
- **Also reported net of spread**: (|target − entry| − spread) ÷ (|entry − stop| + spread).
- **R:R grade bands** (score, §8): 1.3 up to 1.4 = lower; 1.4 up to 2.0 = normal; 2.0 and above = higher.

## 5. Costs

- **Limit (approved):** cost share c = (spread + commission + conversion) ÷ R ≤ **0.15**, with R from literal bid/ask prices (spread inside R, the v2.0 G10 convention). On OANDA (no commission) this gives **stop ≥ 5.67 × spread**.
- **Spread check kept:** live spread ≤ 1.5 × s_norm.
- **Venue:** normal OANDA retail spreads as quoted in the data. No low-cost broker scenario in the first test.
- Report at 1.0× and 1.5× the quoted spread, and the break-even spread multiple.

## 6. Stop

**Rule:** for a long, the stop goes below whichever is further from entry: the sweep extreme, or the most recent confirmed M5 swing low. It is placed 0.25 × ATR(14, M5) beyond that point. Shorts mirror this. The stop is **never moved after entry**, by hand or by the system: there is no TP1, so v2.0's breakeven steps do not exist.

**Is 1.0 × ATR(14, H1) enough room?** This was measured on GBPJPY years 1–3, with no entries and no outcomes (`scripts/v3_spread_report.py`, output in `docs/v3-spread-report-y13.txt`).

The measure is a **proxy**, because there is no v3 setup detector yet:
- At every M5 close inside an approved window, the stop point is the further of the last confirmed M5 swing and the 12-bar extreme. The 12-bar extreme stands in for the sweep extreme.
- 0.25 × ATR(M5) is added.
- Long and short sides are pooled: 64,928 bars × 2.

| | value |
|---|---|
| ATR(14, H1) in windows | median 29.3 pips (p10 19.7, p90 46.4) |
| ATR(14, M5) in windows | median 9.2 pips (buffer 0.25 × ≈ 2.3 pips) |
| proxy stop | median 16.6 pips, p75 28.7, p90 45.8, p95 60.7 |
| proxy stop ÷ ATR(H1) | p25 0.31, p50 0.56, p75 0.94, p90 1.41, p95 1.79 |
| wider than 1.00 × ATR(H1) | 22.2% |
| wider than 1.25 × | 13.6% |
| wider than 1.50 × | 8.5% |
| wider than 2.00 × | 3.5% |

**Finding:** 1.0 × ATR(H1) would reject about 1 in 5 stops built by the new rule. That is not enough room for a rule designed to be wider.

**Proposal:** **cap 1.5 × ATR(14, H1)**. Rule used, fixed before looking at any outcome: the smallest step of 0.25 at or above the proxy's p90, which is 1.41. The proxy has no setup logic, so this number should be re-checked on the real v3 setups in the counts-only stage (§11, step 1), still without outcomes.

Why widening the cap adds little money risk here: risk is fixed in R and capped by the notional limit (§1.2), so a wider stop means a smaller position, not a larger loss.

## 7. GBPJPY spread report (years 1–3)

Full tables in `docs/v3-spread-report-y13.txt`. M1 spread = ask close − bid close, in pips. The minimum stop for the 15% limit is 5.67 × spread.

| NY hours | median spread | p90 | min stop at median | at p90 |
|---|---|---|---|---|
| 02:00–15:59 (all windows) | 2.8–2.9 | 3.5–3.7 | 15.9–16.4 pips | 19.8–21.0 |
| 16:00 | 3.2 | 4.5 | 18.1 | 25.5 |
| 17:00 (rollover) | 13.6 | 21.0 | 77.1 | 119.0 |
| 18:00 | 3.9 | 5.8 | 22.1 | 32.9 |
| 19:00–01:59 | 3.1–3.3 | 3.9–4.2 | 17.6–18.7 | 22.1–23.8 |

- **By weekday** (02:00–15:30): the median is 2.9 pips every day. The p90 is 3.5 Mon–Wed, 3.6 Thu and 3.7 Fri. Friday 16:00 has a median of 3.7.
- **Net effect:** inside the windows the minimum stop is about **16–17 pips** at a normal spread. About half of the proxy stops in §6 clear it at the bar's own spread (49.8%). The cost limit will still remove many small-structure setups, but far fewer than v2.0's 10% limit, which needed about 26 pips.

## 8. Score (grading only in the first test)

Changes from the v2.0 §11.1 scorecard:

| v2.0 factor | v3 | reason |
|---|---|---|
| 1 swept tier 20/13/7 | keep | grade, not a gate repeat |
| 2 window class 15/12/7 | keep [draft choice] | grades which window; G3 only says "in a window" |
| 3 HTF nesting 15/9/3 | keep | not a gate |
| 4 divergence 12/6/−15 | drop for GBPJPY | no partner pair (§1.8) |
| 5 environment +12 / 0 / −10 | keep, without DXY terms; HRLR −10 kept | owner; §1.7 |
| 6 displacement 10/6 | keep if Q4 = "BOS only"; drop if leg size becomes a gate | it would then repeat the gate |
| 7 target geometry | **re-banded**: R:R ≥ 2.0 → 10, 1.4–2.0 → 6, 1.3–1.4 → 0 [draft points] | R:R kept on owner's instruction |
| 8 bias strength 6/4/2 | drop | repeats the bias gate |
| 9 weekly profile 0 | drop | always 0 |
| 10 cost efficiency 6/3/0 | drop | repeats the cost gate |
| P path obstruction −12 | drop; counted once inside environment | §1.6 |

- **No floor** in the first test; the HRLR floor of 80 is removed, and so is HRLR half size.
- Every trade's score is logged. The backtest reports results by score band (thirds) as **description only**. A score floor may only be introduced by a later, signed version, tested on data not used to choose it.

## 9. Questions for the owner (8, multiple choice)

Pick the option that matches how you trade now. Please don't choose by which would have made money; none of these has been tested. "Other" is always allowed.

**Q1. How do you set bias for the session?**
- a) H4 market structure: the direction of the last H4 body-close break of structure.
- b) H1 market structure, the same way.
- c) H4 sets it and H1 must agree; otherwise no trade that day.
- d) No separate bias: the sweep itself decides (sell-side swept → look for longs, buy-side swept → shorts).

**Q2. When must the sweep happen?**
- a) Inside an approved window (the v2.0 rule).
- b) Any time from 19:00 NY the evening before, as long as the 1m entry is inside a window.
- c) Within the last 2 hours before the entry, window or not.

**Q3. Which levels count as liquidity for the sweep?**
- a) Only major levels: previous day/week high and low, Asian and London high and low.
- b) Those plus equal highs/lows (two or more swings at about the same price).
- c) Those plus any clear M15/H1 swing high or low.

**Q4. What must the 5m break show?**
- a) Just an M5 body close through the last opposing swing.
- b) That, plus a fair value gap left in the move.
- c) That, plus a strong move (≥ 1.5 × ATR(M5)) and a gap (the v2.0 rule).

**Q5. Where must price be when the 1m BOS fires?**
- a) Inside a 5m FVG or order block left by the move.
- b) Anywhere, as long as it is in discount (long) / premium (short).
- c) At the 0.5 of the range you would draw (your Gann-box midpoint) or better.

**Q6. Premium/discount at entry is measured on which range?**
- a) Sweep extreme to the end of the 5m move (v2.0 G7).
- b) Sweep extreme to the target (the opposing liquidity).
- c) The most recent H1 swing high to swing low.

**Q7. Which liquidity is the single target?**
- a) The nearest opposing pool of any tier; if it gives R:R under 1.3, no trade.
- b) The nearest opposing pool; if under 1.3, the next one further out.
- c) The nearest major level (previous day/week, Asian, London high or low) only.

**Q8. For GBPJPY, which news blocks trading?**
- a) GBP and JPY events only (v2.0 rule).
- b) GBP and JPY events, plus US CPI, NFP and FOMC.

## 10. Owner sign-off

Signing this section approves §1–§8 as answered in §9, including the [G] changes in §1.5, and freezes the rules before any run. After signing, every parameter value is fixed. Any later change is a new version, logged with its date and reason, and makes every period seen so far "used".

Signed: ________________ Date: __________

## 11. Test plan (fixed before any run)

Periods (GBPJPY data runs 2021-11-01 to 2026-10-30):
- **Years 1–3**: sessions before 2024-12-15 (the split used for v2.0).
- **Years 4–5**: 2024-12-15 to 2026-10-30. **May–August 2026 is marked already seen** (§1.9).

Steps, in order. Each step starts only if the one before passes.

0. **Build and check, no market results.** Write the v3 code to this document. Add unit tests on hand-built bars, plus a no-look-ahead test, a determinism test (two runs, identical output) and the v2.0 cost-model test (no fills at mid). The owner hand-checks 10 v3 setups drawn at random (fixed seed) from years 1–3 against these rules, using the same blind method as the v2.0 labelling.
1. **Counts only, years 1–3.** Count sweeps, 5m breaks, 1m triggers, each gate's rejections, and trades taken, per year. Re-run the stop-room check of §6 on the real setups. No exits, no R, no P&L.
   - **Minimum trade count: 100 trades in years 1–3** (about 32 a year). Fewer means stop here, with the verdict "insufficient trades". Rules may not be loosened to reach it.
   - Why 100: below that, a +0.15R edge cannot be told apart from zero. With R:R around 1.5, one trade's result has a spread of about 1.2R, so the standard error of the average is about 1.2 ÷ √100 = 0.12R.
2. **One backtest, years 1–3.** Bid/ask fills, OANDA quoted spreads, the rules exactly as signed. It is run **once**. A fix is allowed only where the code did not match the written rule. Each fix is logged; the run is then repeated and both results are kept. A rule change means a new version, and years 1–3 count as used.
   - **Pass (all must hold):**
     - ≥ 100 trades;
     - expectancy > +0.15R net of costs;
     - profit factor > 1.25;
     - maximum drawdown < 12R;
     - expectancy > 0 at 1.5 × spread;
     - beats the random-entry comparison below.
   - **Also reported, never used to pass:** results by score third, by window, by R:R band, net and gross R:R, and the break-even spread multiple.
3. **Final test, years 4–5, once.** Same code and parameters, untouched.
   - **Pass:**
     - ≥ 50 trades (same yearly rate as step 1, × about 1.9 years, rounded down), counted **excluding May–August 2026**;
     - the same five limits as step 2;
     - all of it must also hold **with May–August 2026 excluded**.
   - The result stands whichever way it falls. There is no second final test.

**Random-entry comparison** (steps 2 and 3, seed fixed at signing):
- For each real trade, draw 100 random entries:
  - same session day, at a random minute inside an approved window;
  - same direction;
  - same stop distance in ATR(M5) units, and the same R:R to a target at that distance;
  - same cost model and the same 16:55 exit.
- Build 1,000 random sets the same size as the real set.
- **Pass:** the real expectancy is above the 95th percentile of the random sets' expectancies.
- A second comparison with random direction is reported for information only.

**Reporting:** trade counts by year first, then everything else. Any R or P&L figure is labelled with its period. Year 4–5 figures are never shown before step 3.
