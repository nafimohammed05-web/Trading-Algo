# Strategy v3: DRAFT (not signed, not built)

Status: **draft for the owner's review. Revision 2, 2026-12-24**: it includes the owner's answers to the first eight questions, and those answers replace any earlier v3 choices. v2.0 stays frozen: no v2.0 code, parameter, events file or label is changed by this document. There is no v3 strategy code, no v3 trade count and no v3 backtest. Nothing may be built or run until the owner has answered §10 and signed §11.

Basis: the owner's instructions and answers of 2026-12-24, and `docs/journal-vs-spec.md`. Points the owner did not settle are **not** decided here. They are asked in §10. Items marked **[from v2.0]** carry over unchanged from v2.0 unless the owner says otherwise.

Instrument: **GBPJPY only** for the first test. Structure on M5, confirmation on M1, bias from D1/H4/H1.

---

## 1. Conflicts and consequences (none resolved silently)

1. **No leverage caps risk per trade far below 1%.** With notional ≤ equity, the most a GBPJPY trade can lose is (stop distance ÷ price) of equity. At about 175 on GBPJPY, a 17-pip stop risks at most **about 0.10%**, and a 46-pip stop about 0.27%. The 0.5% ceiling only binds above about 86 pips. The ~1% risk per trade in the journal needs leverage. No leverage is kept. Results are judged in R.
2. **A 1.3 R:R before spread can be below 1:1 after spread.** At the 15% cost limit the stop is 5.67 × spread, and a 1.3 trade nets 0.96. At a 10% cost share it nets about 1.07.
3. **The new events are only in a v3 file.** Adding them to `data/events/tier1_events.csv` would change frozen v2.0 results, so `data/events/events_v3.csv` holds them. `tier1_events.csv` was regenerated and checked byte-identical.
4. **[G] governance bounds that v3 loosens.** All of these need the owner's signature on §11:
   - `spread_gate_pct` 0.10 → 0.15 (approved);
   - `min_rr` 2.0 net → 1.3 before spread;
   - TP1 at +2R and the TP1/TP2 stop steps are removed;
   - `max_stop_atr_h1` 1.0 → 1.5 is proposed (§7);
   - **the sweep no longer has to be inside an approved window** (v2.0 S6 [G]; Q2 answer);
   - **G7 is no longer absolute**: the entry may sit 0.25 × ATR(M5) past the midpoint (owner rule);
   - **the v2.0 SWEPT expiry** ("displacement within 12 bars, no extension [G]"): whether it stays is question R3.

   [G] items kept unchanged:
   - no leverage;
   - 1% absolute ceiling and 0.5% risk ceiling;
   - body-close rule;
   - 1.5 × s_norm spread check;
   - 2R daily and 5R weekly loss limits;
   - 15:30 no new entries; 16:55 flat; 17:00 assert flat.
5. **The bias is never flat.** The H4 (±2), H1 (±2) and D1 (±1) points always sum to an odd number, so every session gets a direction. v2.0 stood down on about 75% of sessions for lack of bias. v3 has no stand-down days from bias.
6. **Pools exist only after they form.** The Asian high/low is known at 02:00 and the London high/low at 05:00. A sweep between 19:00 and 02:00 can therefore only be of the previous day's or previous week's high/low. The Asian and London levels can only be swept after they form. This follows from Q2 + Q3; there is nothing to choose.
7. **Open trades close before events.** The v2.0 pre-event phase (T−60 → T) closes open positions by default [from v2.0]. Because the setup lives until 15:30, more trades will be open into the 08:30, 10:00 and 14:00 NY US releases. Those trades exit at T−60 with exit reason "event". This is how v2.0 behaves; it is noted because it will be more frequent in v3.
8. **May–August 2026 is marked already seen** (earlier GBPJPY diagnostics touched May 2026 as well as June–August). Yen intervention days are logged in `data/events/jpy_intervention_info.csv` (§3), for information only.

