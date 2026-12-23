"""Blind labelling gallery for V1 (raw market data only; no engine output).

For each of the 60 template setups it writes:
  charts/<id>.png       overview of the signal timeframe (48h before the session + the session), plus two zoomed
                        panels of the trading day (02:00-09:30 and 09:30-15:30 NY) and an ATR panel.  Every chart
                        draws the SAME reference levels in the same style: previous day high/low, previous week
                        high/low, Asian high/low (19:00-02:00 NY) and London high/low (02:00-05:00 NY), each from the
                        moment it is known.  Approved/blocked windows are shaded; Tier-1 events for the pair are marked.
  data/<id>_bars.csv    every signal-timeframe bar in that span: NY open/close time, mid OHLC, colour, ATR(14) of the
                        signal TF, ATR(14, M15) and ATR(14, H1) known at the bar's open, the M1 spread and s_norm
                        ("typical spread") at the bar's last minute, rho60 vs the dollar index (USD pairs), the window.
  data/<id>_tfc.csv     the context timeframe (M15 for M5 setups, H1 for M15 setups): 300 bars before the session
                        start plus the session, for swing points and equal highs/lows.
Nothing marks which level was swept, and no sweep, displacement, array, entry, stop, gate or verdict is computed.
ATR, rho, levels and windows are computed HERE with independent code (not the engine's functions), so a V1 run still
tests the engine's own versions.  Rules for using the data: docs/labelling-guide.md.

Output (gitignored): data/reference/setups_blind/.  Usage: python scripts/make_blind_gallery.py
"""
import csv
import html as H
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.transforms  # noqa: F401
import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from fx_engine.data.snorm import lookup as snorm_lookup   # data layer (s_norm table, spec 4.4), not the engine
from fx_engine.data.store import read_verified

NY = "America/New_York"
STORE = Path("data/store")
OUT = Path("data/reference/setups_blind")
TFMIN = {"M1": 1, "M5": 5, "M15": 15, "H1": 60}
TFC = {"M5": "M15", "M15": "H1"}
USD_BASE = {"USDJPY", "USDCHF", "USDCAD"}
# Session windows (spec 7.2/7.3, NY time).  A bar is "in" a window if its LAST minute is inside [start, end).
APPROVED = [("london_open", "02:00", "05:00"), ("london_sb", "03:00", "04:00"), ("ny_am", "07:00", "09:00"),
            ("ny_sb", "08:00", "09:00"), ("macro1", "09:50", "10:10"), ("macro2", "10:50", "11:10"),
            ("pm_sb", "14:00", "15:00")]
BLOCKED = [("lull", "05:00", "07:00"), ("lunch", "12:00", "13:30"), ("final_macro", "15:15", "15:45")]
LEVEL_STYLE = {"prev_week": ("#6a4c93", "-"), "prev_day": ("#1d3557", "-"), "asian": ("#e76f51", "--"),
               "london": ("#2a9d8f", "--")}


