# Strategy v3: DRAFT (not signed, not built)

Status: **draft for the owner's review. Revision 4, 2026-12-26.** It includes the owner's answers to Q1–Q8 (2026-12-24), R1–R16 and R17–R22 (2026-12-26). These answers replace any earlier v3 choices.

v2.0 stays frozen: this document changes no v2.0 code, parameter, events file or label. There is no v3 strategy code, no v3 trade count and no v3 backtest.

Nothing may be built or run until the owner has:
- answered the two questions left in §10.3 (R23, R24);
- seen the readings applied in §10.4;
- signed §11.

## Summary of the rules (plain English)

GBPJPY only. All times are New York. A trading day runs 17:00 to 17:00.

- **Bias.** At 02:00, look at the last candle-close break of structure on the 4-hour, 1-hour and daily charts. A break up scores + and a break down scores −. The 4-hour and 1-hour each count 2 points and the daily counts 1. The sign of the total is the day's direction. It is never flat, and it does not change until the next day. The dollar is only recorded.
- **Sweep.** Price must run through one of these levels and come back:
  - the previous day's high or low;
  - the previous week's high or low;
  - the Asian high or low (19:00–02:00);
  - the London high or low (02:00–05:00).

  It must be the level against the day's direction: a low on a long day, a high on a short day. The level must still be untouched.

  The run past the level must be at least the spread and at most 1.2 × the 5-minute ATR. A 5-minute candle must then close back inside within 3 candles. The sweep can happen any time from 19:00 the evening before.
- **5m break.** After the sweep, a 5-minute candle closes beyond the last opposite 5-minute swing, in the day's direction. The move must leave a fair value gap of at least 0.15 × the 5-minute ATR. The break must close at or after 02:00 and before 15:30. A change in the state of delivery (CISD) does not count; it is only recorded.
- **Pullback.** At the break, take the 1-hour swing range. Price must then trade back into its lower half on a long, or its upper half on a short. A wick touching the midpoint is enough.
- **1m entry.** After the pullback, wait for the first of:
  - a 1-minute candle closing beyond the last 1-minute swing;
  - three 1-minute candles in a row closing in the trade direction.

  Buy or sell at the open of the next 1-minute candle. That must be inside an entry window:
  - 02:00–05:00;
  - 07:00–12:00;
  - 14:00–15:00, at half size, and only if no trade was taken earlier that day.

  The entry may be at most 0.25 × the 5-minute ATR past the midpoint.
- **Stop.** Set it beyond whichever is further from entry, the sweep extreme or the last 5-minute swing, plus 0.25 × the 5-minute ATR. It is never moved. There is no trade if:
  - the stop is wider than 1.5 × the 1-hour ATR (proposed);
  - an untouched key level sits between entry and stop, or just beyond the stop;
  - the spread is more than 15% of the risk, or more than 1.5 × its normal level.
- **Target.** Use the nearest opposite pool of liquidity of any kind, if it gives at least 1.3 : 1 before spread. Otherwise use the next pool out. If that is also too close, there is no trade. The trade exits at:
  - the target;
  - the stop;
  - 60 minutes before a blocking news event;
  - 16:55.
- **When a setup dies.** Before entry, a setup dies if any of these happens:
  - price trades beyond the sweep extreme;
  - price touches the nearest untouched opposite key level, fixed at the break;
  - it reaches 15:30.

  A newer 5m break replaces an older one. If a gate rejects an entry, the setup stays alive, but it needs a new touch of the midpoint and a new confirmation.
- **Re-entry.** One re-entry per day is allowed, only after a stop-out, at half size. It needs a new sweep and a new 5m break after the stop. The stopped trade's target must not have been reached since. There is no re-entry in the 14:00–15:00 window. After a trade that hits its target, closes for news or closes at 16:55, there are no more trades that day.
- **News.** These events block GBPJPY:
  - UK: Bank of England, CPI, labour market;
  - Japan: Bank of Japan, CPI;
  - US: CPI, payrolls, FOMC, ISM Manufacturing, advance GDP.

  The v2.0 blackout, calm test and 90-minute double-event rule are kept. Yen intervention days are only recorded.
- **Sizing and results.** No leverage. Results are in R. Half-size trades count as 0.5R (§12).

Basis: the owner's instructions and answers of 2026-12-24, and `docs/journal-vs-spec.md`. Points the owner did not settle are **not** decided here. They are asked in §10. Items marked **[from v2.0]** carry over unchanged from v2.0 unless the owner says otherwise.

Instrument: **GBPJPY only** for the first test. Structure on M5, confirmation on M1, bias from D1/H4/H1.

---

## 1. Conflicts and consequences (none resolved silently)

1. **No leverage caps risk per trade far below 1%.** With notional ≤ equity, the most a GBPJPY trade can lose is (stop distance ÷ price) of equity. At about 175 on GBPJPY, a 17-pip stop risks at most **about 0.10%**, and a 46-pip stop about 0.27%. The 0.5% ceiling only binds above about 86 pips. The ~1% risk per trade in the journal needs leverage. No leverage is kept. Results are judged in R.
2. **A 1.3 R:R before spread can be below 1:1 after spread.** At the 15% cost limit the stop is 5.67 × spread, and a 1.3 trade nets 0.96. At a 10% cost share it nets about 1.07.
3. **The new events are only in a v3 file.** Adding them to `data/events/tier1_events.csv` would change frozen v2.0 results, so `data/events/events_v3.csv` holds them. `tier1_events.csv` was regenerated and checked byte-identical.
4. **[G] governance bounds that v3 loosens** (complete list after the R1–R16 answers). All of these need the owner's signature on §11:
   1. `spread_gate_pct` 0.10 → 0.15 of R (approved earlier).
   2. `min_rr` 2.0 net of spread → 1.3 before spread (Q7).
   3. Stop management: TP1 at +2R and the TP1 → breakeven and TP2 → TP1 stop steps are removed. The stop is never moved (owner rule).
   4. `max_stop_atr_h1` 1.0 → 1.5 × ATR(14, H1), proposed (§7).
   5. **S6, "sweep inside an approved window"**: the sweep may be at any time from 19:00 the evening before (Q2).
   6. **G7 "absolute"**: the entry may sit up to 0.25 × ATR(M5) on the wrong side of the midpoint (owner rule, R8 a). The range is also the H1 swing range, not the displacement range (Q6).
   7. **SWEPT expiry "displacement within 12 bars, no extension"**: the 5m break may come any time before 15:30, as long as price has not traded beyond the sweep extreme (R3 b).

   Other answers checked against the [G] list and **not** loosening it:
   - R7 a (a wick reaching the midpoint) and R20 (i) a (a wick reaching the death level) are location tests. The owner reads the [G] body-close rule as covering structure breaks only (2026-12-26). Bias breaks, the 5m break and the 1m break all use closes, so the rule holds.
   - R10 a (the setup stays live after a rejected confirmation) and R11 c (the v2.0 re-entry limit) do not touch a [G] item.
   - R17–R22 loosen no [G] item. R19 b drops the v2.0 §11.2 PM conditions (a fresh sequence inside the window, a valid AM setup, Tier A/B only). Those are [E] items, not [G]. R18 and R19 keep the v2.0 half size.
   - R16 S-c: 1.20 × ATR(M5) is the top of the [E] range of `delta_max` (0.50–1.20). It is not a [G] item.
   - **Not [G]-tagged, but a v2.0 hard gate (G3):** v2.0 evaluated the cascade only inside windows. In v3 the 5m break and the pullback may happen outside an entry window, for example in 05:00–07:00. Only the 1m confirmation and the entry must be inside one (§2.5).

   [G] items kept unchanged:
   - no leverage;
   - 1% absolute ceiling and 0.5% risk ceiling;
   - body-close rule;
   - bias computed once at 02:00 and frozen;
   - 1.5 × s_norm spread check;
   - fills on bid/ask, never mid; the slippage fault rule (0.15 × ATR);
   - 2R daily and 5R weekly loss limits;
   - 15:30 no new entries; 16:55 flat; 17:00 assert flat.