---

## 2. Rules (owner's answers built in)

### 2.1 Bias (Q1)
- On each of **H4, H1 and D1**, find the **last body-close break of structure**. That is the most recent bar that closed beyond the most recent confirmed opposite swing; the swing definition is question R1. A bullish break scores + and a bearish break scores −.
- Points: **H4 ±2, H1 ±2, D1 ±1.** The bias is the sign of the total, so D1 decides only when H4 and H1 disagree.
- Computed **once at 02:00 NY** from closed bars only. It never flips that session.
- The dollar is **log only**: v2.0 dollar bias and DXY correlation numbers are recorded for each session but never block.

### 2.2 Sweep (Q2, Q3)
- **Levels (Q3): Tier A only:** previous day high/low, previous week high/low, Asian high/low (19:00–02:00) and London high/low (02:00–05:00) [from v2.0 §4.3.2]. A level must be unswept (not consumed) since it formed.
- **Timing (Q2):** any time from **19:00 NY the evening before** (the same 17:00–17:00 session), checked against the 02:00 bias. For a long bias the sweep is of a low (sell-side); for a short bias, of a high.
- **Qualification** [from v2.0]: excursion beyond the level of 0.05–0.75 × ATR(14, M5), plus an M5 close back inside within 3 bars (see §6 on the 0.75 limit). Rotational rule: opposite-direction sweeps within 6 bars are both discarded. Of two same-direction sweeps, the later one replaces the earlier.

### 2.3 5m break (Q4)
- An **M5 body close beyond the most recent opposing confirmed M5 swing** (k = 2), in the bias direction. Whether CISD also counts is question R5.
- **At least one fair value gap of at least 0.15 × ATR(14, M5)** must sit inside the move [from v2.0 D3]. There is **no minimum leg size** (v2.0 D2 dropped).
- **Order block:** logged (present or not, with its price range). It is not required and earns no points.
- How long after the sweep the break may come is R3; whether it may come before 02:00 is R4.

### 2.4 Range and pullback (Q5, Q6, owner rule)
- **Range (Q6c), longs:** from the latest confirmed H1 swing high to the last confirmed H1 swing low before it. If price has since gone beyond either end, that end moves to the new extreme. Shorts mirror this. When the range is fixed is R6.
- **Pullback:** after the 5m break, price must **reach the discount half (long) or premium half (short)** of that range before the 1m confirmation. What "reach" means is R7.
- **Entry tolerance:** the entry price (the next 1m open) may be past the midpoint by **at most 0.25 × ATR(14, M5)**. For a long that means entry ≤ midpoint + 0.25 × ATR(M5).
- **No array required (Q5):** price does not have to be inside an FVG or order block.

### 2.5 1m confirmation (owner rule)
- **Always required, after the pullback.** Whichever comes first is accepted:
  - (i) a **1m body-close BOS**: an M1 close beyond the most recent confirmed opposing M1 swing (swing definition R9);
  - (ii) **three 1m candles in a row closing in the trade direction** (definition R9).
- **Entry at the next 1m open:** at the ask for longs, at the bid for shorts. The log records which confirmation fired.
- The confirmation bar and the entry bar must be inside an entry window (§2.7).

### 2.6 Setup life and choice (owner rule)
- After the 5m break, a setup **lasts until 15:30 NY** that session.
- It dies early if price **trades beyond the sweep extreme** or **reaches the target**. Which target is meant before entry is R12.
- If several setups are live, the one with the **latest 5m break** is used. What counts as a separate setup is R13.
- What happens after a rejected confirmation is R10; what happens after a closed trade is R11.

### 2.7 Windows (owner rule)
- **Entry windows (NY):**
  - London 02:00–05:00 (Silver Bullet 03:00–04:00);
  - NY AM 07:00–09:00 (Silver Bullet 08:00–09:00);
  - **09:00–12:00** (replaces the two macro windows as entry limits);
  - PM Silver Bullet 14:00–15:00. Its v2.0 condition, "only if the morning produced no trade", is kept [from v2.0].
