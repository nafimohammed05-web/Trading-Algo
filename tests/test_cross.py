"""GBPJPY cross proxy: B4 from GBPUSD x USDJPY leg biases (owner decision 2026-12-05, minimum version)."""
from types import SimpleNamespace

import pandas as pd

from fx_engine.engine import bias as BI
from fx_engine.engine.cascade import Cascade


class Leg:
    def __init__(self, b): self.b = b
    def leg_bias(self, t): return self.b


def b4(gu, uj):
    stub = SimpleNamespace(proxy_legs={"GBPUSD": Leg(gu), "USDJPY": Leg(uj)})
    return Cascade._cross_b4(stub, pd.Timestamp("2026-07-13 06:00", tz="UTC"))


def test_both_long_gives_long_point():
    assert b4(BI.LONG, BI.LONG) == (1, "ok")


def test_both_short_gives_short_point():
    assert b4(BI.SHORT, BI.SHORT) == (-1, "ok")


def test_opposed_or_flat_legs_give_zero():
    assert b4(BI.LONG, BI.SHORT)[0] == 0 and b4(BI.LONG, BI.FLAT)[0] == 0 and b4(BI.FLAT, BI.FLAT)[0] == 0


def test_missing_legs_give_zero():
    stub = SimpleNamespace(proxy_legs={})
    assert Cascade._cross_b4(stub, pd.Timestamp("2026-07-13", tz="UTC")) == (0, "no_legs")


def test_gbpjpy_is_registered_cross():
    assert BI.CROSS_PROXY["GBPJPY"] == ("GBPUSD", "USDJPY")