5. **The bias is never flat.** The H4 (±2), H1 (±2) and D1 (±1) points always sum to an odd number, so every session gets a direction. v2.0 stood down on about 75% of sessions for lack of bias. v3 has no stand-down days from bias.
6. **Pools exist only after they form.** The Asian high/low is known at 02:00 and the London high/low at 05:00. A sweep between 19:00 and 02:00 can therefore only be of the previous day's or previous week's high/low. The Asian and London levels can only be swept after they form. This follows from Q2 + Q3; there is nothing to choose.
7. **Open trades close before events.** The v2.0 pre-event phase (T−60 → T) closes open positions by default [from v2.0]. Because the setup lives until 15:30, more trades will be open into the 08:30, 10:00 and 14:00 NY US releases. Those trades exit at T−60 with exit reason "event". This is how v2.0 behaves; it is noted because it will be more frequent in v3.
8. **Re-entries can only happen before 12:00.** The PM Silver Bullet is closed after any earlier trade (R19 b) and never takes a re-entry (R18 iii a). There is no window between 12:00 and 14:00, nor after 15:00. So a stop-out after 12:00 always ends the session. This follows from the answers; there is nothing to choose.
9. **May–August 2026 is marked already seen** (earlier GBPJPY diagnostics touched May 2026 as well as June–August). Yen intervention days are logged in `data/events/jpy_intervention_info.csv` (§3), for information only.

---

## 2. Rules (owner's answers built in)

### 2.1 Bias (Q1)
- On each of **H4, H1 and D1**, find the **last body-close break of structure**. That is the most recent bar that closed beyond the most recent confirmed opposite swing. Swings are confirmed with 2 bars each side (the v2.0 rule), on closed bars only, searched back without limit (R1 a). A bullish break scores + and a bearish break scores −.
- The last break always counts, however old (R2 a). The bias is therefore never flat (§1.5).
- **Warm-up (R22.1):** sessions are skipped until each of D1, H4 and H1 has at least one break in the loaded history (data from 2021-11-01).
- Points: **H4 ±2, H1 ±2, D1 ±1.** The bias is the sign of the total, so D1 decides only when H4 and H1 disagree.
- Computed **once at 02:00 NY** from closed bars only. It never flips that session.
- The dollar is **log only**: v2.0 dollar bias and DXY correlation numbers are recorded for each session but never block.

### 2.2 Sweep (Q2, Q3)
- **Levels (Q3): Tier A only:** previous day high/low, previous week high/low, Asian high/low (19:00–02:00) and London high/low (02:00–05:00) [from v2.0 §4.3.2]. A level must be unswept (not consumed) since it formed.
- **Timing (Q2):** any time from **19:00 NY the evening before** (the same 17:00–17:00 session), checked against the 02:00 bias. For a long bias the sweep is of a low (sell-side); for a short bias, of a high.
- **Qualification (R16):** the excursion beyond the level (on mid) must be:
  - **at least the spread**: the stored spread (ask − bid at close) of the M5 bar that made the sweep extreme (S-f, R21 a). This replaces the v2.0 0.05 × ATR lower limit;
  - **at most 1.20 × ATR(14, M5)** (S-c), using ATR at the last closed M5 bar at the sweep (R22.6).

  Then an M5 close back inside within 3 bars [from v2.0]. Rotational rule [from v2.0]: opposite-direction sweeps within 6 bars are both discarded. Of two same-direction sweeps, the later one replaces the earlier (but see question R24 for a new sweep while a setup is live).
- A sweep or 5m break during an open trade is ignored (R22.8).

### 2.3 5m break (Q4)
- An **M5 body close beyond the most recent opposing confirmed M5 swing** (k = 2), in the bias direction. That is the most recent such swing confirmed by the break bar, wherever it formed (R22.2). **BOS only** (R5 a). A CISD is logged when it happens but never counts as the break.
- **At least one fair value gap of at least 0.15 × ATR(14, M5)** must lie between the sweep-extreme bar and the break bar [from v2.0 D3; R22.2]. There is **no minimum leg size** (v2.0 D2 dropped).
- **Order block:** logged (present or not, with its price range). It is not required and earns no points.
- **Timing:**
  - the break bar must close **at or after 02:00** (R4 b). A break that closes before 02:00 is ignored. A later break must close beyond the most recent opposing M5 swing confirmed at that later bar (R22.3);
  - it may come **any time before 15:30**, as long as price has not traded beyond the sweep extreme since the sweep (R3 b). This replaces the v2.0 12-bar expiry (§1.4).

### 2.4 Range and pullback (Q5, Q6, owner rule)
- **Range (Q6c), longs:** from the latest confirmed H1 swing high to the last confirmed H1 swing low before it. Shorts mirror this.
  - It is **fixed at the 5m break**, using the H1 swings confirmed then (R6 a).
  - After that only the ends move: when price goes beyond an end, that end moves to the new extreme. A newly confirmed H1 swing does not replace the range.