- **Blocked** [from v2.0]: 05:00–07:00, 12:00–13:30, 15:15–15:45. No new entries after 15:30.
- A bar is "in" a window if its last minute is in it [from v2.0].

### 2.8 Stop (earlier instruction + owner rule)
- **Placement, long:** below whichever is further from entry, the sweep extreme or the most recent confirmed M5 swing low, by **0.25 × ATR(14, M5)**. Shorts mirror this.
- **Never moved** after entry.
- **Cap:** stop ≤ 1.5 × ATR(14, H1), proposed (§7).
- **Stop near liquidity: skip the trade** if an unswept Q3 level on the stop side lies between entry and stop, or within 0.20 × ATR(14, H1) beyond the stop. "Unswept" = not consumed, using the v2.0 consumption rule: traded beyond by more than 0.05 × ATR(M15).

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
- **Kept from v2.0:** the blackout phases, the calm test and the 90-minute double-event rule.
- **Yen intervention:** not filtered (unscheduled); known days are logged only.

## 3. Events file (v3)

`data/events/events_v3.csv` = the v2.0 rows + the rows below. It is built by `python scripts/build_events.py --v3 --write`; sources are in `data/events/SOURCES.md`.

| Event | Rows | Release time used | Time verified on |
|---|---|---|---|
| US CPI | 71 (2021–2026) | 08:30 New York | BLS 2025/2026 schedule pages |
| UK CPI | 72 | 07:00 London | ONS release page |
| Japan national CPI | 62 (from Nov 2021) | 08:30 Tokyo | e-Stat calendar (2026 only) |
| **UK labour market** (new) | 62 (Nov 2021 – Dec 2026) | 07:00 London | ONS release page, Dec 2026 ("Released: 15 December 2026 7:00am") and Jan 2027 calendar entry; earlier releases not individually checked |
| **ISM Manufacturing** (new) | 61 (Dec 2021 – Dec 2026; the 2021-11-01 release for October 2021 is MISSING, so the first data day has no ISM row) | 10:00 New York | ISM's own releases as published on PR Newswire ("10:00 ET"). ismworld.org is behind a login and could not be read. The dates came from a summary of the PR Newswire listing, not from each release page: they are continuous (one per month, first business day) but should be spot-checked |
| **US advance GDP** (new) | 20 (2021 Q4 – 2026 Q3) | 08:30 New York | BEA release pages ("EMBARGOED UNTIL RELEASE AT 8:30 a.m. EST/EDT") for 2021 Q4 – 2024 Q4; BEA schedule pages for 2025–2026. 2025 Q3: the advance estimate was cancelled by the shutdown and replaced by the "initial estimate" on 2025-12-23, which is used instead. 2021 Q3 (28 Oct 2021) is before the data starts |
| v2.0 rows unchanged | NFP, FOMC, BoE, BoJ, ECB | as v2.0 | BoJ 03:00 UTC is still an approximation |

**Yen intervention, information only** (`data/events/jpy_intervention_info.csv`, from the MoF intervention CSV and monthly pages; published data runs to 2026-11-26). All operations bought yen and sold USD:
- 2022: 09-22, 10-21, 10-24;
- 2024: 04-29, 05-01, 07-11, 07-12;
- 2026: 04-30, 05-04, 05-06, 07-30, 07-31, 08-03.

There are none in 2021, 2023 or 2025. Trades on these days will be listed separately in reports, as description only.

