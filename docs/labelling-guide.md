# V1 labelling guide: the rules in plain English

Label in the order of `docs/labelling-order.csv`; the first 5 are a pilot (see `docs/labelling-format.md`). Use this with the blind gallery (`data/reference/setups_blind/gallery_blind.html`, built by `python scripts/make_blind_gallery.py`) and the column list in `docs/labelling-format.md`.

The rules below restate spec v2.0 §4.3 and §7–§12 as the engine applies them. Where the spec is silent, the engine's reading is used and marked *(interpretation)*. If you think a rule here is wrong, say so in `notes`; that is a V1 finding, not a labelling error.

## 0. What V1 does with your row

- **Bias.** Each row is one setup in one session. V1 replays that session with the bias forced to the row's `direction`, so ignore bias and dollar bias completely.
- **Matching.** Your row is matched to the engine's setup by `sweep_bar_close_ny`.
- **Times.** All times are New York time. "Bar close" means the bar's open time plus its length: an M5 bar opening 07:45 closes 07:50.
- **Prices.** All prices are mid prices.
- **Checks.**
  - Prices must agree within 2 pips (0.02 on JPY pairs).
  - Times must match to the bar.
  - Blank cells are not checked.
  - `final_gate` is never checked (it is for your notes).

## 1. What the gallery gives you

**Chart, top panel.** The 48 hours before the session plus the session, at the signal timeframe:
- Every chart draws the same reference levels in the same style, from the moment each is known: previous day high/low, previous week high/low, Asian high/low, London high/low. Nothing marks which level, if any, was swept.
- Green shading: approved windows. Grey shading: blocked windows.
- Dotted lines: 02:00 and 17:00 NY.
- Red lines: Tier-1 events for the pair.

**ATR panel.** ATR(14) of the signal timeframe.

**Zoom panels.** 02:00–09:30 and 09:30–15:30 NY. The time labels are bar open times.

**Level table.** The exact price of each level, when it became known, and the ATRs at 02:00. Also the typical spread: the median s_norm from 02:00 to 15:30.

**`<id>_bars.csv`.** Every signal bar in the chart span, with:
- `open_ny` and `close_ny`;
- mid `open`/`high`/`low`/`close` and `colour` (up, down or doji);
- `atr14_<tf>`: ATR of the signal timeframe including that bar;
- `atr14_M15_known` and `atr14_H1_known`: the ATR of the last M15 or H1 bar that had closed when this bar opened;
- `spread_last_min`: the live spread in the bar's last minute;
- `typical_spread_snorm`;
- `rho60_vs_dxy`;
- `window`: the approved window(s), `blocked:…`, or `-`.

**`<id>_tfc.csv`.** The context timeframe (M15 for M5 setups, H1 for M15 setups): the 300 bars before the session plus the session. Use it for swing points and equal highs/lows.

ATR, rho, levels and windows are computed in the gallery script with code independent of the engine, so V1 still tests the engine's versions.

## 2. Clock: when the engine looks at all

- **Gold is long-only** (C5). For XAUUSD, a short direction means the engine does nothing that session.
- **No target at 02:00, no setups.** If at 02:00 there is no level beyond price in the trade direction (no draw on liquidity, §7), the engine does nothing that session.

- **Bar closes only.** The engine acts only at the close of a signal bar whose last minute is inside an approved window and not inside a blocked one (the `window` column).
- **Approved windows:**
  - London Open 02:00–05:00 (Silver Bullet 03:00–04:00)
  - NY AM 07:00–09:00 (Silver Bullet 08:00–09:00)
  - Macros 09:50–10:10 and 10:50–11:10
  - PM Silver Bullet 14:00–15:00
- **Blocked windows:**
  - Lull 05:00–07:00
  - Lunch 12:00–13:30
  - 15:15–15:45