- **Pullback:** after the 5m break, price must **reach the discount half (long) or premium half (short)** of that range before the 1m confirmation. "Reach" means any M1 price (wick) at or beyond the midpoint (R7 a).
- **Entry tolerance (R8 a):** the entry price (the next 1m open) may be on the wrong side of the midpoint by **at most 0.25 × ATR(14, M5)**. For a long that means entry ≤ midpoint + 0.25 × ATR(M5); for a short, entry ≥ midpoint − 0.25 × ATR(M5). ATR(M5) is taken at the last closed M5 bar at the confirmation bar (R22.6).
- **No array required (Q5):** price does not have to be inside an FVG or order block.

### 2.5 1m confirmation (owner rule)
- **Always required, after the pullback.** Whichever comes first is accepted:
  - (i) a **1m body-close BOS**: an M1 close beyond the most recent confirmed opposing M1 swing, with swings confirmed 2 bars each side (R9 i a);
  - (ii) **three consecutive 1m candles with close > open** for a long, or close < open for a short (R9 ii a).
- **Both kinds come after the bar that reached the correct half** (R9 iii a; R22.4 for the BOS). A doji or an opposite candle restarts the three-candle count (R22.5).
- **Entry at the next 1m open:** at the ask for longs, at the bid for shorts. The log records which confirmation fired.
- The confirmation bar and the entry bar must be inside an entry window (§2.7). If the entry bar falls outside one, the window gate rejects the confirmation and R10 applies (reading §10.4 C4).
- **Size:** full size (1R), except for a re-entry (§2.6) or an entry in the PM Silver Bullet (§2.7), which are 0.5× (0.5R).

### 2.6 Setup life and choice (owner rule)
- After the 5m break, a setup **lasts until 15:30 NY** that session.
- **Before entry it dies early** if either of these happens:
  - price **trades beyond the sweep extreme**;
  - price **reaches the nearest opposing Tier A level**, fixed at the 5m break (R12). Tier B and C pools do not kill it. The trade's own target is chosen separately, at entry, by §2.9.
    - "Reaches" = any M1 wick at or beyond the level (R20 i a).
    - Only unswept (unconsumed) Tier A levels on the opposing side at the 5m break count (R20 ii a).
    - If there is none, there is no death by level; only the sweep-extreme rule and 15:30 apply (R20 iii a).
- **Latest 5m break wins (R13 a):** any new 5m break after a live sweep, including one on the same sweep, replaces the older one. The H1 range (§2.4) and the death level are then fixed again at the new break.
- **After a gate rejects a confirmation** (window, tolerance, R:R, stop cap, stop near liquidity, cost, news), the setup stays live (R10 a). A later entry needs a **fresh** pullback and confirmation, never the rejected one (R17):
  - price must reach the correct half again: a new M1 wick at or beyond the midpoint, after the rejected bar. The three-candle count restarts after that new reach bar (R17 i a);
  - a fresh 1m BOS must break an M1 swing confirmed after the rejected bar (R17 ii a).
- **After a trade closes (R11 c):** a new trade needs a new sweep and a new 5m break, both after the exit. The v2.0 limit is kept: **at most one re-entry per session, and only after a stop-out**. So there are at most two trades per session, and none after a trade that exits at its target, at an event or at 16:55.
  - **Re-entry size: 0.5×**, counted as 0.5R (R18 i a).
  - **Condition:** the stopped trade's target has not been reached since the stop-out (R18 ii a). This replaces v2.0 "DOL unbreached". The bias is frozen, so "bias unchanged" always holds. All gates apply afresh.
  - **No re-entry in the PM Silver Bullet** (R18 iii a). With 15:00–15:30 outside every window, a trade stopped out in the PM Silver Bullet therefore has no re-entry.

### 2.7 Windows (owner rule)
- **Entry windows (NY):**
  - London 02:00–05:00 (Silver Bullet 03:00–04:00);
  - NY AM 07:00–09:00 (Silver Bullet 08:00–09:00);
  - **09:00–12:00** (replaces the two macro windows as entry limits);
  - **PM Silver Bullet 14:00–15:00 (R19 b):** an entry window, open only if no trade was taken earlier that session. Any live setup may confirm there. Size 0.5×, counted as 0.5R. The other v2.0 §11.2 conditions are dropped (§1.4). Revision 2 misquoted v2.0 here; that is now corrected.
- **Blocked** [from v2.0]: 05:00–07:00, 12:00–13:30, 15:15–15:45. No new entries after 15:30.
- A bar is "in" a window if its last minute is in it [from v2.0].

### 2.8 Stop (earlier instruction + owner rule)
- **Placement, long:** below whichever is further from entry, the sweep extreme or the most recent confirmed M5 swing low, by **0.25 × ATR(14, M5)**. Shorts mirror this. The swing is the one confirmed by the last closed M5 bar at the confirmation bar, and ATR(M5) is taken at that bar (R22.6; §10.4 C3).
- **Never moved** after entry.
- **Cap:** stop ≤ 1.5 × ATR(14, H1), proposed (§7). A wider stop means no trade; it is never tightened to fit [from v2.0 §10.2].
- **Stop near liquidity: skip the trade** if an unswept Q3 level on the stop side lies between entry and stop, or within 0.20 × ATR(14, H1) beyond the stop. "Unswept" = not consumed, using the v2.0 consumption rule: traded beyond by more than 0.05 × ATR(M15) (question R23).

### 2.9 Target and R:R (Q7)
- **Pool choice:** the **nearest opposing pool of any tier** beyond entry. If it gives R:R under 1.3, the **next one out** is used. If that is also under 1.3, there is **no trade**.
  - Tiers B and C follow the v2.0 definitions [from v2.0]: Tier B = equal highs/lows on M15, Tier C = confirmed M15 swings.
  - Pools within 0.20 × ATR(H1) merge [from v2.0].
- **R:R** is measured on chart (mid) prices before spread and must be ≥ 1.3. It is also reported net of spread.
- **Exit:** at the target, at the stop, at the pre-event close (§1.7), or at market at 16:55 NY. No partial exits.

### 2.10 Costs [earlier, approved]
- Cost share ≤ **0.15** of R, with R measured from literal bid/ask prices.
- Live spread ≤ 1.5 × s_norm.
- Spreads: OANDA quoted spreads, no commission.

### 2.11 News (owner list, v3 only)
- **Blocks GBPJPY:**
  - **UK**: BoE decision, CPI, labour-market report;
  - **Japan**: BoJ decision, national CPI;
  - **US**: CPI, NFP, FOMC decision, ISM Manufacturing, advance GDP.