**Double-event rule, years 1–3** (`scripts/v3_double_events.py`, calendar only, output in `docs/v3-double-events-y13.txt`). With this list, years 1–3 hold 310 GBPJPY events on 274 sessions. The 90-minute rule blocks **3 whole sessions**: 2022-04-01, 2023-09-01 and 2024-11-01. Each is NFP (08:30) + ISM Manufacturing (10:00) on the same Friday, **exactly 90 minutes apart**. They are blocked only because the v2.0 code counts a gap of ≤ 90 minutes, so the boundary is inclusive (question R15). With the v2.0 file and v2.0 GBPJPY list the count is 0.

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
- **Sweep:** Tier A/B/C pools inside windows → Tier A only, from 19:00.
- **5m break:** D2 leg size dropped.
- **Entry:** v2.0 used resting limit orders at array prices with G7 on the displacement range. v3 uses a market entry after a 1m confirmation, with premium/discount on the H1 range plus a tolerance.
- **Targets:** the ladder and DOL → a single nearest target.
- **Stop:** wider, never moved, and skipped when liquidity sits near it.
- **Windows:** 09:00–12:00 now opens entries.
- **Score:** grades only, with no floor.
- **News list:** wider for GBPJPY (USD events added).

## 6. The sweep limit of 0.75 × ATR(14, M5): what it excludes (not changed)

ATR(14, M5) on GBPJPY moves through the day (years 1–3 medians, pips, by NY hour). The table shows ATR and the 0.75 × limit:

| NY hour | 19–01 | 02 | 03–05 | 06–08 | 09–11 | 12 | 13–15 | 16 |
|---|---|---|---|---|---|---|---|---|
| median ATR(M5) | 5.9–8.0 | 7.8 | 9.8–10.6 | 9.0–9.7 | 10.8–12.0 | 9.3 | 6.0–7.8 | 5.2 |
| 0.75 × ATR(M5) | 4.4–6.0 | 5.8 | 7.4–7.9 | 6.7–7.3 | 8.1–9.0 | 7.0 | 4.5–5.8 | 3.9 |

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
| 2 window class | keep | Silver Bullets 15. **Macros 09:50–10:10 and 10:50–11:10: 12. PM SB: 12. The rest of 09:00–12:00: 7 (lowest).** The rest of London Open and NY AM: 7 |
| 3 HTF nesting 15/9/3 | keep | not a gate |
| 4 divergence | drop for GBPJPY | no partner pair |
| 5 environment +12 / 0 / −10 | keep, with E_d and K + P only (no DXY terms); HRLR −10 kept | owner |
| 6 displacement 10/6 | **question R14**: leg size is no longer a gate, so the value below 1.5 × ATR is undefined | |
| 7 target geometry | R:R ≥ 2.0 → 10; 1.4–2.0 → 6; 1.3–1.4 → 0 (point values: question R14) | R:R bands from the owner |
| 8 bias strength | **question R14**: \|total\| can be 1, 3 or 5 | the bias gate is now sign only |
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

## 10. Open questions (R1–R16): please answer before sign-off

These are points the answers leave undefined, or that can't be coded exactly as written. Each lists options; "other" is always allowed. None is chosen here. Please answer from how you trade, not from what would have made money; nothing has been tested.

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

Signing approves §1–§8 as answered in §10, including the [G] changes in §1.4, and freezes the rules before any run. After signing, every parameter value is fixed. Any later change is a new version, logged with its date and reason, and makes every period seen so far "used".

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
   - Count per year: sessions by bias direction; sweeps (before / after 02:00); 5m breaks; pullbacks; confirmations by type; each gate's rejections, including stop-near-liquidity and entry tolerance; trades taken.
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

**Random-entry comparison** (steps 2 and 3, seed fixed at signing):
- For each real trade, draw 100 random entries:
  - same session day, at a random minute inside an entry window (§2.7), outside event blackouts;
  - same direction;
  - same stop distance in ATR(M5) units, and the same R:R to a target at that distance;
  - same costs; the same event and 16:55 exits.
- Build 1,000 random sets the same size as the real set.
- **Pass:** the real expectancy is above the 95th percentile of the random sets.
- A random-direction version is reported for information only.

**Reporting:** trade counts by year first. Year 4–5 figures are never shown before step 3.
