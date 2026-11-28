"""Session clock tests: windows, blocked overrides, phases, DST, weekend (offline)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fx_engine.config.params import EngineConfig
from fx_engine.engine.session import SessionClock, parse_hhmm


def ny(s):  # NY wall-clock string -> UTC timestamp
    return pd.Timestamp(s).tz_localize("America/New_York").tz_convert("UTC")


@pytest.fixture
def clock():
    return SessionClock(EngineConfig())


class TestParse:
    def test_ok(self):
        assert parse_hhmm("00:00") == 0 and parse_hhmm("16:55") == 16 * 60 + 55

    @pytest.mark.parametrize("bad", ["24:00", "9:5", "12:60", "noon", "", "12-30"])
    def test_bad(self, bad):
        with pytest.raises(ValueError):
            parse_hhmm(bad)


class TestWindows:
    # 2024-01-09 is a Tuesday (EST), 2024-07-09 a Tuesday (EDT)
    @pytest.mark.parametrize("day", ["2024-01-09", "2024-07-09"])
    def test_same_wall_clock_both_seasons(self, clock, day):
        assert clock.state(ny(f"{day} 02:00")).g3_admissible          # London open start inclusive
        assert clock.state(ny(f"{day} 04:59")).g3_admissible
        assert not clock.state(ny(f"{day} 05:00")).g3_admissible      # end exclusive / lull
        assert not clock.state(ny(f"{day} 06:30")).g3_admissible      # London lull blocked
        assert clock.state(ny(f"{day} 07:00")).g3_admissible          # NY AM
        assert not clock.state(ny(f"{day} 09:00")).g3_admissible
        assert not clock.state(ny(f"{day} 09:49")).g3_admissible
        assert clock.state(ny(f"{day} 09:50")).windows == ("macro1",)
        assert not clock.state(ny(f"{day} 10:10")).g3_admissible
        assert clock.state(ny(f"{day} 10:50")).windows == ("macro2",)
        assert not clock.state(ny(f"{day} 12:30")).g3_admissible      # lunch
        assert clock.state(ny(f"{day} 14:00")).windows == ("pm_sb",)
        assert not clock.state(ny(f"{day} 15:00")).g3_admissible

    def test_silver_bullet_is_inside_its_parent_window(self, clock):
        assert set(clock.state(ny("2024-01-09 03:30")).windows) == {"london_open", "london_sb"}
        assert set(clock.state(ny("2024-01-09 08:30")).windows) == {"ny_am", "ny_sb"}

    def test_blocked_overrides_approved(self):
        c = SessionClock(EngineConfig(t_lunch_start="14:30", t_lunch_end="14:45"))
        assert c.state(ny("2024-01-09 14:10")).g3_admissible
        s = c.state(ny("2024-01-09 14:35"))
        assert "pm_sb" in s.windows and s.blocked == ("lunch",) and not s.g3_admissible

    def test_final_hour_macro_block(self, clock):
        s = clock.state(ny("2024-01-09 15:20"))
        assert s.blocked == ("final_macro",) and not s.g3_admissible


class TestPhases:
    def test_phase_boundaries(self, clock):
        assert clock.state(ny("2024-01-09 15:29")).phase == "active"
        s = clock.state(ny("2024-01-09 15:30"))
        assert s.phase == "manage_only" and s.cancel_resting_orders and not s.new_entries_allowed
        assert clock.state(ny("2024-01-09 16:54")).phase == "manage_only"
        s = clock.state(ny("2024-01-09 16:55"))
        assert s.phase == "flatten" and s.must_liquidate
        assert clock.state(ny("2024-01-09 16:59")).must_liquidate
        s = clock.state(ny("2024-01-09 17:00"))
        assert s.phase == "overnight_flat" and s.assert_flat and not s.must_liquidate

    def test_session_date_rolls_at_1700(self, clock):
        a = clock.state(ny("2024-01-09 16:59")).session_date
        b = clock.state(ny("2024-01-09 17:00")).session_date
        assert a == pd.Timestamp("2024-01-09") and b == pd.Timestamp("2024-01-10")

    def test_entries_only_in_window_and_before_manage_only(self, clock):
        assert clock.state(ny("2024-01-09 08:30")).new_entries_allowed
        assert not clock.state(ny("2024-01-09 13:45")).new_entries_allowed
        assert not clock.state(ny("2024-01-09 20:00")).new_entries_allowed


class TestWeekend:
    def test_friday_after_1700_and_saturday_closed(self, clock):
        assert clock.state(ny("2024-01-12 17:00")).phase == "closed"
        assert clock.state(ny("2024-01-13 03:00")).phase == "closed"
        assert not clock.state(ny("2024-01-13 03:00")).g3_admissible

    def test_sunday_opens_at_1700(self, clock):
        assert clock.state(ny("2024-01-14 16:59")).phase == "closed"
        assert clock.state(ny("2024-01-14 17:00")).phase == "overnight_flat"

    def test_sunday_morning_never_admissible(self, clock):
        assert not clock.state(ny("2024-01-14 08:00")).g3_admissible


class TestDST:
    def test_spring_forward_freeze_is_0300_edt(self, clock):
        # 2024-03-10: 02:00 NY does not exist
        assert clock.bias_freeze_instant("2024-03-10") == pd.Timestamp("2024-03-10 07:00", tz="UTC")
        assert clock.bias_freeze_instant("2024-03-11") == pd.Timestamp("2024-03-11 06:00", tz="UTC")

    def test_freeze_winter_and_summer_utc(self, clock):
        assert clock.bias_freeze_instant("2024-01-09") == pd.Timestamp("2024-01-09 07:00", tz="UTC")
        assert clock.bias_freeze_instant("2024-07-09") == pd.Timestamp("2024-07-09 06:00", tz="UTC")

    def test_fall_back_week_windows_keep_wall_clock(self, clock):
        assert clock.state(ny("2024-11-04 02:00")).g3_admissible
        a, b = clock.window_instants("2024-11-04", "ny_am")
        assert (b - a) == pd.Timedelta(hours=2) and a == pd.Timestamp("2024-11-04 12:00", tz="UTC")

    def test_window_length_constant_across_dst_week(self, clock):
        for d in pd.date_range("2024-03-04", "2024-03-15"):
            a, b = clock.window_instants(d, "pm_sb")
            assert b - a == pd.Timedelta(hours=1)

    def test_flat_assertion_instant_tracks_dst(self, clock):
        assert clock.instant("2024-01-09", "17:00") == pd.Timestamp("2024-01-09 22:00", tz="UTC")
        assert clock.instant("2024-07-09", "17:00") == pd.Timestamp("2024-07-09 21:00", tz="UTC")


class TestVectorised:
    def test_matches_scalar_over_a_week_incl_dst(self, clock):
        idx = pd.date_range("2024-03-08 00:00", "2024-03-14 23:59", freq="1min", tz="UTC")
        vec = clock.entries_mask(idx)
        scalar = np.array([clock.state(t).new_entries_allowed for t in idx[::37]])
        assert (vec[::37] == scalar).all() and vec.any()

    def test_naive_timestamp_rejected(self, clock):
        with pytest.raises(ValueError):
            clock.state(pd.Timestamp("2024-01-09 08:00"))

    def test_bad_config_rejected(self):
        with pytest.raises(ValueError):
            SessionClock(EngineConfig(t_hard_flat="15:00"))   # before manage-only