- **Kept from v2.0:** the blackout phases, the calm test and the 90-minute double-event rule. The 90-minute boundary is **inclusive**, ≤ 90 minutes (R15 a). With this list it blocks 3 sessions in years 1–3 (§3).
- **Yen intervention:** not filtered (unscheduled); known days are logged only.

## 3. Events file (v3)

`data/events/events_v3.csv` = the v2.0 rows + the rows below. It is built by `python scripts/build_events.py --v3 --write`; sources are in `data/events/SOURCES.md`.

| Event | Rows | Release time used | Time verified on |
|---|---|---|---|
| US CPI | 71 (2021–2026) | 08:30 New York | BLS 2025/2026 schedule pages |
| UK CPI | 72 | 07:00 London | ONS release page |
| Japan national CPI | 62 (from Nov 2021) | 08:30 Tokyo | e-Stat calendar (2026 only) |
| **UK labour market** (new) | 62 (Nov 2021 – Dec 2026) | 07:00 London | ONS release page, Dec 2026 ("Released: 15 December 2026 7:00am") and Jan 2027 calendar entry; earlier releases not individually checked |
| **ISM Manufacturing** (new) | 62 (Nov 2021 – Dec 2026; 2021-11-01 added 2026-12-26, confirmed on its release page) | 10:00 New York | Each date checked on its own PR Newswire release page (ISM's releases; ismworld.org is behind a login). Per-release record with URLs: `data/events/dates/ism_mfg_check.csv`. 61 of 62 confirmed, all at "10:00 ET", no mismatches. For 8 of them (2026-05-01 to 2026-12-01) the date came from the fetch tool's summary of the page, because the verbatim page text was cut off before the dateline. **Not confirmed on a release page: 2025-09-02** (August 2025 report): its page returns HTTP 404. The PR Newswire listing showed "Sep 02, 2025, 10:00 ET". Secondary reports dated 2 Sep 2025 (Bloomberg, PNC, Calculated Risk) agree. The row is kept |
| **US advance GDP** (new) | 20 (2021 Q4 – 2026 Q3) | 08:30 New York | BEA release pages ("EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST/EDT") for 2021 Q4 – 2024 Q4; BEA schedule pages for 2025–2026. 2025 Q3: the advance estimate was cancelled by the shutdown and replaced by the "initial estimate" on 2025-12-23, which is used instead. 2021 Q3 (28 Oct 2021) is before the data starts |
| v2.0 rows unchanged | NFP, FOMC, BoE, BoJ, ECB | as v2.0 | BoJ 03:00 UTC is still an approximation |

**Yen intervention, information only** (`data/events/jpy_intervention_info.csv`, from the MoF intervention CSV and monthly pages; published data runs to 2026-11-26). All operations bought yen and sold USD:
- 2022: 09-22, 10-21, 10-24;
- 2024: 04-29, 05-01, 07-11, 07-12;
- 2026: 04-30, 05-04, 05-06, 07-30, 07-31, 08-03.

There are none in 2021, 2023 or 2025. Trades on these days will be listed separately in reports, as description only.

**Double-event rule, years 1–3** (`scripts/v3_double_events.py`, calendar only, output in `docs/v3-double-events-y13.txt`). With this list, years 1–3 hold 311 GBPJPY events on 275 sessions (310 on 274 before the 2021-11-01 ISM row was added; the blocked count is unchanged). The 90-minute rule blocks **3 whole sessions**: 2022-04-01, 2023-09-01 and 2024-11-01. Each is NFP (08:30) + ISM Manufacturing (10:00) on the same Friday, **exactly 90 minutes apart**. They are blocked only because the v2.0 code counts a gap of ≤ 90 minutes, so the boundary is inclusive. The owner kept it inclusive (R15 a). With the v2.0 file and v2.0 GBPJPY list the count is 0.

## 4. Setup sequence (summary)

1. **02:00:** bias from H4/H1/D1 (§2.1). All v2.0 pools mapped.
2. **Sweep** of a Tier-A level against the bias side, any time from 19:00 (§2.2).
3. **5m break** with a fair value gap (§2.3).
4. **Pullback** into the right half of the H1 range (§2.4).
5. **1m confirmation** (BOS or three candles), inside an entry window (§2.5, §2.7).
6. **Gates at the confirmation bar:**
   - event blackout and calm (§2.11);
   - entry tolerance (§2.4);
   - target and R:R ≥ 1.3 (§2.9);
   - stop cap and stop-near-liquidity (§2.8);
   - cost ≤ 15% and spread ≤ 1.5 × s_norm (§2.10).
7. **Enter at the next 1m open.** The score is logged as a grade (§8).

## 5. What this changes from v2.0 (short list)

- **Bias:** B1–B5 composite → H4/H1/D1 break of structure.
- **Sweep:** Tier A/B/C pools inside windows → Tier A only, from 19:00; limits = spread to 1.20 × ATR(M5).
- **Sweep to 5m break:** 12-bar expiry → until 15:30 while the sweep extreme holds; BOS only.
- **5m break:** D2 leg size dropped.
- **Entry:** v2.0 used resting limit orders at array prices with G7 on the displacement range. v3 uses a market entry after a 1m confirmation, with premium/discount on the H1 range plus a tolerance.
- **Targets:** the ladder and DOL → a single nearest target.
- **Stop:** wider, never moved, and skipped when liquidity sits near it.
- **Windows:** 09:00–12:00 now opens entries. The PM Silver Bullet is a plain entry window at 0.5×, open only if there was no earlier trade.
- **Re-entry:** as v2.0 (one, after a stop-out, 0.5×), with a new sweep and break; never in the PM Silver Bullet.
- **Score:** grades only, with no floor.
- **News list:** wider for GBPJPY (USD events added).

## 6. Sweep limits

**Decision (owner, R16, 2026-12-26):**
- **upper limit S-c:** 1.20 × ATR(14, M5), about 6–14 pips by hour (median ATR(M5) × 1.20, from the table below);
- **lower limit S-f:** the excursion must be at least the stored spread of the M5 bar that made the sweep extreme (R21 a). **S-f replaces** the 0.05 × ATR lower limit (S-e), as the owner confirmed. At about 0.3–0.6 pips, the 0.05 × ATR limit sits below the ~2.9-pip median spread, so it would almost never be the one that binds.
- **Open point:** a level touched by less than the spread may still count as consumed under the v2.0 consumption rule. That is question R23.

The analysis below is kept as the record behind the choice. It was written for the old 0.75 limit.

### 6.1 The old limit of 0.75 × ATR(14, M5): what it excluded

ATR(14, M5) on GBPJPY moves through the day (years 1–3 medians, pips, by NY hour). The table shows ATR and the 0.75 × limit:

| NY hour | 19–01 | 02 | 03–05 | 06–08 | 09–11 | 12 | 13–15 | 16 |
|---|---|---|---|---|---|---|---|---|
| median ATR(M5) | 5.9–8.0 | 7.8 | 9.8–10.6 | 9.0–9.7 | 10.8–12.0 | 9.3 | 6.0–7.8 | 5.2 |
| 0.75 × ATR(M5) | 4.4–6.0 | 5.8 | 7.4–7.9 | 6.7–7.3 | 8.1–9.0 | 7.0 | 4.5–5.8 | 3.9 |
| **1.20 × ATR(M5) (chosen, S-c)** | 7.1–9.6 | 9.4 | 11.8–12.7 | 10.8–11.6 | 13.0–14.4 | 11.2 | 7.2–9.4 | 6.2 |

**What it excludes:**
- Any run beyond the level of more than about **4–9 pips** (depending on the hour) before price closes back. Examples: a London-open run of 15 pips through the Asian low that then reverses, or a stop run through the previous day's high on a fast bar. v2.0 treats these as breakouts, not sweeps.
- **Pre-02:00 sweeps (Q2) get the tightest limit**, about 4–6 pips, because Asian-session ATR is low.
- **The limit moves with very recent volatility.** One large M5 bar raises ATR(M5), and so the limit, for the next hour or so.
- **The lower limit is below the spread.** 0.05 × ATR(M5) is about 0.3–0.6 pips, while the median spread is about 2.9 pips. On mid prices, a "sweep" can be smaller than the spread.

**How it interacts with other rules:**
- The stop goes beyond the sweep extreme, so a deeper sweep means a wider stop.
- The stop cap (1.5 × ATR(H1) proposed), the R:R minimum and the cost gate all act on that stop already.
- So a deep sweep is partly limited twice.

**Options** (choose one, or keep):
- **S-a.** Keep 0.75 × ATR(14, M5) (v2.0 default; v2.0 [E] range 0.50–1.20).
- **S-b.** Keep the rule but measure it on a slower ATR: 0.75 × ATR(14, M15), or 0.25 × ATR(14, H1). The H1 version is about 7 pips at the median ATR(H1) of 29.3 in windows, but it moves less within the day.
- **S-c.** Raise the multiple to the top of the v2.0 range: 1.20 × ATR(M5), about 6–14 pips by hour.
- **S-d.** No upper limit. Let the stop cap and the "close back within 3 bars" rule do the work.
- **Separately, for the lower limit:**
  - **S-e.** Keep 0.05 × ATR(M5).
  - **S-f.** Require the excursion to be at least the spread at that bar.

## 7. Stop room (measured earlier, years 1–3, no outcomes)

These figures come from a proxy (`docs/v3-spread-report-y13.txt`): at each M5 close in a window, the stop point is the further of the last M5 swing and the 12-bar extreme, plus 0.25 × ATR(M5).
- The proxy stop has a median of 0.56 × ATR(H1) and a 90th percentile of 1.41.
- A 1.0 cap would reject 22.2%; a 1.5 cap, 8.5%.
- **Proposal: 1.5 × ATR(14, H1).**

The new sweep timing (Q2) and the 09:00–12:00 window do not change the proxy much, because the proxy already covers every window bar. This should be re-checked on real v3 setups at step 1 of §12, using counts only.

## 8. Score (grading only in the first test)

| v2.0 factor | v3 | note |
|---|---|---|
| 1 swept tier 20/13/7 | **drop** | only Tier A can be swept now (Q3), so it is always 20 |
| 2 window class | keep | Silver Bullets 15. **Macros 09:50–10:10 and 10:50–11:10: 12. PM SB: 12 (it trades at 0.5×, R19 b). The rest of 09:00–12:00: 7 (lowest).** The rest of London Open and NY AM: 7 |
| 3 HTF nesting 15/9/3 | keep | not a gate |
| 4 divergence | drop for GBPJPY | no partner pair |
| 5 environment +12 / 0 / −10 | keep, with E_d and K + P only (no DXY terms); HRLR −10 kept | owner |
| 6 displacement (move size) | **kept (R14 a)**: ≥ 2.5 × ATR(M5) → 10; 1.5 to < 2.5 → 6; < 1.5 → 0 (boundaries as v2.0) | move = from the sweep extreme to the furthest price of the move up to the 5m break bar, in ATR(14, M5) at the break bar (R22.7, as v2.0). §2.3 has no size gate |
| 7 target geometry | R:R ≥ 2.0 → 10; 1.4–2.0 → 6; 1.3–1.4 → 0 (**R14 a**) | R:R bands from the owner, R:R on mid before spread. There is no tier condition, so the v2.0 factor-7 gap does not arise |
| 8 bias strength | **\|total\| = 5 → 6, 3 → 4, 1 → 2 (R14 b)** | the bias gate is sign only |
| 9 weekly profile | drop | always 0 |
| 10 cost efficiency | drop | repeats the cost gate |
| P path −12 | drop; counted once inside environment K | owner: count once |
| order block present | logged, **0 points** | owner (Q4) |
| confirmation type (BOS / three candles) | logged, 0 points | owner |

- No floor and no HRLR half size; the score never blocks in the first test.
- Results by score third are description only. A floor may only come in a later, signed version, tested on data not used to choose it.

## 9. Owner's earlier answers (for the record)

- Q1: H4 ±2, H1 ±2, D1 ±1.
- Q2: b.
- Q3: a.
- Q4: b (FVG, no leg size, OB logged).
- Q5: b.
- Q6: c (H1 swing range, extended).
- Q7: b.
- Q8: the owner's own GBP/JPY/USD list (§2.11).

## 10. Questions

### 10.1 Owner's answers to R1–R16 (2026-12-26)

| Q | Answer | Built into |
|---|---|---|
| R1 | a: swings 2 bars each side, closed bars, no lookback limit | §2.1 |
| R2 | a: always the last break | §2.1 |
| R3 | b: 5m break any time before 15:30, if price has not traded beyond the sweep extreme | §2.3, §1.4 |
| R4 | b: 5m break closes at or after 02:00 | §2.3 |
| R5 | a: BOS only; CISD logged, not used | §2.3 |
| R6 | a: H1 range fixed at the 5m break; only the ends extend | §2.4 |
| R7 | a: a wick at or beyond the midpoint | §2.4 |
| R8 | a: tolerance on the wrong side of the midpoint | §2.4 |
| R9 | (i) a, (ii) a, (iii) a | §2.5 |
| R10 | a: setup stays live; a later entry needs a fresh confirmation, not the rejected one | §2.6 |
| R11 | c: new sweep + 5m break; the v2.0 limit of one re-entry, only after a stop-out | §2.6 |
| R12 | other: before entry the setup dies only if price reaches the nearest opposing Tier A level, fixed at the 5m break. Tier B/C pools don't kill it. The trade's target is chosen at entry by Q7 | §2.6 |
| R13 | a: the newest 5m break replaces the older; after a trade R11 applies | §2.6 |
| R14 | factor 6 a; bias strength b (2/4/6); R:R points a | §8 |
| R15 | a: inclusive (≤ 90 min) | §2.11 |
| R16 | S-c (1.20 × ATR(14, M5)) and S-f | §2.2, §6 |

**Conflicts found (revision 3):** none between the answers themselves. Two points from earlier text did not hold up:
- **The PM Silver Bullet rule in revision 2 was wrong.** It said the v2.0 condition was only "the morning produced no trade". v2.0 §11.2 has more conditions, and some clash with R3 and Q2. See R19.
- **R11's "v2.0 limit of one re-entry" brings two more v2.0 conditions with it:** half size, and "DOL unbreached". v3 has no DOL. See R18.

### 10.2 Owner's answers to R17–R22 (2026-12-26)

| Q | Answer | Built into |
|---|---|---|
| R17 | (i) a: a new reach of the half after the rejected bar, and the count restarts; (ii) a: a fresh BOS breaks an M1 swing confirmed after the rejected bar | §2.6 |
| R18 | (i) a: 0.5× size, counted as 0.5R; (ii) a: the stopped trade's target not reached since the stop-out; (iii) a: no re-entry in the PM Silver Bullet | §2.6 |
| R19 | b: an entry window at 0.5× (0.5R), open only if no trade was taken earlier that session | §2.7 |
| R20 | (i) a wick; (ii) a: unswept Tier A only; (iii) a: no level means no death by level | §2.6 |
| R21 | a: the stored spread of the M5 bar that made the extreme; S-f replaces 0.05 × ATR | §2.2, §6 |
| R22 | all eight draft readings confirmed | §2.1–§2.8, §8 |
| §1.4 | the body-close rule covers structure breaks only, so a wick reaching the midpoint is fine | §1.4 |

### 10.3 Questions left (R23, R24): these change which trades are taken

I read the whole draft through once more for contradictions. Two points left open would change which trades are taken, so they are asked here rather than chosen. Everything else found is a coding detail, listed in §10.4.

**R23. Does a touch smaller than the sweep minimum consume a level?** Under the v2.0 consumption rule, a level is used up once price trades beyond it by more than 0.05 × ATR(M15), about 0.5–1 pip. S-f now requires a sweep of at least the spread, about 2.9 pips. So a poke of 1–2 pips beyond a level would use it up without being a sweep. After that the level can never be swept, and it no longer counts:
- for stop near liquidity (§2.8);
- for the death level (§2.6);
- as a target (§2.9).

Options:
- a) Keep the v2.0 consumption rule unchanged (closest to v2.0). Such a poke uses up the level.
- b) A level is consumed only when price trades beyond it by at least the sweep minimum (the spread at that bar). This applies the same rule everywhere a level is "unswept".