- **Cut-off.** No new orders after 15:30.
- **Outside windows.** A setup keeps its state between windows, but nothing new is checked on those bars. Bar-count limits (12 bars, 20 bars) still run.
- **PM Silver Bullet extras.** The setup must be Tier A or B. An order must already have been placed earlier in the same session. The sweep bar must be inside 14:00–15:00. The PM window is skipped if a morning trade happened.
- **Tier-1 events.** A Tier-1 event for either currency (gold uses the USD list) blocks new entries from 60 minutes before the event to 15 minutes after. After that, entries stay blocked until the market is calm; see §9.
- **Dollar correlation** (USD pairs only, not GBPJPY): `rho60_vs_dxy` is the correlation of the last 60 bar-to-bar log returns with the dollar index.
  - If |rho60| < 0.35, that bar is skipped.
  - If |rho60| > 0.35 with the wrong sign, nothing more happens in that session. The expected sign is positive for USDJPY, USDCHF and USDCAD, and negative for the others.

## 3. Liquidity pools (`pool_tier`, `pool_label`, `pool_price`)

| Tier | `pool_label` | What it is |
|---|---|---|
| A | `prev_day` | High/low of the previous 17:00–17:00 NY day |
| A | `prev_week` | High/low of the previous week (Sunday 17:00 to Sunday 17:00 NY) |
| A | `asian` | High/low of 19:00–02:00 NY in this session. It exists from 02:00. |
| A | `london` | High/low of 02:00–05:00 NY. It exists from 05:00. |
| B | `equal` | A swing point (as in Tier C) that belongs to a group of equal highs or lows. A group is two or more same-kind swings on the context timeframe, within the last 300 context bars, each within 0.15 × ATR(M15) of the previous one in price order. No context-timeframe close may be beyond the group's most extreme member since the first member formed. `pool_price` is the swept swing's own price; any member can be the one swept. *(interpretation)* |
| C | `swing_c` | Any other swing point on the context timeframe confirmed in the last 2 days |

- **Swing point** (context timeframe, k = 2): a bar whose high is strictly higher than the highs of the 2 bars before and the 2 bars after it (a swing low is the mirror). It is confirmed when the second bar after it closes.
- **Pools in play.** Previous day/week and Asian levels are taken at 02:00. London levels are added from 05:00. Swing pools are those confirmed in the last 2 days.
- **Used-up pools.** A pool is used up ("consumed") once any bar trades beyond it by more than 0.05 × ATR(M15). Wicks count. A used-up pool cannot be swept.
- **Several pools.** If one excursion takes several pools at once, the highest tier counts. Ties go to the pool with the largest excursion.

## 4. Sweep (`sweep_bar_close_ny`, `sweep_extreme`)

- **Side.** A short needs buy-side liquidity taken: a pool above price, swept. A long needs a pool below.
- **Qualification bar.** The sweep is the bar that closes back inside the pool level, below it for a short. Take that bar together with the bars immediately before it that closed at or beyond the level. That is at most 3 earlier bars; with more, it is not a sweep.
- **Excursion.** The highest high (short) or lowest low (long) of those bars, measured beyond the level. It must be at least 0.05 × ATR and at most 0.75 × ATR of the signal timeframe, using the ATR at the qualification bar.
- **Other conditions.**
  - The pool was not used up before the excursion began.
  - The qualification bar is an in-window bar (§2).
- **What to fill in.**
  - `sweep_bar_close_ny` = the close time of the qualification bar.
  - `sweep_extreme` = that highest high or lowest low.
- **Rotation.** If a sweep in the opposite direction qualifies within 6 bars of it, both are discarded.
- **Later sweeps.** A later same-direction sweep replaces a setup that is still waiting for displacement. The old one ends as `SWEPT`.

## 5. Displacement (`disp_kind`, `disp_detect_bar_close_ny`, `leg_start_ny`, `leg_end_ny`, `d2`, `d3`)

All of this uses the signal timeframe.

