"""Setup state machine core (§8 expiry/rotation, §10.4 order lifecycle).  States: ARMED -> SWEPT -> CONFIRMED ->
PENDING -> IN_TRADE.  Pure transition helpers; the per-bar driver that feeds them bias/windows/gates is M3."""
from __future__ import annotations

from dataclasses import dataclass

ARMED, SWEPT, CONFIRMED, PENDING, IN_TRADE = "ARMED", "SWEPT", "CONFIRMED", "PENDING", "IN_TRADE"


def swept_step(bar_pos: int, expiry_pos: int, displacement_found: bool) -> tuple[str, bool]:
    """SWEPT state at a bar.  Returns (next_state, consume_pool).  Past expiry without Stage 4 -> ARMED with the pool
    consumed (no extension, no partial credit [G])."""
    if displacement_found:
        return CONFIRMED, False
    if bar_pos > expiry_pos:
        return ARMED, True
    return SWEPT, False


@dataclass(frozen=True)
class PendingOrder:
    direction: str
    entry: float            # mid
    placed_pos: int


def pending_fate(o: PendingOrder, *, pos: int, bar_close: float, low: float, high: float, array_far_edge: float,
                 dol_price: float, in_window: bool, cost_gate_ok: bool, spread_lockout: bool, flat_deadline: bool,
                 kill_switch: bool = False, order_expiry: int = 20) -> tuple[str, str]:
    """What happens to a resting order at the close of bar ``pos``.  Returns (state, reason).  Priority used:
    kill/15:30 -> spread lockout -> fill -> adverse body close -> DOL consumed -> window -> expiry -> cost gate.
    Interpretation: a bar that both fills and closes adversely counts as filled (the fill happened first)."""
    long = o.direction == "long"
    if kill_switch:
        return ARMED, "kill_switch"
    if flat_deadline:
        return ARMED, "1530_cancel"
    if spread_lockout:
        return ARMED, "spread_lockout"
    filled = (low <= o.entry) if long else (high >= o.entry)
    if filled:
        return IN_TRADE, "filled"
    if (bar_close < array_far_edge) if long else (bar_close > array_far_edge):
        return ARMED, "adverse_body_close"
    if (high >= dol_price) if long else (low <= dol_price):
        return ARMED, "dol_consumed"
    if not in_window:
        return ARMED, "window_closed"
    if pos - o.placed_pos >= order_expiry:
        return ARMED, "expired_stale"
    if not cost_gate_ok:
        return CONFIRMED, "cost_gate_cancel"          # may be re-placed while the array stays valid
    return PENDING, "resting"


def fill_treatment(filled_qty: float, intended_qty: float) -> str:
    """§10.5: fill < 60% of intended is treated as the full position at the filled quantity (no top-up)."""
    return "partial_as_full" if filled_qty < 0.6 * intended_qty else "ok"


def slippage_fault(realised: float, atr_s: float, max_slip: float = 0.15) -> bool:
    return realised > max_slip * atr_s
