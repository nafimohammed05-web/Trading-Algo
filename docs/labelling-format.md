# V1 hand-labelling: format

**Return file:** `data/reference/setups/labels_v1.csv` (UTF-8 CSV, one row per setup, header exactly as in `docs/labels_v1_template.csv`). Label **blind**, from the chart, before running anything; then `python scripts/v1_check.py data/reference/setups/labels_v1.csv` compares your labels with the engine and lists every difference. Each difference is triaged as an engine bug, a label error, or a spec ambiguity; V1 passes only when none remain and two runs are identical.

## Which setups
Any 20 from the labelling sample, including some where you say there is **no** setup.
- **The template.** `docs/labels_v1_template.csv` pre-fills id, instrument, tf, session and direction for **56** setups: the 60-setup sample minus the 4 below.
- **The mix.** At least 3 NO_SETUP, 3 that die at G7 (chasing), 3 that die later (G8 / G10 / stop too wide), the rest reaching the score (`SCORE`).
- **Excluded (owner decision 2026-12-23):** S10334, S18590, S18770 and S19535. Each session has a Tier-1 event for the pair between the session start and one hour after it ends. The post-event calm test (spec 7.4) needs M1 spread and range data and cannot be judged by hand, so these sessions are not labelled. They still appear in the gallery.
- **Order and pilot (owner decision 2026-12-23).** Label in the fixed random order in `docs/labelling-order.csv`, made by `scripts/make_label_order.py`.
  - The order uses seed 20261223 over the sorted template ids. No engine result was used.
  - The first 5 rows are a pilot. Save them as `data/reference/setups/labels_pilot.csv` and run `python scripts/v1_check.py data/reference/setups/labels_pilot.csv`.
  - Any file with fewer than 20 labels is reported as **"PILOT, not a V1 pass"** (exit code 3).

## Columns
| column | what to enter | notes |
|---|---|---|
| id | your label id | any unique text |
| inst, tf, session, direction | pre-filled | session = the NY date the 17:00-17:00 day ends on; direction = trade direction (`long` / `short`) |
| expect | `SETUP` or `NO_SETUP` | NO_SETUP: leave every column below blank |
| pool_tier | `A` / `B` / `C` | liquidity pool that was swept |
| pool_label | `prev_day`, `prev_week`, `london`, `asian`, `equal`, `swing_c` | engine names; `equal` = Tier-B equal highs/lows |
| pool_price | price | the pool level |
| sweep_bar_close_ny | `YYYY-MM-DD HH:MM` NY | the **closing** time of the signal-timeframe bar that closed back inside the pool (an M15 bar 06:45-07:00 closes 07:00) |
| sweep_extreme | price | highest high / lowest low of the excursion |
| disp_kind | `bos` or `cisd` | which D1 condition fired first |
| disp_detect_bar_close_ny | `YYYY-MM-DD HH:MM` NY | closing time of the bar at which D1-D3 first all held |
| leg_start_ny, leg_end_ny | `YYYY-MM-DD HH:MM` NY | open time of the first bar of the displacement leg (the sweep-extreme bar) and of its terminal-extreme bar |
| d2, d3 | `Y` / `N` | leg range >= 1.5 x ATR; at least one qualifying inefficiency in the leg. If N, the setup should stay SWEPT and expire |
| array_rank | `E1` / `E2` / `E3` / `none` | the entry array **selected** (highest priority array in the correct half) |
| array_entry, array_stop | price | resting-limit entry (array CE / OB midpoint) and structural stop, mid prices |
| g7 | `pass` / `chasing` | verdict for the highest-priority array: chasing = wrong half of the displacement range |
| final_state | `SCORE`, `ARMED` (setup died before the score) or `SWEPT` (replaced by a later sweep); blank if still waiting at 15:30 | `SCORE` = passed every gate through G10 and reached the conviction score (owner decision 2026-12-23). V1 accepts either score outcome (order placed, or score below the floor), so **V1 labels do not validate the score stage**. `PENDING` is still accepted and checked strictly, but cannot be judged by hand |
| final_gate | e.g. `G7`, `G8`, `G10`, `G6`, `stop_too_wide` | the gate that ended it, blank if SCORE. Not checked by V1 |
| notes | free text | |

## Editing in Excel
`v1_check.py` reads files saved by Excel:
- **Encodings:** UTF-8 with or without a BOM, or Windows-1252.
- **Dates:** UK `DD/MM/YYYY` or `DD/MM/YYYY HH:MM[:SS]` (seconds must be 00), as well as ISO.

Anything it cannot read safely stops the check with a message naming the row id and column: two-digit years, AM/PM, text months, impossible dates, decimal commas, or a `;`-separated file.

## Tolerances
Times must match **exactly** (to the signal-timeframe bar). Prices must agree within `--price-tol` (default 0.0002 = 2 pips on 4-decimal pairs, scaled x100 for JPY pairs); set `0` to demand exact agreement. Blank cells are not checked.

## Blind gallery (use this one)
`python scripts/make_blind_gallery.py` writes `data/reference/setups_blind/gallery_blind.html`. It holds raw market data only:
- **Charts:** candles at the signal timeframe, with an overview and two zoomed panels. Every chart shows the same reference levels (previous day/week, Asian, London highs and lows), shaded windows and Tier-1 events.
- **Level table:** exact prices of those levels, ATRs at 02:00 and the typical spread.
- **Two CSVs per setup:** every bar with NY times, mid prices, ATR, spread, typical spread, rho60 and window; plus the context timeframe.

There are no engine pool, sweep, entry or stop lines, and no tier or displacement text. **The rules for every column, in plain English, with a worked example: `docs/labelling-guide.md`.** The older `data/reference/setups/gallery.html` and `setups_to_label.csv` show the scanner's own classification and a rule-based `label_provisional`, so labelling from them is not blind; do not use them for V1.