def mins(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def wilder_atr(df, n=14):
    """Independent Wilder ATR(14) on mid prices: TR = max(H-L, |H-prevC|, |L-prevC|); first value = mean of the first
    14 TRs; then ATR = (13 x previous ATR + TR) / 14.  Value at a bar includes that bar."""
    h, l, c = df.mid_high.to_numpy(), df.mid_low.to_numpy(), df.mid_close.to_numpy()
    tr = np.empty(len(df))
    tr[0] = h[0] - l[0]
    pc = c[:-1]
    tr[1:] = np.maximum.reduce([h[1:] - l[1:], np.abs(h[1:] - pc), np.abs(l[1:] - pc)])
    out = np.full(len(df), np.nan)
    if len(df) >= n:
        out[n - 1] = tr[:n].mean()
        for i in range(n, len(df)):
            out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return pd.Series(out, index=df.index)


def known_at(series, bar_min, when):
    """Value of the last bar that had CLOSED at or before each time in ``when``."""
    s = series.copy()
    s.index = s.index + pd.Timedelta(minutes=bar_min)
    return s.reindex(s.index.union(when)).ffill().reindex(when).to_numpy()


def session_of(idx):
    """NY session date: the date of the 17:00 NY close that ends the bar's day."""
    ny = idx.tz_convert(NY)
    d = ny.normalize().tz_localize(None)
    return (d + pd.to_timedelta((ny.hour >= 17).astype(int), unit="D")).date


def week_of(idx):
    """Start (Sunday 17:00 NY) of the week containing each bar."""
    s = (idx.tz_convert(NY) - pd.Timedelta(hours=17)).tz_localize(None).normalize()
    return (s - pd.to_timedelta((s.day_of_week + 1) % 7, unit="D")).date


def window_name(t_last_ny):
    m = t_last_ny.hour * 60 + t_last_ny.minute
    blk = [n for n, a, b in BLOCKED if mins(a) <= m < mins(b)]
    if blk:
        return "blocked:" + "+".join(blk)
    if m >= mins("15:30") or m < mins("02:00"):
        return "-"
    win = [n for n, a, b in APPROVED if mins(a) <= m < mins(b)]
    return "+".join(win) if win else "-"


def fmt(x, dp):
    return "" if x is None or not np.isfinite(x) else f"{x:.{dp}f}"


cache = {}


def bars(inst, tf):
    k = (inst, tf)
    if k not in cache:
        cache[k] = read_verified(STORE / inst / tf / "bars.parquet").dropna(subset=["mid_close"])
    return cache[k]


def levels_for(inst, tf, sess):
    """Reference levels for the session: prev day / prev week H/L (known from the session start), Asian H/L (known
    02:00), London H/L (known 05:00), from closed bars of the signal timeframe."""
    b = bars(inst, tf)
    s_end = pd.Timestamp(sess).tz_localize(NY) + pd.Timedelta(hours=17)
    s_start = s_end - pd.Timedelta(hours=24)
    win = b[(b.index >= (s_start - pd.Timedelta(days=16)).tz_convert("UTC")) & (b.index < s_end.tz_convert("UTC"))]
    ss = np.asarray(session_of(win.index))
    cur = pd.Timestamp(sess).date()
    out = []
    prev = sorted({x for x in ss if x < cur})
    if prev:
        p = win[ss == prev[-1]]
        out += [("prev_day", "high", p.mid_high.max(), s_start, p.index[-1]), ("prev_day", "low", p.mid_low.min(), s_start, p.index[-1])]
    sesbars = win[ss == cur]
    wk = np.asarray(week_of(win.index))
    cw = week_of(pd.DatetimeIndex([sesbars.index[-1]]))[0] if len(sesbars) else None
    pw = sorted({x for x in wk if cw is not None and x < cw})
    if pw:
        p = win[wk == pw[-1]]
        out += [("prev_week", "high", p.mid_high.max(), s_start, p.index[-1]), ("prev_week", "low", p.mid_low.min(), s_start, p.index[-1])]
    ny = sesbars.index.tz_convert(NY)
    m = ny.hour * 60 + ny.minute
    for name, a, z, known in (("asian", "19:00", "02:00", "02:00"), ("london", "02:00", "05:00", "05:00")):
        sel = ((m >= mins(a)) | (m < mins(z))) if mins(a) > mins(z) else ((m >= mins(a)) & (m < mins(z)))
        p = sesbars[np.asarray(sel)]
        if len(p):
            t_known = pd.Timestamp(f"{sess} {known}").tz_localize(NY)
            out += [(name, "high", p.mid_high.max(), t_known, p.index[-1]), (name, "low", p.mid_low.min(), t_known, p.index[-1])]
    return out


def main():
    (OUT / "charts").mkdir(parents=True, exist_ok=True)
    (OUT / "data").mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open("docs/labels_v1_template.csv", encoding="utf-8")))
    only = set(sys.argv[1:])
    if only:
        rows = [r for r in rows if r["id"] in only]
    from fx_engine.engine.events import load_events_csv, pair_events   # calendar loader only
    events = load_events_csv("data/events/tier1_events.csv")
    dxy_m1 = read_verified(STORE / "DXY" / "M1" / "bars.parquet")["mid_close"]
    snorm_tab, m1_cache = {}, {}
    page = ["<!doctype html><meta charset=utf-8><title>V1 labelling (blind)</title><style>body{font:14px system-ui;margin:20px;max-width:1500px}"
            "section{margin:0 0 40px;border-top:2px solid #ccc;padding-top:10px}img{max-width:100%}table{border-collapse:collapse;font-size:13px}"
            "td,th{border:1px solid #ccc;padding:2px 8px;text-align:right}</style><h1>V1 labelling (blind)</h1>",
            "<p>Raw market data only. Rules, column guide and a worked example: <code>docs/labelling-guide.md</code>. "
            "Each setup has a chart, a level table and two CSV files with every bar (exact times, mid prices, ATR, spread). "
            "Every chart shows the same reference levels; none is marked as swept. Fill <code>docs/labels_v1_template.csv</code> "
            "(keep 20 rows) and save as <code>data/reference/setups/labels_v1.csv</code>.</p>"]
    for r in rows:
        inst, tf, sess, sid = r["inst"], r["tf"], r["session"], r["id"]
        dp = 3 if inst.endswith("JPY") or inst == "XAUUSD" else 5
        dpx = dp + 1
        bm = TFMIN[tf]
        s_end = pd.Timestamp(sess).tz_localize(NY) + pd.Timedelta(hours=17)
        s_start = s_end - pd.Timedelta(hours=24)
        t0 = pd.Timestamp(sess, tz="UTC") - pd.Timedelta(days=1)          # same history start as the V1 replay
        b = bars(inst, tf)
        hist = b[(b.index >= t0 - pd.Timedelta(days=21)) & (b.index < s_end.tz_convert("UTC"))]
        atr_s = wilder_atr(hist)
        m15 = bars(inst, "M15")
        m15 = m15[(m15.index >= t0 - pd.Timedelta(days=21)) & (m15.index < s_end.tz_convert("UTC"))]
        h1 = bars(inst, "H1")
        h1 = h1[(h1.index >= t0 - pd.Timedelta(days=60)) & (h1.index < s_end.tz_convert("UTC"))]
        show = hist[hist.index >= (s_start - pd.Timedelta(hours=48)).tz_convert("UTC")]
        idx = show.index
        a15 = known_at(wilder_atr(m15), 15, idx)
        ah1 = known_at(wilder_atr(h1), 60, idx)
        t_last = idx + pd.Timedelta(minutes=bm - 1)
        if inst not in m1_cache:
            m1_cache[inst] = bars(inst, "M1")["spread"]
            snorm_tab[inst] = read_verified(STORE / inst / "snorm.parquet")
        sp = m1_cache[inst].reindex(m1_cache[inst].index.union(t_last)).ffill().reindex(t_last).to_numpy()
        sn = snorm_lookup(snorm_tab[inst], t_last).to_numpy()
        # rho60: Pearson correlation of the last 60 bar-to-bar log returns, pair mid close vs dollar-index close
        rho = np.full(len(idx), np.nan)
        if inst != "GBPJPY":
            dx = dxy_m1[(dxy_m1.index >= hist.index[0]) & (dxy_m1.index < s_end.tz_convert("UTC"))]
            dx_tf = dx.groupby(dx.index.floor(f"{bm}min")).last()
            pc = hist.mid_close
            pos0 = hist.index.get_indexer(idx)
            for k, i in enumerate(pos0):
                if i < 61:
                    continue
                loc = pc.iloc[i - 80: i + 1]
                j = pd.concat([np.log(loc).diff(), np.log(dx_tf.reindex(loc.index)).diff()], axis=1).dropna()
                if len(j) >= 60:
                    rho[k] = float(np.corrcoef(j.iloc[-60:, 0], j.iloc[-60:, 1])[0, 1])
        ny_o = idx.tz_convert(NY)
        ny_c = (idx + pd.Timedelta(minutes=bm)).tz_convert(NY)
        wins = [window_name(t) for t in t_last.tz_convert(NY)]
        with open(OUT / "data" / f"{sid}_bars.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["open_ny", "close_ny", "open", "high", "low", "close", "colour", f"atr14_{tf}", "atr14_M15_known",
                        "atr14_H1_known", "spread_last_min", "typical_spread_snorm", "rho60_vs_dxy", "window"])
            for k, (t, x) in enumerate(show.iterrows()):
                col = "up" if x.mid_close > x.mid_open else "down" if x.mid_close < x.mid_open else "doji"
                w.writerow([ny_o[k].strftime("%Y-%m-%d %H:%M"), ny_c[k].strftime("%Y-%m-%d %H:%M"),
                            fmt(x.mid_open, dpx), fmt(x.mid_high, dpx), fmt(x.mid_low, dpx), fmt(x.mid_close, dpx), col,
                            fmt(atr_s.iloc[hist.index.get_loc(t)], dpx), fmt(a15[k], dpx), fmt(ah1[k], dpx),
                            fmt(sp[k], dpx), fmt(sn[k], dpx), fmt(rho[k], 3), wins[k]])
        tfc = TFC[tf]
        cb = bars(inst, tfc)
        cmin = TFMIN[tfc]
        before = cb[cb.index < s_start.tz_convert("UTC")].iloc[-300:]
        during = cb[(cb.index >= s_start.tz_convert("UTC")) & (cb.index < s_end.tz_convert("UTC"))]
        cc = pd.concat([before, during])
        with open(OUT / "data" / f"{sid}_tfc.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["open_ny", "close_ny", "open", "high", "low", "close", "colour"])
            for t, x in cc.iterrows():
                col = "up" if x.mid_close > x.mid_open else "down" if x.mid_close < x.mid_open else "doji"
                w.writerow([t.tz_convert(NY).strftime("%Y-%m-%d %H:%M"), (t + pd.Timedelta(minutes=cmin)).tz_convert(NY).strftime("%Y-%m-%d %H:%M"),
                            fmt(x.mid_open, dpx), fmt(x.mid_high, dpx), fmt(x.mid_low, dpx), fmt(x.mid_close, dpx), col])
        lv = levels_for(inst, tf, sess)
        evs = [e for e in pair_events(inst, events) if s_start - pd.Timedelta(hours=2) <= e.ts_utc < s_end]

        # ---------------- chart ----------------
        fig = plt.figure(figsize=(16, 15), dpi=90)
        gs = fig.add_gridspec(4, 1, height_ratios=[3, 0.8, 3, 3])
        ax0, axa, ax1, ax2 = (fig.add_subplot(gs[k]) for k in range(4))
        x_of = {t: k for k, t in enumerate(idx)}

        def candles(ax, sub):
            for t, x in sub.iterrows():
                k = x_of[t]
                col = "#2a9d8f" if x.mid_close >= x.mid_open else "#d1495b"
                ax.vlines(k, x.mid_low, x.mid_high, color=col, lw=0.8)
                ax.add_patch(plt.Rectangle((k - 0.35, min(x.mid_open, x.mid_close)), 0.7,
                                           max(abs(x.mid_close - x.mid_open), 1e-9), color=col))

        def decorate(ax, sub, tick_every_min):
            ks = [x_of[t] for t in sub.index]
            lo_k, hi_k = min(ks), max(ks)
            ylo, yhi = sub.mid_low.min(), sub.mid_high.max()
            for k in range(lo_k, hi_k + 1):                       # window shading
                wn = wins[k]
                if wn.startswith("blocked"):
                    ax.axvspan(k - 0.5, k + 0.5, color="#bbbbbb", alpha=0.25, lw=0)
                elif wn != "-":
                    ax.axvspan(k - 0.5, k + 0.5, color="#90be6d", alpha=0.15, lw=0)
            pad = (yhi - ylo) * 0.05
            above, below = [], []
            for name, side, price, t_known, _ in lv:              # identical reference levels on every chart
                c, ls = LEVEL_STYLE[name]
                kk = [k for k in ks if ny_c[k] > t_known]
                if not kk:
                    continue
                txt = f"{name} {side} {price:.{dp}f}"
                if price > yhi + pad:                             # off-chart levels are listed at the edge
                    above.append((txt, c))
                elif price < ylo - pad:
                    below.append((txt, c))
                else:
                    ax.hlines(price, kk[0] - 0.5, hi_k + 0.5, color=c, ls=ls, lw=1.0)
                    ax.text(1.005, price, txt, color=c, fontsize=7, va="center",
                            transform=matplotlib.transforms.blended_transform_factory(ax.transAxes, ax.transData))
            for j, (txt, c) in enumerate(above):
                ax.text(1.005, 1.0 + 0.07 * (len(above) - j), "above chart: " + txt, color=c, fontsize=7, ha="left", va="bottom", transform=ax.transAxes)
            for j, (txt, c) in enumerate(below):
                ax.text(1.005, -0.07 * (j + 1), "below chart: " + txt, color=c, fontsize=7, ha="left", va="top", transform=ax.transAxes)
            for k in ks:                                          # 02:00 and 17:00 NY lines
                if ny_o[k].minute == 0 and ny_o[k].hour in (2, 17):
                    ax.axvline(k - 0.5, color="#777", lw=0.7, ls=":")
            for e in evs:                                         # Tier-1 events for the pair
                te = e.ts_utc.tz_convert(NY)
                kk = [k for k in ks if ny_o[k] <= te < ny_c[k]]
                if kk:
                    ax.axvline(kk[0], color="#c1121f", lw=1.0)
                    ax.text(kk[0], yhi, f" {e.currency} {e.name} {te:%H:%M}", color="#c1121f", fontsize=7, va="top", clip_on=True)
            tk = [k for k in ks if (ny_o[k].hour * 60 + ny_o[k].minute) % tick_every_min == 0]
            ax.set_xticks(tk)
            ax.set_xticklabels([ny_o[k].strftime("%a %d %H:%M") for k in tk], rotation=60, fontsize=7)
            ax.set_xlim(lo_k - 1, hi_k + 2)
            ax.set_ylim(ylo - pad, yhi + pad)
            ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter(f"%.{dp}f"))
            ax.tick_params(axis="y", labelsize=7)
            ax.grid(True, color="#ddd", lw=0.4)

        candles(ax0, show)
        decorate(ax0, show, 240)
        ax0.set_title(f"{sid}  {inst} {tf}  session {sess}  direction {r['direction']}   (overview: 48h before the session + the session; times NY = bar OPEN)", fontsize=10)
        ks_all = list(range(len(idx)))
        axa.plot(ks_all, [atr_s.iloc[hist.index.get_loc(t)] for t in idx], color="#444", lw=0.8)
        axa.set_xlim(-1, len(idx) + 1)
        axa.set_ylabel(f"ATR14 {tf}", fontsize=7)
        axa.tick_params(labelsize=7)
        axa.set_xticks([])
        axa.grid(True, color="#ddd", lw=0.4)
        for ax, (a, z) in ((ax1, ("02:00", "09:30")), (ax2, ("09:30", "15:30"))):
            lo_t = pd.Timestamp(f"{sess} {a}").tz_localize(NY)
            hi_t = pd.Timestamp(f"{sess} {z}").tz_localize(NY)
            sub = show[(ny_o >= lo_t) & (ny_o < hi_t)]
            if len(sub) == 0:
                ax.set_visible(False)
                continue
            candles(ax, sub)
            decorate(ax, sub, 30 if tf == "M5" else 60)
            ax.set_title(f"zoom {a}-{z} NY (bar open times)", fontsize=9)
        fig.subplots_adjust(left=0.05, right=0.85, top=0.96, bottom=0.06, hspace=0.45)
        fig.savefig(OUT / "charts" / f"{sid}.png")
        plt.close(fig)

        # ---------------- page section ----------------
        d02 = pd.Timestamp(f"{sess} 02:00").tz_localize(NY)
        d1530 = pd.Timestamp(f"{sess} 15:30").tz_localize(NY)
        sn_day = [sn[k] for k in range(len(idx)) if np.isfinite(sn[k]) and d02 <= ny_o[k] < d1530]
        typ = np.median(sn_day) if sn_day else float("nan")
        k02 = [k for k in range(len(idx)) if ny_o[k] >= pd.Timestamp(f"{sess} 02:00").tz_localize(NY)]
        k02 = k02[0] if k02 else None
        sec = [f"<section id='{sid}'><h2>{sid} &nbsp; {inst} {tf} &nbsp; session {sess} &nbsp; {r['direction']}</h2>",
               f"<img src='charts/{sid}.png'>",
               "<table><tr><th>level</th><th>side</th><th>price (mid)</th><th>known from (NY)</th><th>last bar of its period opens (NY)</th></tr>"]
        for name, side, price, t_known, last_bar in lv:
            sec.append(f"<tr><td>{name}</td><td>{side}</td><td>{price:.{dpx}f}</td><td>{t_known.tz_convert(NY):%Y-%m-%d %H:%M}</td>"
                       f"<td>{last_bar.tz_convert(NY):%Y-%m-%d %H:%M}</td></tr>")
        sec.append("</table>")
        if k02 is not None:
            sec.append(f"<p>At 02:00 NY: ATR14 {tf} {fmt(atr_s.iloc[hist.index.get_loc(idx[k02])], dpx)}, ATR14 M15 {fmt(a15[k02], dpx)}, "
                       f"ATR14 H1 {fmt(ah1[k02], dpx)}. Typical spread (median s_norm 02:00-15:30): {fmt(typ, dpx)}"
                       f"{' (blank: not enough spread history, so the cost gate cannot pass)' if not np.isfinite(typ) else ''}.</p>")
        sec.append("<p>Tier-1 events for this pair: " + (", ".join(H.escape(f"{e.currency} {e.name} {e.ts_utc.tz_convert(NY):%Y-%m-%d %H:%M} NY") for e in evs) or "none") + ".</p>")
        sec.append(f"<p>Data: <a href='data/{sid}_bars.csv'>{sid}_bars.csv</a> ({tf}, {len(show)} bars) &middot; "
                   f"<a href='data/{sid}_tfc.csv'>{sid}_tfc.csv</a> ({tfc}, {len(cc)} bars)</p></section>")
        page += sec
    if only:                      # partial run: charts/CSVs refreshed, page left as it was
        print("refreshed", len(rows), "setups; gallery page not rewritten")
        return
    (OUT / "gallery_blind.html").write_text("\n".join(page), encoding="utf-8")
    print("wrote", OUT / "gallery_blind.html", len(rows), "setups")


if __name__ == "__main__":
    main()
