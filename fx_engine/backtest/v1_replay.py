"""V1 replay: engine output vs the owner's hand labels (spec 17.3: "reproduces all hand-labelled setups exactly and runs deterministically").

``compare`` is pure (labels + ``Cascade.setup_log``), ``replay_session`` runs the cascade over one labelled session with the bias forced
to the labelled direction (labels are about setup mechanics; bias is tested elsewhere).  Label format: docs/labelling-format.md."""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field

LABEL_FIELDS = [
    "id", "inst", "tf", "session", "direction",
    "expect",                      # SETUP | NO_SETUP
    "pool_tier", "pool_label", "pool_price", "sweep_bar_close_ny", "sweep_extreme",
    "disp_kind", "disp_detect_bar_close_ny", "leg_start_ny", "leg_end_ny", "d2", "d3",
    "array_rank", "array_entry", "array_stop", "g7",
    "final_state", "final_gate", "notes",
]
TIME_FIELDS = ["sweep_bar_close_ny", "disp_detect_bar_close_ny", "leg_start_ny", "leg_end_ny"]
PRICE_FIELDS = {"pool_price": "pool_price", "sweep_extreme": "sweep_extreme"}


def load_labels(path) -> list[dict]:
    with open(path, newline="", encoding="utf8") as f:
        rows = [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]
    return [r for r in rows if r.get("id")]


@dataclass
class Result:
    label_id: str
    ok: bool
    diffs: list = field(default_factory=list)


def _near(a: str, b: float, tol: float) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return False


def compare_one(label: dict, setups: list[dict], price_tol: float) -> Result:
    """Match the label to the engine setup of the same session/direction with the same sweep bar; compare every field the label fills in."""
    cand = [s for s in setups if s["inst"] == label["inst"] and s["session"] == label["session"] and s["direction"] == label["direction"]]
    if label.get("expect", "SETUP").upper() == "NO_SETUP":
        return Result(label["id"], not cand, [] if not cand else [f"engine found {len(cand)} setup(s), label says NO_SETUP"])
    s = next((x for x in cand if x["sweep_bar_close_ny"].endswith(label["sweep_bar_close_ny"]) or x["sweep_bar_close_ny"] == label["sweep_bar_close_ny"]), None)
    if s is None:
        return Result(label["id"], False, [f"no engine sweep at {label['sweep_bar_close_ny']} (engine sweeps: {[x['sweep_bar_close_ny'] for x in cand]})"])
    d: list[str] = []
    disp = s.get("displacement") or {}
    chk = lambda name, got, want: (want == "" or str(got) == str(want)) or d.append(f"{name}: engine {got} != label {want}")
    chk("pool_tier", s["pool_tier"], label["pool_tier"])
    chk("pool_label", s["pool_label"], label["pool_label"])
    for f, k in PRICE_FIELDS.items():
        if label[f] != "" and not _near(label[f], s[k], price_tol):
            d.append(f"{f}: engine {s[k]:.5f} != label {label[f]}")
    chk("disp_kind", disp.get("kind"), label["disp_kind"])
    for f, k in (("disp_detect_bar_close_ny", "detect_bar_close_ny"), ("leg_start_ny", "leg_start_ny"), ("leg_end_ny", "leg_end_ny")):
        if label[f] != "" and not str(disp.get(k, "")).endswith(label[f]) and str(disp.get(k)) != label[f]:
            d.append(f"{f}: engine {disp.get(k)} != label {label[f]}")
    if label["d2"] or label["d3"]:
        has = bool(disp)
        for f in ("d2", "d3"):
            if label[f] != "" and (label[f].upper() in ("Y", "YES", "PASS")) != has:
                d.append(f"{f}: engine displacement {'present' if has else 'absent'}, label {label[f]}")
    sel = s.get("selected")
    if label["array_rank"] != "":
        got = sel["rank"] if sel else "none"
        if got != label["array_rank"]:
            d.append(f"array_rank: engine {got} != label {label['array_rank']}")
        elif sel:
            if label["array_entry"] != "" and not _near(label["array_entry"], sel["entry"], price_tol):
                d.append(f"array_entry: engine {sel['entry']:.5f} != label {label['array_entry']}")
            if label["array_stop"] != "" and not _near(label["array_stop"], sel["stop"], price_tol):
                d.append(f"array_stop: engine {sel['stop']:.5f} != label {label['array_stop']}")
    if label["g7"] != "":
        sk = {x["rank"] for x in s.get("g7_skipped", []) if "chasing" in x["reason"]}
        want_chasing = label["g7"].lower() in ("chasing", "fail")
        # label g7 describes the FIRST (highest priority) array: chasing = it was rejected as chasing
        first = (s.get("arrays") or [{}])[0].get("rank")
        got_chasing = first in sk
        if want_chasing != got_chasing:
            d.append(f"g7: engine {'chasing' if got_chasing else 'pass'} for first array {first}, label {label['g7']}")
    if label["final_state"] != "" and not final_state_matches(label["final_state"], s.get("final_state"), s.get("final_trigger")):
        d.append(f"final_state: engine {s.get('final_state')} ({s.get('final_trigger')}) != label {label['final_state']}")
    return Result(label["id"], not d, d)


