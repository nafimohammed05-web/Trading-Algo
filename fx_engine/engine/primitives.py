"""Structural primitives (§4.3), computed on MID prices of a bar frame (index = bar start, UTC).

Causality: every function reports WHEN a fact becomes knowable (the closing bar), never earlier.
Interpretations the spec leaves open are marked "Interpretation:" and listed in docs/spec-excerpts-v2.0.md notes.
Not here yet: order blocks (need displacement, §10), Tier-A Asian/London session extremes (session hours not in
the pasted spec), pool bias use.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

POOL_CONSUME_ATR = 0.05   # §4.3.2: consumed once traded beyond by > 0.05 x ATR(14, M15)


# ---- ATR -----------------------------------------------------------------------------
def true_range(df: pd.DataFrame) -> pd.Series:
    h, l, pc = df["mid_high"], df["mid_low"], df["mid_close"].shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1, skipna=False)
    tr.iloc[0] = (h - l).iloc[0]
    return tr.rename("tr")


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder ATR on mid.  Interpretation: Wilder smoothing (spec says only ATR(14)); first value at bar
    ``period``-1 is the simple mean of the first ``period`` true ranges; NaN before that.  Value at bar t uses
    bars <= t (known at t's close)."""
    tr = true_range(df).to_numpy()
    out = np.full(len(tr), np.nan)
    if len(tr) >= period:
        out[period - 1] = tr[:period].mean()
        for i in range(period, len(tr)):
            out[i] = (out[i - 1] * (period - 1) + tr[i]) / period
    return pd.Series(out, index=df.index, name=f"atr{period}")


# ---- swings (§4.3.1) ------------------------------------------------------------------
def swings(df: pd.DataFrame, k: int = 2) -> pd.DataFrame:
    """Swing highs/lows.  Row per swing: pos (bar i), price, kind ('high'/'low'), confirm_pos (= i+k, the bar whose
    close confirms it).  Strict inequality against k bars each side."""
    if k < 1:
        raise ValueError("k >= 1")
    h, l = df["mid_high"].to_numpy(), df["mid_low"].to_numpy()
    n = len(df)
    rows = []
    for i in range(k, n - k):
        if all(h[i] > h[i - j] and h[i] > h[i + j] for j in range(1, k + 1)):
            rows.append((i, h[i], "high", i + k))
        if all(l[i] < l[i - j] and l[i] < l[i + j] for j in range(1, k + 1)):
            rows.append((i, l[i], "low", i + k))
    return pd.DataFrame(rows, columns=["pos", "price", "kind", "confirm_pos"]).sort_values(
        ["confirm_pos", "pos"]).reset_index(drop=True)


def confirmed_swings(df: pd.DataFrame, k: int, upto_pos: int) -> pd.DataFrame:
    """Swings knowable at the close of bar ``upto_pos`` (look-ahead-safe view)."""
    s = swings(df.iloc[: upto_pos + 1], k)       # truncation guarantees no future bar is used
    return s[s["confirm_pos"] <= upto_pos].reset_index(drop=True)


# ---- pools (§4.3.2) --------------------------------------------------------------------
@dataclass(frozen=True)
class Pool:
    tier: str            # 'A' | 'B' | 'C'
    side: str            # 'high' (buy-side liquidity above) | 'low'
    price: float
    formed_pos: int      # bar position at which it became knowable
    label: str = ""
    members: tuple = ()        # Tier B: prices of the clustered swings (any of them is "the equal level")


def tier_a_prev_period(prev_high: float, prev_low: float, formed_pos: int, label: str) -> list[Pool]:
    """Previous day / week extremes (closed bars only).  Caller passes the previous CLOSED period's H/L."""
    return [Pool("A", "high", float(prev_high), formed_pos, label), Pool("A", "low", float(prev_low), formed_pos, label)]


def tier_b_equal_levels(df: pd.DataFrame, sw: pd.DataFrame, atr_m15_at_pos: float, as_of_pos: int,
                        tol: float = 0.15) -> list[Pool]:
    """Relative equal highs/lows: >=2 confirmed same-type swings within tol x ATR of each other, none breached by
    a body close (through as_of_pos).  Interpretation: greedy clustering on sorted prices; pool price = extreme of
    the cluster (highest high / lowest low); formed when the latest member is confirmed."""
    out: list[Pool] = []
    close = df["mid_close"].to_numpy()
    for kind in ("high", "low"):
        s = sw[(sw["kind"] == kind) & (sw["confirm_pos"] <= as_of_pos)].sort_values("price")
        clusters, cur = [], []
        for r in s.itertuples():
            if cur and r.price - cur[-1].price <= tol * atr_m15_at_pos:
                cur.append(r)
            else:
                if len(cur) >= 2:
                    clusters.append(cur)
                cur = [r]
        if len(cur) >= 2:
            clusters.append(cur)
        for c in clusters:
            level = max(m.price for m in c) if kind == "high" else min(m.price for m in c)
            first = min(m.pos for m in c)
            seg = close[first: as_of_pos + 1]
            breached = (seg > level).any() if kind == "high" else (seg < level).any()
            if not breached:
                out.append(Pool("B", kind, float(level), max(m.confirm_pos for m in c), "equal",
                                tuple(float(m.price) for m in c)))
    return out


