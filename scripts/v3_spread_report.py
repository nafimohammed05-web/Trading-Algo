"""Strategy v3 draft (docs/strategy-v3.md): GBPJPY spread report and stop-room check, YEARS 1-3 ONLY.

Measurement only. No entries, no exits, no P&L, no outcomes. Reads raw OANDA M1/M5/H1 bid/ask from data/store/GBPJPY.
Years 1-3 = sessions before 2024-12-15 (NY date), the split used for v2.0. Years 4-5 are never read.

Outputs (stdout; saved by the caller to docs/v3-spread-report-y13.txt):
  1. M1 spread (ask_close - bid_close, pips) by NY hour and by NY weekday: median, p75, p90.
  2. Minimum stop for the 15% cost limit: c = spread / (stop + spread) <= 0.15  ->  stop >= spread * (1/0.15 - 1).
     (Same R convention as v2.0 G10: R from literal bid/ask prices, so the spread sits inside R.)
  3. Stop-room check against max stop 1.0 x ATR(14, H1), using a PROXY stop (no setup detection):
     at each M5 close inside an approved window, long side: stop ref = the lower of the last confirmed M5 swing low (k=2)
     and the lowest M5 low of the last 12 bars (stand-in for the sweep extreme); stop = close - ref + 0.25 x ATR(14, M5).
     Short side mirrored. Pooled long + short. This is a proxy for "beyond the sweep extreme or last 5m swing,
     whichever is further, plus 0.25 ATR(M5)", not the rule itself.
"""
import numpy as np
import pandas as pd

INST, PIP, SPLIT = "GBPJPY", 0.01, pd.Timestamp("2024-12-15").date()
GATE = 0.15
K_MIN = 1 / GATE - 1  # stop >= K_MIN x spread
WINDOWS = [("02:00", "05:00"), ("07:00", "09:00"), ("09:50", "10:10"), ("10:50", "11:10"), ("14:00", "15:00")]


def load(tf):
    d = pd.read_parquet(f"data/store/{INST}/{tf}/bars.parquet")
    d.index = d.index.tz_convert("America/New_York")
    return d


def session_date(idx):
    # trading session = NY date of the 17:00 close that ends it
    return (idx + pd.Timedelta(hours=7)).date


def y13(d):
    return d[np.array(session_date(d.index)) < SPLIT]


