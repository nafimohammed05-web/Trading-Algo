# V1 hand-labelling: format

**Return file:** `data/reference/setups/labels_v1.csv` (UTF-8 CSV, one row per setup, header exactly as in `docs/labels_v1_template.csv`). Label **blind**, from the chart, before running anything; then `python scripts/v1_check.py data/reference/setups/labels_v1.csv` compares your labels with the engine and lists every difference. Each difference is triaged as an engine bug, a label error, or a spec ambiguity; V1 passes only when none remain and two runs are identical.

## Which setups
Any 20 from the 60-setup sample (`data/reference/setups/setups_to_label.csv`), including some where you say there is **no** setup. The template pre-fills id, instrument, tf, session and direction for all 60: keep 20 rows, delete the rest. Mix: at least 3 NO_SETUP, 3 that die at G7 (chasing), 3 that die later (G8 / G10 / stop too wide), the rest valid orders.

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
| final_state | `PENDING`, `ARMED` (setup died) or `SWEPT` (replaced by a later sweep) | state the setup ended in; `PENDING` = an order would be placed |
| final_gate | e.g. `G7`, `G8`, `G10`, `G6`, `stop_too_wide` | the gate that ended it, blank if PENDING |
| notes | free text | |

## Tolerances
Times must match **exactly** (to the signal-timeframe bar). Prices must agree within `--price-tol` (default 0.0002 = 2 pips on 4-decimal pairs, scaled x100 for JPY pairs); set `0` to demand exact agreement. Blank cells are not checked.

## Blind gallery (use this one)
`python scripts/make_blind_gallery.py` writes `data/reference/setups_blind/gallery_blind.html`. It holds raw market data only:
- **Charts:** candles at the signal timeframe, with an overview and two zoomed panels. Every chart shows the same reference levels (previous day/week, Asian, London highs and lows), shaded windows and Tier-1 events.
- **Level table:** exact prices of those levels, ATRs at 02:00 and the typical spread.
- **Two CSVs per setup:** every bar with NY times, mid prices, ATR, spread, typical spread, rho60 and window; plus the context timeframe.

There are no engine pool, sweep, entry or stop lines, and no tier or displacement text. **The rules for every column, in plain English, with a worked example: `docs/labelling-guide.md`.** The older `data/reference/setups/gallery.html` and `setups_to_label.csv` show the scanner's own classification and a rule-based `label_provisional`, so labelling from them is not blind; do not use them for V1.