**R24. A new sweep while a setup is live.** Most new sweeps on the same side would first trade beyond the live setup's sweep extreme, which already kills it. One case does not. Take a setup on a pre-02:00 sweep of the previous day's low. The London low forms at 05:00 above that extreme. A later dip through the London low is then a new sweep, while the first setup (5m break done) is still live. v2.0 says that of two same-direction sweeps "only the latest is live", but v2.0 wrote that for sweeps with no displacement between them. R13 a says the newest 5m break wins.
- a) The new sweep replaces the live setup at once. The old setup ends, and a new 5m break on the new sweep is needed.
- b) The old setup stays live. The new sweep becomes a second candidate, and whichever has the latest 5m break is used (R13 a).

### 10.4 Coding details found in the final read: readings applied (closest to v2.0), for review before signing

None of these changes which setups qualify under the rules above. They fix how a rule is computed. Each uses the reading closest to v2.0. Change any you disagree with before signing.

- **C1. Half-size trades in the results** (§12): see §12, "Half-size trades".
- **C2. Loss limits.** The 2R daily and 5R weekly limits use the size-weighted R, so a half-size stop-out counts as −0.5R. This follows your "counted as 0.5R". **Note:** the v2.0 code adds each trade's unweighted R (a half-size stop counts −1R there), so this is a deliberate difference from the v2.0 code, made because of your answer.
- **C3. The stop's M5 swing and ATR.** These are taken at the last closed M5 bar at the confirmation bar, using the v2.0 swing rule (k = 2).
- **C4. Entry bar outside a window.** If the confirmation bar is in a window but the next 1m bar (the entry bar) is not, for example confirming at 04:59, the window gate rejects it and R10 applies. A 1m bar is in a window if its minute is in it (the v2.0 "last minute" rule).
- **C5. R:R before spread.** This is measured on mid: the mid open of the entry bar to the stop level and to the target level. Target levels are the pool prices with no offset (v2.0 pool levels; merged pools use the v2.0 merge price).
- **C6. "Trades beyond the sweep extreme" and "reaches the death level".** Both are tested on M1 mid highs and lows, because v2.0 computes structure on mid. Fills and exits use bid/ask (v2.0 execution): a long's target and stop are hit on the bid, a short's on the ask.
- **C7. "No trade taken earlier that session"** (PM Silver Bullet) means no entry filled earlier that session. With market entries, every accepted confirmation fills.
- **C8. Random-entry comparison size.** Each random entry uses the same size as the real trade it is matched to (§12).
- **C9. Stop-near-liquidity levels.** These are the Tier A levels that exist and are unconsumed at the confirmation bar, as in the v2.0 pool timing. For example, the London high/low exists only from 05:00.