def tier_c_swings(sw: pd.DataFrame, taken: list[Pool], as_of_pos: int, eps: float = 1e-12) -> list[Pool]:
    """Any confirmed swing not already in tier A/B."""
    used = {(p.side, round(p.price, 10)) for p in taken}
    out = []
    for r in sw[sw["confirm_pos"] <= as_of_pos].itertuples():
        if (r.kind, round(r.price, 10)) not in used:
            out.append(Pool("C", r.kind, float(r.price), int(r.confirm_pos), "swing"))
    return out


def pool_consumed_pos(pool: Pool, df: pd.DataFrame, atr_m15: float, from_pos: int | None = None,
                      frac: float = POOL_CONSUME_ATR) -> int | None:
    """First bar position at which price has traded (wick counts: consumption is about trading, not structure)
    beyond the pool by more than frac x ATR(M15); None if never.  Consumption is permanent."""
    start = pool.formed_pos + 1 if from_pos is None else from_pos
    if pool.side == "high":
        hit = np.flatnonzero(df["mid_high"].to_numpy()[start:] > pool.price + frac * atr_m15)
    else:
        hit = np.flatnonzero(df["mid_low"].to_numpy()[start:] < pool.price - frac * atr_m15)
    return int(start + hit[0]) if len(hit) else None


# ---- inefficiencies (§4.3.3, §4.3.5) -----------------------------------------------------
@dataclass(frozen=True)
class Gap:
    direction: str       # 'bull' | 'bear'
    pos: int             # bar i that completes the 3-bar pattern (knowable at its close)
    lo: float
    hi: float
    ce: float
    height: float
    admissible: bool     # height >= min_atr x ATR(TF_s) at bar i
    through_pos: int | None = None    # first bar whose CLOSE is fully through it (opposing direction)
    inverted_pos: int | None = None   # first bar whose body closes beyond far edge by >= inversion_conf x ATR


def inefficiencies(df: pd.DataFrame, atr_s: pd.Series, min_atr: float = 0.15, inversion_conf: float = 0.10) -> list[Gap]:
    h, l, c = df["mid_high"].to_numpy(), df["mid_low"].to_numpy(), df["mid_close"].to_numpy()
    a = atr_s.to_numpy()
    gaps: list[Gap] = []
    for i in range(2, len(df)):
        if l[i] > h[i - 2]:
            d, lo, hi = "bull", h[i - 2], l[i]
        elif h[i] < l[i - 2]:
            d, lo, hi = "bear", h[i], l[i - 2]
        else:
            continue
        height = hi - lo
        adm = bool(np.isfinite(a[i]) and height >= min_atr * a[i])
        # Interpretation: "closes fully through" = close beyond the far edge; inversion needs the extra buffer.
        beyond = (lo - c[i + 1:]) if d == "bull" else (c[i + 1:] - hi)
        t_idx = np.flatnonzero(beyond > 0)
        through = int(i + 1 + t_idx[0]) if len(t_idx) else None
        with np.errstate(invalid="ignore"):
            v_idx = np.flatnonzero(beyond >= inversion_conf * a[i + 1:])
        inv = int(i + 1 + v_idx[0]) if len(v_idx) else None
        gaps.append(Gap(d, i, float(lo), float(hi), float((lo + hi) / 2), float(height), adm, through, inv))
    return gaps