- **The leg.** It starts at the bar holding the sweep extreme (`leg_start_ny` = that bar's open time). It runs to the bar with the lowest low (short) or highest high (long) so far (`leg_end_ny` = that bar's open time).
- **D1, BOS (break of structure).** A bar closes below the most recent swing low (short) or above the most recent swing high (long). The swing bar must be earlier than the sweep-extreme bar, and its confirmation (2 bars later) must have closed by the bar being checked. Swings here are signal-timeframe swings, k = 2. Wicks never count.
- **D1, CISD (change in state of delivery).** A short CISD is the first close below the lowest low of the most recent unbroken run of up-close bars. A long CISD is the mirror: the first close above the highest high of the most recent run of down-close bars. A doji breaks a run. For the setup, a CISD must occur at or after the leg-start bar.
- **D2.** The leg's range, from the sweep extreme to the leg end, is at least 1.5 × ATR(signal timeframe) at the detection bar.
- **D3: a qualifying gap.** At least one fair value gap in the trade direction lies wholly inside the leg:
  - A **bearish gap** is a bar whose high is below the low of the bar two before it. The gap is the space between them.
  - A **bullish gap** is the mirror.
  - It **qualifies** if its height is at least 0.15 × ATR at the bar that completes it, and all three bars are at or after the leg-start bar. It does not need to be unfilled.
- **Detection bar.** The first bar after the sweep bar where D1, D2 and D3 all hold.
  - `disp_detect_bar_close_ny` = its close time.
  - `disp_kind` = `bos` if that bar's close breaks the swing, otherwise `cisd`.
- **The setup dies (`ARMED`, G6) if either:**
  - any bar after the sweep bar trades beyond the sweep extreme before detection; or
  - detection has not happened by the 12th bar after the sweep bar. The engine checks this only on in-window bars.
- **`d2`/`d3`.** Write Y or N. V1 checks only that displacement was found (Y) or not (N).

## 6. Entry arrays, stop and G7 (`array_rank`, `array_entry`, `array_stop`, `g7`)

**The candidate list, in this order:**
1. **E1, fair value gaps:** every qualifying gap from D3, earliest first. Entry = its midpoint (the "consequent encroachment"). Far edge = the gap's top (short) or bottom (long).
2. **E2, order block:** starting at the leg-start bar and going back at most 5 more bars, the first up-close bar (short) or down-close bar (long). Entry = the midpoint of its full high–low range. Far edge = its high (short) or low (long).
3. **E3, inverted gap:** a gap in the opposite direction (a bullish gap, for a short) that qualified when it formed. It counts if, after the leg-start bar and no later than the detection bar, a bar closed beyond its far side by at least 0.10 × ATR. For a short, that means a close below its bottom. Entry = its midpoint. Far edge = its top (short) or bottom (long).

There is no breaker (E4) in this engine version.

**Stop.**
- Buffer = 0.10 × ATR(signal timeframe) at the detection bar.
- Short: stop = the higher of the far edge and the sweep extreme, plus the buffer.
- Long: stop = the lower of the two, minus the buffer.

**G7 (premium/discount).**
- The midpoint = (sweep extreme + leg end extreme) / 2.
- A short entry must be at or above it; a long entry at or below it.
- An array on the wrong side is "chasing" and is skipped.

**Picking the array.**
- Walk down the list and take the first array that passes G7.
- If its stop is more than 1.0 × ATR(H1) from its entry, the whole setup is rejected (`ARMED`, `stop_too_wide`). The engine never tightens the stop.
- If no array passes G7, no order is placed. The setup waits and ends after 20 bars (`ARMED`, G7).

**What to fill in.**
- `array_rank` = the array taken, or `none`.
- `array_entry` and `array_stop` = its entry and stop.
- `g7` = the verdict for the **first** array in the list: `pass` or `chasing`.

## 7. G8, G10 and the 20-bar limit (`final_state`, `final_gate`)

**Target (the DOL, draw on liquidity).**
- At the 02:00 bar close, take the nearest level beyond price in the trade direction: above for a long, below for a short.
- The candidates are the unconsumed previous day, previous week and Asian levels, plus context-timeframe swing points confirmed in the last 2 days.
- If the next level beyond is within 0.20 × ATR(H1) of it, they merge, and the DOL is the outer one. Keep merging outward the same way.
- If the bar being checked trades beyond the DOL, move to the next level beyond.