def atr(d, n=14):
    pc = d.mid_close.shift()
    tr = pd.concat([d.mid_high - d.mid_low, (d.mid_high - pc).abs(), (d.mid_low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def q(s):
    return f"{s.median():5.2f} {s.quantile(.75):5.2f} {s.quantile(.90):5.2f}"


def in_window(last_minute):
    hm = last_minute.strftime("%H:%M")
    m = np.zeros(len(hm), bool)
    for a, b in WINDOWS:
        m |= (hm >= a) & (hm < b)
    return m


def main():
    m1 = y13(load("M1"))
    sp = m1.spread / PIP
    print(f"GBPJPY years 1-3: {m1.index[0]:%Y-%m-%d} to {m1.index[-1]:%Y-%m-%d} NY, {len(m1):,} M1 bars. Spread in pips (0.01).")
    print(f"Cost limit {GATE:.0%}: minimum stop = {K_MIN:.2f} x spread (stop distance before spread).\n")

    print("1. By NY hour (all weekdays)            min stop at 15%")
    print("hour   n_bars  med   p75   p90         at med  at p90")
    for h, s in sp.groupby(m1.index.hour):
        print(f"{h:02d}:00 {len(s):7d}  {q(s)}       {K_MIN*s.median():5.1f}  {K_MIN*s.quantile(.9):5.1f}")

    print("\n2. By NY weekday, 02:00-15:30 NY only (the entry day)")
    day = m1[(m1.index.strftime("%H:%M") >= "02:00") & (m1.index.strftime("%H:%M") < "15:30")]
    sd = day.spread / PIP
    print("day   n_bars  med   p75   p90         at med  at p90")
    for wd, s in sd.groupby(day.index.day_of_week):
        print(f"{'MonTueWedThuFriSatSun'[3*wd:3*wd+3]}  {len(s):7d}  {q(s)}       {K_MIN*s.median():5.1f}  {K_MIN*s.quantile(.9):5.1f}")

    print("\n3. Median spread, NY hour x weekday (pips), 00:00-16:59")
    t = sp[m1.index.hour < 17].groupby([m1.index.hour[m1.index.hour < 17], m1.index.day_of_week[m1.index.hour < 17]]).median().unstack()
    t.columns = [["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][c] for c in t.columns]
    print(t.round(2).to_string())

    # ---- stop-room proxy ----
    m5, h1 = y13(load("M5")), load("H1")
    a5 = atr(m5)
    ah1 = atr(h1)
    ah1.index = ah1.index + pd.Timedelta(hours=1)  # known at the H1 bar's close
    lo, hi = m5.mid_low.values, m5.mid_high.values
    n = len(m5)
    sl = np.full(n, np.nan)
    sh = np.full(n, np.nan)
    for i in range(2, n - 2):  # swing at i confirmed at close of bar i+2
        if lo[i] < lo[i-1] and lo[i] < lo[i-2] and lo[i] < lo[i+1] and lo[i] < lo[i+2]:
            sl[i + 2] = lo[i]
        if hi[i] > hi[i-1] and hi[i] > hi[i-2] and hi[i] > hi[i+1] and hi[i] > hi[i+2]:
            sh[i + 2] = hi[i]
    last_sl = pd.Series(sl, m5.index).ffill()
    last_sh = pd.Series(sh, m5.index).ffill()
    low12 = m5.mid_low.rolling(12).min()
    high12 = m5.mid_high.rolling(12).max()
    close_t = m5.index + pd.Timedelta(minutes=5)
    ah1_now = ah1.reindex(close_t, method="ffill").values
    win = in_window(m5.index + pd.Timedelta(minutes=4))
    c = m5.mid_close.values
    buf = 0.25 * a5.values
    long_stop = c - np.minimum(last_sl.values, low12.values) + buf
    short_stop = np.maximum(last_sh.values, high12.values) - c + buf
    long_swing_only = c - last_sl.values + buf
    ok = win & ~np.isnan(ah1_now) & ~np.isnan(long_stop) & ~np.isnan(short_stop)
    ratio = np.concatenate([long_stop[ok], short_stop[ok]]) / np.concatenate([ah1_now[ok], ah1_now[ok]])
    pips = np.concatenate([long_stop[ok], short_stop[ok]]) / PIP
    ah1p = ah1_now[ok] / PIP
    print(f"\n4. Stop-room check (PROXY, see docstring): {ok.sum():,} M5 closes in approved windows x 2 sides")
    print(f"   ATR(14,H1) in windows, pips: median {np.median(ah1p):.1f}, p10 {np.quantile(ah1p,.1):.1f}, p90 {np.quantile(ah1p,.9):.1f}")
    print(f"   ATR(14,M5) in windows, pips: median {np.median(a5.values[ok])/PIP:.1f}")
    print(f"   proxy stop, pips: median {np.median(pips):.1f}, p75 {np.quantile(pips,.75):.1f}, p90 {np.quantile(pips,.9):.1f}, p95 {np.quantile(pips,.95):.1f}")
    print("   proxy stop / ATR(H1): " + ", ".join(f"p{int(p*100)} {np.quantile(ratio,p):.2f}" for p in (.25, .5, .75, .9, .95)))
    for cap in (0.6, 1.0, 1.25, 1.5, 2.0):
        print(f"   share of proxy stops wider than {cap:.2f} x ATR(H1): {np.mean(ratio > cap):6.1%}")
    ls = long_swing_only[ok] / ah1_now[ok]
    ls = ls[ls > 0]
    print(f"   swing-only part (last M5 swing + buffer, longs, swing below price): median {np.median(ls):.2f}, p90 {np.quantile(ls,.9):.2f} x ATR(H1)")
    # minimum stop vs proxy: how often the proxy already clears the 15% minimum at the bar's spread
    sp5 = m5.spread.values[ok] / PIP
    clear = np.concatenate([long_stop[ok], short_stop[ok]]) / PIP >= K_MIN * np.concatenate([sp5, sp5])
    print(f"   share of proxy stops that clear the 15% minimum at the M5 bar's closing spread: {clear.mean():.1%}")


if __name__ == "__main__":
    main()