# ---- CISD (§4.3.6) ----------------------------------------------------------------------
def cisd(df: pd.DataFrame) -> pd.DataFrame:
    """Boolean columns bull/bear: CISD fires at bar t when its close crosses the extreme of the most recent
    consecutive same-colour run that ended before t.  Interpretation: dojis (close==open) are neither colour and
    break a run; an event is the FIRST close beyond the run extreme (no repeats until a newer run forms)."""
    o, c = df["mid_open"].to_numpy(), df["mid_close"].to_numpy()
    h, l = df["mid_high"].to_numpy(), df["mid_low"].to_numpy()
    n = len(df)
    bull, bear = np.zeros(n, bool), np.zeros(n, bool)
    down_hi = up_lo = np.nan          # extreme of the most recent completed run
    run_dir, run_ext = 0, np.nan
    for t in range(n):
        # test against the most recent run that ended before t
        if np.isfinite(down_hi) and c[t] > down_hi and (t == 0 or c[t - 1] <= down_hi):
            bull[t] = True
        if np.isfinite(up_lo) and c[t] < up_lo and (t == 0 or c[t - 1] >= up_lo):
            bear[t] = True
        # update the run state with bar t
        d = -1 if c[t] < o[t] else (1 if c[t] > o[t] else 0)
        if d != run_dir:
            run_dir, run_ext = d, (h[t] if d == -1 else l[t] if d == 1 else np.nan)
        elif d == -1:
            run_ext = max(run_ext, h[t])
        elif d == 1:
            run_ext = min(run_ext, l[t])
        if run_dir == -1:
            down_hi = run_ext
        elif run_dir == 1:
            up_lo = run_ext
    return pd.DataFrame({"bull": bull, "bear": bear}, index=df.index)


# ---- Tier A pools from sessions / previous periods (§4.3.2; hours: docs/spec-excerpts-v2.0.md) ----------
LONDON_WINDOW = ("02:00", "05:00")         # NY, same-day
ASIAN_WINDOW = ("19:00", "02:00")          # NY, prior evening -> 02:00.  [E] pending corpus study (§18)


def _ny_min(index: pd.DatetimeIndex) -> np.ndarray:
    from ..data.timeutil import to_ny
    ny = to_ny(index)
    return np.asarray(ny.hour * 60 + ny.minute)


def _hhmm(s: str) -> int:
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def session_pools(df: pd.DataFrame, as_of_pos: int, london=LONDON_WINDOW, asian=ASIAN_WINDOW) -> list[Pool]:
    """Tier-A London and Asian session extremes for the session containing bar ``as_of_pos``.  A pool exists only once
    its window has fully closed (all bars of the window <= as_of_pos).  Cleared at the 17:00 rollover because the
    session label (session_end_date) changes there.  A bar belongs to a window if its START is inside [start, end)."""
    from ..data.timeutil import session_end_date
    idx = df.index[: as_of_pos + 1]
    sess = np.asarray(session_end_date(idx))
    cur = sess[-1]
    mod = _ny_min(idx)
    out: list[Pool] = []
    for name, (a, b) in (("london", london), ("asian", asian)):
        a_m, b_m = _hhmm(a), _hhmm(b)
        inwin = (mod >= a_m) & (mod < b_m) if a_m < b_m else (mod >= a_m) | (mod < b_m)
        sel = np.flatnonzero(inwin & (sess == cur))
        if len(sel) == 0:
            continue
        last = sel[-1]
        # window closed? the NEXT bar's NY minute is outside the window (or the data has moved on)
        if last == as_of_pos:
            nxt_open = _ny_min(pd.DatetimeIndex([df.index[last] + (df.index[1] - df.index[0])]))[0]
            inside_next = (a_m <= nxt_open < b_m) if a_m < b_m else (nxt_open >= a_m or nxt_open < b_m)
            if inside_next:
                continue
        hi, lo = df["mid_high"].to_numpy()[sel].max(), df["mid_low"].to_numpy()[sel].min()
        out += [Pool("A", "high", float(hi), int(last), name), Pool("A", "low", float(lo), int(last), name)]
    return out


def prev_session_pools(df: pd.DataFrame, as_of_pos: int) -> list[Pool]:
    """Previous day (17:00-17:00 NY session) high/low from CLOSED bars."""
    from ..data.timeutil import session_end_date
    idx = df.index[: as_of_pos + 1]
    sess = np.asarray(session_end_date(idx))
    prev = sess[sess < sess[-1]]
    if len(prev) == 0:
        return []
    sel = np.flatnonzero(sess == prev[-1])
    return tier_a_prev_period(df["mid_high"].to_numpy()[sel].max(), df["mid_low"].to_numpy()[sel].min(),
                              int(sel[-1]), "prev_day")


def prev_week_pools(df: pd.DataFrame, as_of_pos: int) -> list[Pool]:
    """Previous week (Sun 17:00 NY anchored, W1) high/low from closed bars."""
    from ..data.timeutil import anchored_bar_start
    idx = df.index[: as_of_pos + 1]
    wk = np.asarray(anchored_bar_start(idx, "W1").asi8)
    prev = wk[wk < wk[-1]]
    if len(prev) == 0:
        return []
    sel = np.flatnonzero(wk == prev[-1])
    return tier_a_prev_period(df["mid_high"].to_numpy()[sel].max(), df["mid_low"].to_numpy()[sel].min(),
                              int(sel[-1]), "prev_week")