SCORE = "SCORE"          # label value: the setup passed every gate through G10 and reached the Stage-6 score
MIN_V1_LABELS = 20       # spec 17.3: V1 is judged on the 20 hand-labelled setups


def final_state_matches(label_state: str, engine_state, engine_trigger) -> bool:
    """``SCORE`` (owner decision 2026-12-23) accepts either score outcome: an order placed (PENDING) or a score-floor
    rejection (ARMED via score_below_floor).  V1 labels therefore do NOT validate the score stage itself."""
    if label_state.strip().upper() == SCORE:
        return engine_state == "PENDING" or (engine_state == "ARMED" and engine_trigger == "score_below_floor")
    return str(engine_state) == label_state


def verdict(results: list, n_labels: int, deterministic: bool = True) -> tuple[str, int]:
    """Overall verdict line and exit code.  Fewer than MIN_V1_LABELS labels is a PILOT, never a V1 pass (exit 3)."""
    bad = sum(not r.ok for r in results) + (0 if deterministic else 1)
    if n_labels < MIN_V1_LABELS:
        return f"PILOT, not a V1 pass ({n_labels} label(s), {bad} problem(s))", 3
    return ("V1: ALL PASS and deterministic", 0) if not bad else (f"V1: {bad} problem(s)", 1)


def compare(labels: list[dict], setups: list[dict], price_tol: float = 0.0002) -> list[Result]:
    return [compare_one(l, setups, price_tol) for l in labels]


def setups_hash(setups: list[dict]) -> str:
    """Determinism check: identical runs must give the same hash."""
    return hashlib.sha256(json.dumps(setups, sort_keys=True, default=str).encode()).hexdigest()[:16]


def replay_session(inst: str, tf: str | None, session: str, direction: str, *, store="data/store", events_csv="data/events/tier1_events.csv"):
    """Run the real cascade over one labelled session with the bias forced to ``direction``.  Returns the cascade."""
    import pandas as pd
    from ..engine import bias as BI, events as EV, targets as TG
    from ..engine.cascade import Cascade
    from ..engine.dataprep import build_instrument_data

    s0 = pd.Timestamp(session) - pd.Timedelta(days=1)
    ev = EV.load_events_csv(events_csv)
    d = build_instrument_data(store, inst, str(s0.date()), str((pd.Timestamp(session) + pd.Timedelta(days=1)).date()), events=ev, tf_s=tf)
    c = Cascade(d)
    real = c._stage1_real

    def forced(i, t):
        real(i, t)
        s = c.sess
        s.bias = BI.BiasResult(BI.LONG if direction == "long" else BI.SHORT, 4.0 if direction == "long" else -4.0, {})
        s.dol = TG.select_dol(float(d.bars["mid_close"].iloc[i]), direction, s.a_pools + c._swing_pools(i), float(d.atrh1_at[i]))
        s.dxy_bias, s.killed = BI.USD_FLAT, False
        return True
    c._stage1_real = forced
    c.run()
    return c
