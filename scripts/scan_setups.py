"""Scan the store for sweep -> displacement candidates (M2 exit: 20 hand-labelled setups, §17.3).

    python scripts/scan_setups.py scan  --store data/store --out data/reference/setups [--inst EURUSD ...]
    python scripts/scan_setups.py pick  --out data/reference/setups --n 60 --seed 7   # sample + charts + gallery

The scan is bias-AGNOSTIC (bias is M3): each sweep is tagged with the trade direction it would imply.  Everything is
causal: pools only from closed bars, sweeps only in approved windows (S6), Tier B/C pools from TF_c swings.
Output rows are CANDIDATES for human labelling, not trades.
"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fx_engine.config.params import EngineConfig                       # noqa: E402
from fx_engine.data.store import read_verified                         # noqa: E402
from fx_engine.data.timeutil import session_end_date, to_ny            # noqa: E402
from fx_engine.engine import primitives as P                           # noqa: E402
from fx_engine.engine import stages as S                               # noqa: E402
from fx_engine.engine.session import APPROVED, SessionClock            # noqa: E402

INSTRUMENTS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD", "XAUUSD"]
TF_S = {"EURUSD": "M5", "GBPUSD": "M5"}          # §4.2 / App. A: M5 for EURUSD+GBPUSD, M15 otherwise
TF_C = {"M5": "M15", "M15": "H1"}
TF_MIN = {"M5": 5, "M15": 15, "H1": 60}
CFG = EngineConfig()


def _load(store, inst, tf):
    return read_verified(Path(store) / inst / tf / "bars.parquet")


def _known_at(series: pd.Series, bar_min: int, target: pd.DatetimeIndex) -> np.ndarray:
    """Value of ``series`` (indexed by bar START) for the last bar CLOSED at/before each target bar start."""
    closed = series.copy()
    closed.index = closed.index + pd.Timedelta(minutes=bar_min)          # time the value becomes known
    return closed.reindex(closed.index.union(target)).ffill().reindex(target).to_numpy()


def scan_instrument(args) -> pd.DataFrame:
    inst, store = args
    tfs = TF_S.get(inst, "M15")
    tfc = TF_C[tfs]
    bars = _load(store, inst, tfs).dropna(subset=["mid_close"])
    barc = _load(store, inst, tfc).dropna(subset=["mid_close"])
    m15 = bars if tfs == "M15" else _load(store, inst, "M15").dropna(subset=["mid_close"])
    h1 = _load(store, inst, "H1").dropna(subset=["mid_close"])
    atr_s = P.atr(bars, CFG.atr_period)
    atr_c = P.atr(barc, CFG.atr_period)
    atr15_at = _known_at(P.atr(m15, CFG.atr_period), 15, bars.index)
    atrh1_at = _known_at(P.atr(h1, CFG.atr_period), 60, bars.index)
    clock = SessionClock(CFG)
    g3 = clock.g3_mask(bars.index)
    win_by = {n: clock.in_window(bars.index, n) for n in APPROVED}
    sess = np.asarray(session_end_date(bars.index))
    ny = to_ny(bars.index)
    ny_min = np.asarray(ny.hour * 60 + ny.minute)
    swc_all = P.swings(barc, CFG.swing_fractal_k)
    c_close_i8 = (barc.index + pd.Timedelta(minutes=TF_MIN[tfc])).asi8
    s_idx_i8 = bars.index.asi8
    sw_close = c_close_i8[swc_all["confirm_pos"].to_numpy()] if len(swc_all) else np.array([], dtype="int64")
    sw_fp = np.searchsorted(s_idx_i8, sw_close, "left") - 1          # last TF_s bar closed when the swing is confirmed
    sw_kind = swc_all["kind"].to_numpy() if len(swc_all) else np.array([])
    sw_price = swc_all["price"].to_numpy() if len(swc_all) else np.array([])
    per_day = 24 * 60 // TF_MIN[tfs]
    rows: list[dict] = []
    sessions = pd.unique(sess)
    for D in sessions[12:]:
        sel = np.flatnonzero(sess == D)
        s0, s1 = sel[0], sel[-1]
        c0 = max(0, s0 - 8 * per_day)
        df = bars.iloc[c0: s1 + 1]
        atr = atr_s.iloc[c0: s1 + 1]
        off = c0
        n = len(df)
        # as-of position for Tier-A construction: last bar of this calendar date before 05:00 NY
        sd = pd.Timestamp(D)
        early = np.flatnonzero((sess[c0: s1 + 1] == D) & (ny[c0: s1 + 1].normalize().tz_localize(None) == sd) & (ny_min[c0: s1 + 1] < 300))
        asof = int(early[-1]) if len(early) else n - 1
        try:
            pools = P.session_pools(df, asof) + P.prev_session_pools(df, asof) + P.prev_week_pools(df, asof)
        except Exception:                      # incomplete data day
            continue
        # swing pools from TF_c: knowable once the confirming TF_c bar has closed (within ~2 days before the session end)
        for k in np.flatnonzero((sw_fp >= max(c0, s0 - 2 * per_day)) & (sw_fp <= s1)):
            pools.append(P.Pool("C", str(sw_kind[k]), float(sw_price[k]), int(sw_fp[k]) - c0, "swing_c"))
        if not pools:
            continue
        L = np.array([p.price for p in pools])
        is_high = np.array([p.side == "high" for p in pools])
        formed = np.array([p.formed_pos for p in pools])
        h, l, c = (df[f"mid_{x}"].to_numpy() for x in ("high", "low", "close"))
        rmax = pd.Series(h).rolling(CFG.n_sweep + 1, min_periods=1).max().to_numpy()
        rmin = pd.Series(l).rolling(CFG.n_sweep + 1, min_periods=1).min().to_numpy()
        cand_i = [i for i in range(s0 - c0, n) if g3[off + i]]
        b_cache: dict[int, list] = {}
        found: dict[tuple, S.Sweep] = {}
        for i in cand_i:
            hit_hi = is_high & (c[i] < L) & (rmax[i] > L) & (formed < i)
            hit_lo = (~is_high) & (c[i] > L) & (rmin[i] < L) & (formed < i)
            for pj in np.flatnonzero(hit_hi | hit_lo):
                pool = pools[pj]
                if pool.tier == "C":                     # swing level: B if part of an equal cluster as of now
                    t_close = s_idx_i8[off + i] + TF_MIN[tfs] * 60 * 10**9
                    ac = int(np.searchsorted(c_close_i8, t_close, "right")) - 1
                    if ac not in b_cache:
                        base = max(0, ac - 300)
                        sw_here = swc_all[(swc_all["confirm_pos"] <= ac) & (swc_all["pos"] >= base)].copy()
                        sw_here[["pos", "confirm_pos"]] -= base
                        b_cache[ac] = P.tier_b_equal_levels(barc.iloc[base: ac + 1], sw_here, float(atr15_at[off + i]), ac - base,
                                                            CFG.req_eq_tol) if np.isfinite(atr15_at[off + i]) else []
                    if any(b.side == pool.side and any(abs(x - pool.price) < 1e-9 for x in b.members) for b in b_cache[ac]):
                        pool = P.Pool("B", pool.side, pool.price, pool.formed_pos, "equal")
                bias = "short" if pool.side == "high" else "long"
                sw = S.detect_sweeps(df, atr, [pool], bias, i, float(atr15_at[off + i]), CFG, True)
                for s in sw:
                    found[(i, s.direction)] = max([s, found.get((i, s.direction), s)], key=lambda x: (S.TIER_RANK[x.tier], x.excursion))
        for (i, direction), sw in found.items():
            w0 = max(0, i - 200)                       # local window keeps swing/gap scans small
            dfd = df.iloc[w0: min(sw.expiry_pos, n - 1) + 1]
            atr_d = atr.iloc[w0: w0 + len(dfd)]
            swl = replace(sw, start_pos=sw.start_pos - w0, pos=sw.pos - w0, extreme_pos=sw.extreme_pos - w0,
                          expiry_pos=sw.expiry_pos - w0)
            dsp = S.detect_displacement(dfd, atr_d, swl, CFG)
            row = dict(
                instrument=inst, tf=tfs, date=str(ny[off + i].date()), sweep_time_ny=str(ny[off + i]),
                sweep_time_utc=str(df.index[i]),
                session_window="+".join(w for w in APPROVED if win_by[w][off + i]),
                direction=direction, pool_tier=sw.tier, pool_kind=sw.pool.label, pool_level=sw.pool.price,
                sweep_extreme=sw.extreme, excursion_atr=round(sw.excursion / float(atr.iloc[i]), 3),
                bars_to_body_close=sw.pos - sw.start_pos,
                displacement_found=dsp is not None, displacement_direction=direction if dsp else "",
                d1="", displacement_atr_multiple=np.nan, e_d=np.nan, inefficiency_found=False,
                entry_array_type="none", entry=np.nan, stop=np.nan, g7_pass=False, stop_ok=False, reject_reason="",
                detect_time_utc="",
            )
            if dsp is not None:
                leg = abs(dsp.sweep_extreme - dsp.terminal_extreme)
                row.update(d1=dsp.d1, displacement_atr_multiple=round(leg / float(atr_d.iloc[dsp.detect_pos]), 3),
                           e_d=round(S.efficiency(dfd, dsp.a, dsp.b), 3), inefficiency_found=len(dsp.gaps) > 0,
                           detect_time_utc=str(dfd.index[dsp.detect_pos]))
                arrs = S.candidate_arrays(dfd, atr_d, dsp, swl, CFG)
                ah1 = float(atrh1_at[off + w0 + dsp.detect_pos])
                sel_a, why, skipped = S.select_entry(arrs, dsp, ah1, CFG) if np.isfinite(ah1) else (None, "no_h1_atr", [])
                if arrs:
                    first = arrs[0]
                    row["g7_pass"] = sel_a is not None or why == "stop_too_wide"
                    if sel_a is not None:
                        row.update(entry_array_type=sel_a.rank, entry=sel_a.entry, stop=sel_a.stop, stop_ok=True)
                    elif why == "stop_too_wide":
                        row.update(entry_array_type="none", reject_reason="stop_too_wide")
                    else:
                        row.update(reject_reason=why + ("; " + ",".join(f"{a}:{b}" for a, b in skipped) if skipped else ""))
                else:
                    row["reject_reason"] = "no_array"
            else:
                row["reject_reason"] = "no_displacement"
            row["ctx_start_utc"] = str(df.index[max(0, i - 60)])
            row["ctx_end_utc"] = str(df.index[min(n - 1, (w0 + dsp.detect_pos if dsp else i) + 20)])
            rows.append(row)
    return pd.DataFrame(rows)


def cmd_scan(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    insts = a.inst or INSTRUMENTS
    with ProcessPoolExecutor(max_workers=min(len(insts), 8)) as ex:
        frames = list(ex.map(scan_instrument, [(i, a.store) for i in insts]))
    df = pd.concat([f for f in frames if len(f)], ignore_index=True)
    df.insert(0, "id", [f"S{n:05d}" for n in range(len(df))])
    df.to_csv(out / "candidates_all.csv", index=False)
    print(len(df), "candidates;", int(df.displacement_found.sum()), "with displacement;",
          int((df.entry_array_type != "none").sum()), "with an admissible entry array")
    print(df.groupby("instrument").size().to_string())


# ------------------------------------------------------------------ pick + charts ----------
def _chart(row, store, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    bars = _load(store, row.instrument, row.tf)
    a, b = pd.Timestamp(row.ctx_start_utc), pd.Timestamp(row.ctx_end_utc)
    d = bars[(bars.index >= a) & (bars.index <= b)]
    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=90)
    for k, (t, r) in enumerate(d.iterrows()):
        up = r.mid_close >= r.mid_open
        col = "#2a9d8f" if up else "#d1495b"
        ax.vlines(k, r.mid_low, r.mid_high, color=col, lw=0.8)
        ax.add_patch(plt.Rectangle((k - 0.35, min(r.mid_open, r.mid_close)), 0.7, max(abs(r.mid_close - r.mid_open), 1e-9), color=col))
    ts = d.index
    sk = int(np.searchsorted(ts, pd.Timestamp(row.sweep_time_utc)))
    ax.axhline(row.pool_level, ls="--", lw=1, color="#555", label=f"pool {row.pool_tier} ({row.pool_kind})")
    ax.axhline(row.sweep_extreme, ls=":", lw=1, color="#e9a100", label="sweep extreme")
    ax.axvline(sk, color="#e9a100", lw=0.8, alpha=0.6)
    if isinstance(row.detect_time_utc, str) and row.detect_time_utc:
        ax.axvline(int(np.searchsorted(ts, pd.Timestamp(row.detect_time_utc))), color="#3a6ea5", lw=0.8, alpha=0.6)
    if np.isfinite(row.entry):
        ax.axhline(row.entry, color="#3a6ea5", lw=1, label=f"entry {row.entry_array_type}")
        ax.axhline(row.stop, color="#b00020", lw=1, label="stop")
    ax.set_title(f"{row.id} {row.instrument} {row.tf} {row.sweep_time_ny[:16]} NY  {row.direction}  "
                 f"tier {row.pool_tier}  disp={'Y' if row.displacement_found else 'N'}", fontsize=9)
    ax.legend(fontsize=7, loc="best")
    ax.set_xlim(-1, len(d))
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def cmd_pick(a):
    out = Path(a.out)
    df = pd.read_csv(out / "candidates_all.csv")
    rng = np.random.default_rng(a.seed)
    good = df[df.displacement_found & (df.entry_array_type != "none")]
    half = df[df.displacement_found & (df.entry_array_type == "none")]
    nod = df[~df.displacement_found]
    n1, n2, n3 = int(a.n * 0.55), int(a.n * 0.2), a.n - int(a.n * 0.55) - int(a.n * 0.2)

    def take(frame, n):
        if len(frame) <= n:
            return frame
        # stratify across instrument x year so the corpus is not all one pair/period
        key = frame.instrument + frame.date.str[:4]
        idx = []
        groups = list(frame.groupby(key).groups.values())
        rng.shuffle(groups)
        pools = [list(rng.permutation(g)) for g in groups]
        while len(idx) < n and any(pools):
            for g in pools:
                if g and len(idx) < n:
                    idx.append(g.pop())
        return frame.loc[idx]

    pick = pd.concat([take(good, n1), take(half, n2), take(nod, n3)]).sort_values(["instrument", "date"])
    cdir = out / "charts"
    cdir.mkdir(exist_ok=True)
    paths = []
    for r in pick.itertuples():
        p = cdir / f"{r.id}.png"
        _chart(r, a.store, p)
        paths.append(str(p.relative_to(out)).replace("\\", "/"))
    pick = pick.assign(chart_path=paths, human_verdict="", human_notes="")
    cols = ["id", "instrument", "date", "session_window", "pool_tier", "pool_level", "sweep_extreme", "bars_to_body_close",
            "direction", "displacement_direction", "displacement_atr_multiple", "inefficiency_found", "entry_array_type",
            "g7_pass", "chart_path", "tf", "sweep_time_ny", "pool_kind", "excursion_atr", "d1", "e_d", "entry", "stop",
            "stop_ok", "reject_reason", "human_verdict", "human_notes"]
    pick[cols].to_csv(out / "setups_to_label.csv", index=False)
    html = ["<!doctype html><meta charset=utf-8><title>Setups to label</title><style>body{font:14px system-ui;margin:20px}"
            "figure{margin:0 0 24px}img{max-width:100%}table{border-collapse:collapse;font-size:12px}td,th{border:1px solid #ccc;padding:2px 6px}</style>"
            "<h1>Setups to label</h1><p>Verdict per id: valid / false_trigger / no_setup. CSV: setups_to_label.csv</p>"]
    for r in pick.itertuples():
        html.append(f"<figure><img src='{r.chart_path}'><figcaption><b>{r.id}</b> {r.instrument} {r.sweep_time_ny[:16]} NY | {r.direction} | tier {r.pool_tier} "
                    f"{r.pool_kind} | window {r.session_window} | disp {r.displacement_found} ({r.displacement_atr_multiple} ATR, {r.d1}) | "
                    f"gap {r.inefficiency_found} | array {r.entry_array_type} | G7 {r.g7_pass} | {r.reject_reason}</figcaption></figure>")
    (out / "gallery.html").write_text("\n".join(html), encoding="utf-8")
    print(len(pick), "setups picked ->", out / "setups_to_label.csv")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--store", default="data/store")
    s.add_argument("--out", default="data/reference/setups")
    s.add_argument("--inst", nargs="*")
    p = sub.add_parser("pick")
    p.add_argument("--store", default="data/store")
    p.add_argument("--out", default="data/reference/setups")
    p.add_argument("--n", type=int, default=60)
    p.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    {"scan": cmd_scan, "pick": cmd_pick}[a.cmd](a)


if __name__ == "__main__":
    main()