### 10.5 R17–R22 as asked (record)

**R17. "A fresh confirmation" after a rejection (R10).**
- (i) Must price reach the correct half again after the rejected confirmation bar?
  - a) Yes: a new M1 wick at or beyond the midpoint, after the rejected bar. The three-candle count restarts after that new reach bar.
  - b) No: the earlier reach still counts; only the confirmation must be new.
- (ii) For a 1m BOS, the break that closed on the rejected bar has already happened. Which swing must a fresh BOS break?
  - a) An M1 swing confirmed after the rejected bar.
  - b) The most recent confirmed swing at the new bar, even if it is the swing already broken. (Any later close beyond it would count, so this behaves almost like "the next bar that closes beyond".)

**R18. The re-entry after a stop-out (R11 c).** v2.0 §12.6 allows one re-entry per session at **0.5× size**, if the **DOL is unbreached**, the bias is unchanged, the full sequence is fresh after the stop, and the cost gate passes afresh.
- (i) Size:
  - a) 0.5× (v2.0): the re-entry risks 0.5R and is counted as 0.5R in the results;
  - b) full size, 1R.
- (ii) "DOL unbreached" has no v3 meaning. Replace it with:
  - a) the stopped trade's target has not been reached since the stop-out;
  - b) drop the condition (the new setup's own death rule already covers it).
- (iii) May the re-entry be taken in the PM Silver Bullet? (This depends on R19.)
  - a) No.
  - b) Yes, if the PM rules allow it.

