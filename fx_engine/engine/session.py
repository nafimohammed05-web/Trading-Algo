"""Session clock (§7.2, §7.3): approved windows, blocked windows, entry/flat phases, bias freeze.

All windows are America/New_York WALL-CLOCK times, half-open [start, end).  Inputs are UTC
(§4.1: data stored in UTC, converted on read).  DST is handled by converting to NY wall time, so a
window keeps its wall-clock hours on every day; on the spring-forward day the nonexistent 02:00-03:00
hour is simply skipped and the bias freeze falls on the first instant at or after 02:00 (03:00 EDT).

Window membership and the phase table follow CLAUDE.md's reading of the spec; confirm against §7.2/§7.3.
Holidays and Tier-1 events (§7.4) are NOT handled here (calendar integration is a later M2 item).

Phases (by NY wall-clock, market open):
    closed         Fri 17:00 -> Sun 17:00 NY (weekend)
    active         up to t_manage_only (15:30): new entries allowed iff inside an approved window
    manage_only    t_manage_only -> t_hard_flat: cancel resting orders at 15:30, no new entries
    flatten        t_hard_flat (16:55) -> t_rollover (17:00): liquidate
    overnight_flat t_rollover (17:00) onward until the next day's windows: assert flat, no entries
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config.params import EngineConfig
from ..data.timeutil import NY, require_utc, session_end_date, to_ny

APPROVED = ("london_open", "london_sb", "ny_am", "ny_sb", "macro1", "macro2", "pm_sb")
BLOCKED = ("lull", "lunch", "final_macro")
_FIELDS = {
    "london_open": ("t_london_open_start", "t_london_open_end"),
    "london_sb": ("t_london_sb_start", "t_london_sb_end"),
    "ny_am": ("t_ny_am_start", "t_ny_am_end"),
    "ny_sb": ("t_ny_sb_start", "t_ny_sb_end"),
    "macro1": ("t_macro1_start", "t_macro1_end"),
    "macro2": ("t_macro2_start", "t_macro2_end"),
    "pm_sb": ("t_pm_sb_start", "t_pm_sb_end"),
    "lull": ("t_lull_start", "t_lull_end"),
    "lunch": ("t_lunch_start", "t_lunch_end"),
    "final_macro": ("t_final_macro_start", "t_final_macro_end"),
}


def parse_hhmm(text: str) -> int:
    """'HH:MM' -> minutes after midnight (0..1439)."""
    try:
        hh, mm = text.split(":")
        h, m = int(hh), int(mm)
    except (ValueError, AttributeError):
        raise ValueError(f"bad HH:MM time {text!r}") from None
    if not (0 <= h <= 23 and 0 <= m <= 59) or len(hh) != 2 or len(mm) != 2:
        raise ValueError(f"bad HH:MM time {text!r}")
    return h * 60 + m


@dataclass(frozen=True)
class ClockState:
    ts_utc: pd.Timestamp
    ny_time: pd.Timestamp
    session_date: pd.Timestamp      # NY date on which the 17:00-17:00 session closes
    phase: str
    windows: tuple[str, ...]        # approved windows containing ts
    blocked: tuple[str, ...]        # blocked windows containing ts
    g3_admissible: bool             # G3: inside an approved window and not in a blocked window
    new_entries_allowed: bool       # g3_admissible and phase == "active"
    cancel_resting_orders: bool     # at/after t_manage_only (15:30)
    must_liquidate: bool            # t_hard_flat (16:55) until rollover
    assert_flat: bool               # at/after t_rollover (17:00) while the market is open


class SessionClock:
    def __init__(self, cfg: EngineConfig | None = None):
        self.cfg = cfg or EngineConfig()
        self._win = {n: (parse_hhmm(getattr(self.cfg, a)), parse_hhmm(getattr(self.cfg, b)))
                     for n, (a, b) in _FIELDS.items()}
        for n, (a, b) in self._win.items():
            if not a < b:
                raise ValueError(f"window {n}: start must be before end ({a}..{b})")
        self._manage = parse_hhmm(self.cfg.t_manage_only)
        self._flat = parse_hhmm(self.cfg.t_hard_flat)
        self._roll = parse_hhmm(self.cfg.t_rollover)
        if not (self._manage < self._flat < self._roll):
            raise ValueError("require t_manage_only < t_hard_flat < t_rollover")
        parse_hhmm(self.cfg.t_bias_freeze)

    # ---- vectorised primitives -------------------------------------------------
    @staticmethod
    def _ny_minutes(index: pd.DatetimeIndex) -> np.ndarray:
        ny = to_ny(index)
        return np.asarray(ny.hour * 60 + ny.minute)

    @staticmethod
    def market_closed(index: pd.DatetimeIndex) -> np.ndarray:
        """Weekend closure: Fri 17:00 NY -> Sun 17:00 NY."""
        ny = to_ny(index)
        dow, hour = np.asarray(ny.day_of_week), np.asarray(ny.hour)
        return ((dow == 4) & (hour >= 17)) | (dow == 5) | ((dow == 6) & (hour < 17))

    def in_window(self, index: pd.DatetimeIndex, name: str) -> np.ndarray:
        mod = self._ny_minutes(index)
        a, b = self._win[name]
        return (mod >= a) & (mod < b) & ~self.market_closed(index)

    def g3_mask(self, index: pd.DatetimeIndex) -> np.ndarray:
        ok = np.zeros(len(index), dtype=bool)
        for n in APPROVED:
            ok |= self.in_window(index, n)
        for n in BLOCKED:
            ok &= ~self.in_window(index, n)
        return ok

    def phase_array(self, index: pd.DatetimeIndex) -> np.ndarray:
        mod = self._ny_minutes(index)
        out = np.full(len(index), "active", dtype=object)
        out[mod >= self._manage] = "manage_only"
        out[mod >= self._flat] = "flatten"
        out[mod >= self._roll] = "overnight_flat"
        out[self.market_closed(index)] = "closed"
        return out

    def entries_mask(self, index: pd.DatetimeIndex) -> np.ndarray:
        return self.g3_mask(index) & (self.phase_array(index) == "active")

    # ---- scalar state ------------------------------------------------------------
    def state(self, ts: pd.Timestamp) -> ClockState:
        ts = pd.Timestamp(ts)
        if ts.tzinfo is None:
            raise ValueError("timestamp must be tz-aware (UTC)")
        idx = pd.DatetimeIndex([ts.tz_convert("UTC")])
        require_utc(idx)
        phase = str(self.phase_array(idx)[0])
        wins = tuple(n for n in APPROVED if self.in_window(idx, n)[0])
        blk = tuple(n for n in BLOCKED if self.in_window(idx, n)[0])
        g3 = bool(self.g3_mask(idx)[0])
        return ClockState(
            ts_utc=idx[0], ny_time=to_ny(idx)[0], session_date=session_end_date(idx)[0], phase=phase,
            windows=wins, blocked=blk, g3_admissible=g3,
            new_entries_allowed=g3 and phase == "active",
            cancel_resting_orders=phase in ("manage_only", "flatten", "overnight_flat"),
            must_liquidate=phase == "flatten",
            assert_flat=phase == "overnight_flat",
        )

    # ---- instants ----------------------------------------------------------------
    @staticmethod
    def instant(ny_date, hhmm: str) -> pd.Timestamp:
        """UTC instant of NY wall-clock ``hhmm`` on ``ny_date``.  A nonexistent wall time (spring-forward
        gap) shifts forward to the first valid instant; an ambiguous one (fall-back) takes the first."""
        minutes = parse_hhmm(hhmm)
        wall = pd.Timestamp(ny_date).tz_localize(None).normalize() + pd.Timedelta(minutes=minutes)
        return wall.tz_localize(NY, ambiguous=True, nonexistent="shift_forward").tz_convert("UTC")

    def bias_freeze_instant(self, ny_date) -> pd.Timestamp:
        """When bias and dollar bias are computed once and frozen for the session (02:00 NY).
        On the spring-forward day this is 03:00 EDT, the first instant at or after 02:00."""
        return self.instant(ny_date, self.cfg.t_bias_freeze)

    def window_instants(self, ny_date, name: str) -> tuple[pd.Timestamp, pd.Timestamp]:
        a, b = getattr(self.cfg, _FIELDS[name][0]), getattr(self.cfg, _FIELDS[name][1])
        return self.instant(ny_date, a), self.instant(ny_date, b)