**Spread.** Use `spread_last_min` of the bar being checked. Entry, stop and target each lose half a spread.

**G8.** (|DOL − entry| − spread) ÷ (|entry − stop| + spread) must be at least 2.0. If not, the setup is `ARMED` at G8.

**G10 (cost gate).** Both must hold:
- spread ÷ (|entry − stop| + spread) ≤ 0.10; and
- spread ≤ 1.5 × `typical_spread_snorm`.

If either fails, no order. The engine retries at each later in-window bar close, recomputing G8 each time. If `typical_spread_snorm` is blank, G10 always fails.

**20-bar limit.** If no order has been placed 20 bars after the bar at which displacement was confirmed, the setup is `ARMED`. Write G10 or G7, whichever kept it waiting.

**After G10.** If the setup passes every gate through G10, write `final_state` = `SCORE` and leave `final_gate` blank. The conviction score (§8) then decides between an order and a score-floor death; V1 accepts either, so it does not test the score.

**Still waiting at 15:30.** If the setup is still waiting when new entries stop at 15:30, the engine records no final state: leave `final_state` blank and say so in `notes`.

## 8. Score (Stage 6): not judged by hand, not validated by V1

After G10, the score must reach 60 (80 in a high-resistance environment). It adds up:
- the tier, the window type and higher-timeframe nesting;
- divergence against the dollar index, the displacement environment (efficiency, opposing higher-timeframe arrays and pools, dollar direction) and the displacement size;
- the target geometry and the cost share;
- −12 if an opposing H1+ array lies near the path.

Several of these inputs need data the gallery does not show.

**Owner decision 2026-12-23.** Label such setups `SCORE`. V1 accepts either outcome for `SCORE`, so **V1 labels do not validate the score stage**. A separate check, `scripts/score_check.py`, maps logged score inputs to points from the written table; it does not replace V1.

## 9. Events: calm test, sessions excluded

After an event's 15-minute impulse, entries stay blocked until the market is calm:
- 5 straight M1 bars, each with spread ≤ 1.5 × s_norm;
- average M1 range ≤ 1.5 × the pre-event range.

Then a re-engagement period follows in which every bar of the setup must be calm. If calm never arrives within 2 hours, the session is blocked. Two events within 90 minutes block the whole session.

This needs M1 data. **Owner decision 2026-12-23:** the 4 sessions with a Tier-1 event for the pair (S10334, S18590, S18770, S19535) are excluded from labelling and removed from the template. They remain in the gallery.

## 9b. Column checklist

| Column | Rule | Data |
|---|---|---|
| id, inst, tf, session, direction | pre-filled | — |
| expect | §2–§7: SETUP if a qualifying sweep (§4) happens in the session; otherwise NO_SETUP | bars CSV, levels |
| pool_tier, pool_label, pool_price | §3 | level table (A); context CSV (B, C) |
| sweep_bar_close_ny, sweep_extreme | §4 | bars CSV (`close_ny`, `high`/`low`, ATR, `window`) |
| disp_kind, disp_detect_bar_close_ny, leg_start_ny, leg_end_ny, d2, d3 | §5 | bars CSV |
| array_rank, array_entry, array_stop, g7 | §6 | bars CSV (ATR at detection, `atr14_H1_known`) |
| final_state, final_gate | §7 (`SCORE` if it passes G10; §8) | bars CSV (`spread_last_min`, `typical_spread_snorm`), level table, context CSV |
| notes | free text | — |

## 10. Decisions on the columns that cannot be judged by hand

| Issue | Decision (owner, 2026-12-23) |
|---|---|
| Score (§8) | New `final_state` value `SCORE` = passed every gate through G10. V1 accepts either score outcome for it, so V1 labels do not validate the score stage. |
| Event calm test (§9) | The 4 event sessions are excluded from labelling. |

## 11. Worked example (invented prices, not one of the 60)