**R19. PM Silver Bullet (14:00–15:00) conditions.** v2.0 §11.2 conditions:
- price has not reached the DOL;
- daily loss limit not hit;
- a valid AM setup existed (owner ruling: an order was placed) but no trade filled;
- a **fresh sweep and displacement formed inside 14:00–15:00**;
- Tier A/B only;
- **0.5× size**;
- no re-entry after a PM stop-out.

In v3 the sweep can come from 19:00 and the setup lives to 15:30 (Q2, R3), so "a fresh sequence inside the window" clashes. Choose:
- a) The PM SB is simply an entry window, open only if no trade was taken earlier in the session. Any live setup may confirm there. Full size.
- b) As a), but at 0.5× size.
- c) Keep the v2.0 conditions mapped to v3: a new sweep and a 5m break inside 14:00–15:00, at 0.5× size; "a valid AM setup" means a confirmation was rejected or a setup was live in the morning.
- d) Other.

**R20. The death level (R12).**
- (i) "Reaches" the level:
  - a) any M1 wick at or beyond it (as R7);
  - b) an M1 close at or beyond it.
- (ii) Which levels count?
  - a) Only unswept (unconsumed) Tier A levels on the opposing side at the 5m break.
  - b) Any Tier A level, swept or not.
- (iii) If no opposing Tier A level exists at the 5m break (for example, price is already above the previous week's high on a long):
  - a) there is no death-by-level; only the sweep-extreme rule and 15:30 apply;
  - b) no setup.

**R21. Which spread for the sweep lower limit (S-f)?**
- a) The stored spread of the M5 bar that made the sweep extreme (ask − bid at its close).
- b) The largest M1 spread during the excursion.
- c) s_norm for that time bucket.

Also please confirm the draft reading that **S-f replaces** the 0.05 × ATR lower limit rather than adding to it. In practice they almost never differ (§6).

**R22. Coding details (draft readings; confirm all, or change any).**
1. **Warm-up.** The data starts 2021-11-01. A session is skipped until each of D1, H4 and H1 has at least one break of structure in the loaded history. Without this, an early session could have a timeframe with no break, and the bias total could be even or zero.
2. **The 5m break swing.** This is the most recent opposing M5 swing confirmed by the break bar, wherever it formed. (The v2.0 code required it to form before the sweep extreme.) The FVG must lie between the sweep-extreme bar and the break bar.
3. **Breaks before 02:00 (R4 b).** A break closing before 02:00 is ignored. A later break must close beyond the most recent opposing M5 swing confirmed at that later bar.
4. **The 1m BOS bar.** Like the three candles, it must come after the reach bar (not on it).
5. **Three candles.** close > open strictly (long). A doji or an opposite candle restarts the count.
6. **ATR(M5) for the tolerance, the stop buffer and the sweep limit.** Use the last closed M5 bar at the moment of the test: the confirmation bar for the tolerance and the stop, the sweep bar for the sweep limit.
7. **Factor 6 move size.** As in v2.0: from the sweep extreme to the furthest price of the move up to the 5m break bar, in ATR(14, M5) at the break bar.
8. **Sweep and 5m break during an open trade.** These are ignored. A re-entry needs a sweep that happens after the stop-out (v2.0 "fresh sequence after the stop").

### 10.6 R1–R16 as asked (record)

**R1. Bias: what counts as a break of structure on H4/H1/D1?**
- a) A body close beyond the most recent confirmed swing (2 bars each side, the v2.0 swing rule), closed bars only, searched back without limit.
- b) The same with 3 bars each side.
- c) Other (state the swing rule).

**R2. Bias ties inside a timeframe.** If a timeframe has no break in the last N bars, does it score 0? (With 0 allowed, the total can be even, so a flat bias is possible.)
- a) No: always use the last break, however old.
- b) Yes: 0 if the last break is older than N bars (please give N per timeframe); a total of 0 means no trading that session.

**R3. How long may the 5m break come after the sweep?**
- a) Within 12 M5 bars (the v2.0 rule).
- b) Any time before 15:30, as long as price has not traded beyond the sweep extreme.
- c) Within N M5 bars (please give N).

**R4. May the 5m break happen before 02:00, before the bias exists?**
- a) Yes; it is checked against the bias at 02:00.
- b) No; the 5m break must close at or after 02:00.
- c) No; the 5m break must close inside an entry window.

**R5. Which 5m breaks count?**
- a) BOS only (a close beyond the last opposing M5 swing).
- b) BOS or CISD (a close beyond the run of opposite candles), as in v2.0.

**R6. When is the H1 range (Q6) fixed?**
- a) At the 5m break, using the H1 swings confirmed then. After that only the ends extend, when price goes beyond them.
- b) Recomputed on every bar, so a newly confirmed H1 swing replaces it.

**R7. What does "price reaches the correct half" mean?**
- a) Any M1 price (wick) at or beyond the midpoint.
- b) An M1 close at or beyond the midpoint.

**R8. Which side of the midpoint does the 0.25 × ATR(M5) tolerance measure?** Draft reading: entry may be at most 0.25 × ATR(M5) on the *wrong* side (e.g. a long up to midpoint + 0.25 × ATR). Correct?
- a) Yes.
- b) No (please describe).

**R9. 1m confirmation details.**
- (i) The 1m BOS swing:
  - a) the most recent confirmed M1 swing, 2 bars each side;
  - b) the high (long) / low (short) of the pullback leg;
  - c) other.
- (ii) "Three candles closing in the trade direction":
  - a) three consecutive candles with close > open (long);
  - b) three consecutive higher closes;
  - c) both at once.
- (iii) Where the count starts:
  - a) all three after the bar that reached the correct half;
  - b) that bar may be the first.

**R10. If a confirmation is rejected by a gate** (outside a window, tolerance, R:R, stop cap, stop near liquidity, cost, news):
- a) the setup stays live, and a later pullback + confirmation may be used;
- b) the setup dies.

**R11. After a trade closes:**
- a) one trade per session, then stop;
- b) the same setup may trade again after a fresh pullback + confirmation;
- c) a new trade needs a new sweep and 5m break (v2.0 re-entry: at most one, after a stop-out).

**R12. "The setup dies if price reaches the target": which target, before any entry exists?**
- a) The nearest opposing pool at the time of the 5m break. The trade's own target is then chosen again at entry by Q7.
- b) One target chosen at the 5m break and used for both.

**R13. What is a separate setup, for "use the latest 5m break"?**
- a) Any new 5m break after a live sweep, even the same sweep; the newer one replaces the older.
- b) A new setup needs a new sweep.

**R14. Score points.**
- Factor 6 (move size, no longer a gate), below 1.5 × ATR(M5):
  - a) 0, with 6 for 1.5–2.5 and 10 above;
  - b) drop factor 6.
- Bias strength (|total| = 1/3/5):
  - a) not scored;
  - b) 2/4/6.
- R:R band points 0 / 6 / 10:
  - a) as drafted;
  - b) other.

**R15. The 90-minute double-event rule boundary.** NFP 08:30 + ISM 10:00 is exactly 90 minutes and blocks 3 sessions in years 1–3:
- a) inclusive (≤ 90 min, the v2.0 code);
- b) exclusive (< 90 min, which blocks 0 in years 1–3).

**R16. Sweep limits (§6):**
- upper limit: S-a, S-b, S-c or S-d;
- lower limit: S-e or S-f.

## 11. Owner sign-off

Signing approves the summary, §1–§8 and §12 as answered in §10, including the [G] changes in §1.4 and the readings in §10.4. It freezes the rules before any run. After signing, every parameter value is fixed. Any later change is a new version, logged with its date and reason, and makes every period seen so far "used".

Signed: ________________ Date: __________

## 12. Test plan (fixed before any run; limits unchanged)

Periods (GBPJPY data 2021-11-01 to 2026-10-30):
- **Years 1–3**: sessions before 2024-12-15.
- **Years 4–5**: 2024-12-15 to 2026-10-30. **May–August 2026 is already seen.**

Steps, in order. Each starts only if the one before passes.

0. **Build and check, no market results.**
   - Write the v3 code to this document.
   - Unit tests on hand-built bars for every rule in §2, including both confirmation types, the range extension, the entry tolerance, stop-near-liquidity, target fallback and the setup-life rules.
   - A no-look-ahead test, a determinism test (two runs, identical output) and the v2.0 cost-model test (no fills at mid).
   - The owner hand-checks 10 v3 setups drawn at random (fixed seed) from years 1–3 against these rules, using the blind method used for v2.0.
1. **Counts only, years 1–3.**
   - Count per year:
     - sessions by bias direction;
     - sweeps (before / after 02:00);
     - 5m breaks;
     - pullbacks;
     - confirmations by type;
     - each gate's rejections, including stop-near-liquidity and entry tolerance;
     - trades taken: full size, re-entries (0.5×) and PM Silver Bullet (0.5×).
   - Re-run the §7 stop-room check on real setups.
   - No exits, no R, no P&L.
   - **Minimum: 100 trades in years 1–3.** Fewer means stop with "insufficient trades"; no loosening to reach it.
2. **One backtest, years 1–3.** Bid/ask fills, OANDA quoted spreads, the rules as signed, run once. Code-vs-rule fixes only; each is logged and the run repeated, keeping both.
   - **Pass (all must hold):**
     - ≥ 100 trades;
     - expectancy > +0.15R net;
     - profit factor > 1.25;
     - maximum drawdown < 12R;
     - expectancy > 0 at 1.5 × spread;
     - beats the random-entry comparison.
   - **Reported, never used to pass:** results by score third, window (including 09:00–12:00 outside the macros), R:R band, confirmation type, sweep before/after 02:00, order block present/absent, exit reason (target / stop / event / 16:55), intervention days, net vs gross R:R, and the break-even spread multiple.
3. **Final test, years 4–5, once.**
   - **Pass:**
     - ≥ 50 trades, excluding May–August 2026;
     - the same five limits;
     - all of it must also hold with May–August 2026 excluded.
   - No second final test.

**Half-size trades** (re-entries and PM Silver Bullet, 0.5×). This sets how they are counted; no limit changes.
- **1R** is the risk of a full-size trade. A half-size trade's result is its own price-R × 0.5. So a half-size stop-out is −0.5R, and a half-size trade that wins 2 : 1 is +1.0R. All money results use these size-weighted R values: expectancy, profit factor, drawdown, the 1.5 × spread check, and the daily and weekly loss limits.
- **Trade minimums** (100 in years 1–3, 50 in years 4–5): every trade counts as one trade, whatever its size. This is the v2.0 trade count.
- **Expectancy** = the sum of size-weighted R ÷ the number of trades, so a half-size trade counts as one trade in the divisor. This is the v2.0 formula (total R ÷ number of trades) with the owner's 0.5R weighting. The limit stays > +0.15R.
- **Profit factor** = the sum of winning R ÷ the sum of losing R, both size-weighted. **Maximum drawdown** is taken on the running sum of size-weighted R.
- **Random-entry comparison:** each random entry has the same size as the real trade it is matched to, and its R is weighted the same way. Expectancy is computed by the same formula for real and random sets.
- **Reported, never used to pass:** results for full-size trades only and for half-size trades only; and the expectancy with every trade unweighted (price-R).

**Random-entry comparison** (steps 2 and 3, seed fixed at signing):
- For each real trade, draw 100 random entries:
  - same session day, at a random minute inside an entry window (§2.7), outside event blackouts;
  - same direction and the same size (full or 0.5×);
  - same stop distance in ATR(M5) units, and the same R:R to a target at that distance;
  - same costs; the same event and 16:55 exits.
- Build 1,000 random sets the same size as the real set.
- **Pass:** the real expectancy is above the 95th percentile of the random sets.
- A random-direction version is reported for information only.

**Reporting:** trade counts by year first. Year 4–5 figures are never shown before step 3.