ABCUSD, M5, session 2030-01-15, direction short. These numbers are made up to show the method.

**Given:**
- ATR(M5) 0.00080, ATR(M15) 0.00140, ATR(H1) 0.00300 throughout.
- Spread 0.00010; typical spread 0.00010.
- No events; rho fine.
- Previous-day high 1.20500. Nothing traded above 1.20507 (= 1.20500 + 0.05 × 0.00140) before 07:40, so it is not used up.
- Most recent M5 swing low before 07:45: 1.20400 (the 07:15 bar).
- At the 02:00 close, price was 1.20350. Levels below: an M15 swing low at 1.20300 (yesterday), the Asian low at 1.20210 and the previous-day low at 1.20050.

| open | close | high | low | close price | colour |
|---|---|---|---|---|---|
| 07:30 | 07:35 | 1.20480 | 1.20430 | 1.20470 | up |
| 07:35 | 07:40 | 1.20495 | 1.20455 | 1.20490 | up |
| 07:40 | 07:45 | 1.20540 | 1.20480 | 1.20510 | up |
| 07:45 | 07:50 | 1.20545 | 1.20470 | 1.20475 | down |
| 07:50 | 07:55 | 1.20480 | 1.20430 | 1.20440 | down |
| 07:55 | 08:00 | 1.20445 | 1.20380 | 1.20390 | down |

1. **Sweep.**
   - The 07:40 bar closed above 1.20500, and the 07:45 bar closed back below it, so the qualification bar is 07:45. It closes at 07:50, inside NY AM.
   - Extreme = 1.20545. Excursion = 0.00045, which is between 0.00004 and 0.00060.
   - So: Tier A `prev_day` 1.20500, sweep close 07:50, extreme 1.20545.
2. **Displacement.**
   - 07:50 bar: close 1.20440 is still above the 1.20400 swing low, and there is no CISD yet.
   - 07:55 bar:
     - **BOS:** it closes at 1.20390, below 1.20400.
     - **Leg:** 1.20545 − 1.20380 = 0.00165, which is at least 1.5 × 0.00080 = 0.00120 (D2 Y).
     - **Gap:** its high, 1.20445, is below the 07:45 low of 1.20470. That gap is 0.00025 high, at least 0.15 × 0.00080 = 0.00012, and starts at the leg-start bar (D3 Y).
     - **CISD:** the close is also below 1.20430, the lowest low of the 07:30–07:40 up-run, but BOS is reported first.
   - So: `bos`, detection close 08:00, leg 07:45 → 07:55, midpoint (1.20545 + 1.20380) / 2 = 1.204625.
3. **Arrays.**
   - E1: the gap 1.20445–1.20470, entry 1.204575. That is below the midpoint, so `chasing`, and it is skipped.
   - E2: going back from 07:45, the first up-close bar is 07:40. Entry = (1.20540 + 1.20480) / 2 = 1.20510, which is above the midpoint, so it passes.
   - Stop = max(1.20540, 1.20545) + 0.10 × 0.00080 = 1.20553. Distance 0.00043 ≤ 0.00300.
   - No inverted gap.
   - So: `E2`, 1.20510, 1.20553, `g7` = `chasing`.
4. **G8.** The DOL is the swing low at 1.20300. The next level, 1.20210, is 0.00090 away, more than 0.00060, so they do not merge. RR = (0.00210 − 0.00010) ÷ (0.00043 + 0.00010) = 3.77, which passes.
5. **G10.** 0.00010 ÷ 0.00053 = 18.9%, more than 10%, so no order. The spread never improves. At the first in-window bar 20 or more bars after confirmation, the 09:50 macro bar, the setup ends.
   - So: `ARMED`, `G10`.

The completed row:

```
EX1,ABCUSD,M5,2030-01-15,short,SETUP,A,prev_day,1.20500,2030-01-15 07:50,1.20545,bos,2030-01-15 08:00,2030-01-15 07:45,2030-01-15 07:55,Y,Y,E2,1.20510,1.20553,chasing,ARMED,G10,worked example (invented)
```
