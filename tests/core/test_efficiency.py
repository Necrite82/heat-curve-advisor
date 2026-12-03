"""Efficiency, cycling, sun and advice (synthetic data only)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from analysis.advice import build_advice
from analysis.data import aggregate_days
from analysis.efficiency import analyse_efficiency, count_starts
from analysis.engine import AnalysisConfig, run_analysis
from analysis.rooms import RoomConfig, analyse_rooms, sunny_days

from .synthetic import START, make_hours

ROOMS = [
    RoomConfig("a", "Room A", target=21.0),
    RoomConfig("b", "Room B", target=21.0),
    RoomConfig("c", "Room C", target=21.0),
]


def cop_of(lift: float) -> float:
    """Synthetic heat pump: 0.1 COP less per K lift."""
    return 7.5 - 0.1 * lift


def with_meters(spread: float = 3.5):
    hours = make_hours()
    for h in hours:
        if h.flow_target is not None:
            h.flow_actual = h.flow_target
            h.return_temp = h.flow_target - spread
        if h.heat_heating:
            h.elec_heating = h.heat_heating / cop_of(h.flow_target - h.t_out_damped)
        else:
            h.elec_heating = 0.0
        h.elec_dhw = (h.heat_dhw or 0.0) / 2.5
    return hours


def test_cop_curve_and_period_values():
    hours = with_meters()
    eff = analyse_efficiency(aggregate_days(hours), hours)
    assert eff.cop is not None
    # COP rises with outdoor temperature
    assert eff.cop.fit.slope > 0
    assert eff.cop.at(0.0) == pytest.approx(cop_of(48.5), abs=0.3)
    assert 2.0 < eff.cop_period < 4.5
    assert eff.cop_dhw == pytest.approx(2.5, abs=0.01)
    assert 0.0 < eff.dhw_share_heat < 0.5


def test_own_cost_per_k_from_lift():
    hours = with_meters()
    eff = analyse_efficiency(aggregate_days(hours), hours)
    # 1 K more lift costs 0.1 COP; at a typical COP of about 3 that is ~3 %
    assert eff.cost_per_k == pytest.approx(0.1 / 3.0, abs=0.006)


def test_own_cost_used_in_recommendation():
    hours = with_meters()
    cfg = AnalysisConfig(rooms=ROOMS, max_flow=65)
    res = run_analysis(hours, cfg, now=START + timedelta(days=40))
    assert res.recommendation.cost_source == "own"


def test_spread_and_advice():
    hours = with_meters(spread=3.0)
    eff = analyse_efficiency(aggregate_days(hours), hours)
    assert eff.spread == pytest.approx(3.0, abs=0.01)
    res = run_analysis(hours, AnalysisConfig(rooms=ROOMS, max_flow=65), START + timedelta(days=40))
    assert "spread_low" in {a.key for a in build_advice(res)}


def test_no_meters_no_efficiency():
    hours = make_hours()
    eff = analyse_efficiency(aggregate_days(hours), hours)
    assert eff.cop is None and eff.cost_per_k is None
    assert eff.spread is None


def test_count_starts():
    t0 = START
    timeline = []
    for i in range(48):  # one 20-minute run per hour for two days
        timeline.append((t0 + timedelta(hours=i), True))
        timeline.append((t0 + timedelta(hours=i, minutes=20), False))
    starts, runtime = count_starts(timeline, t0, t0 + timedelta(days=2))
    # the first "on" has no known state before it and is not counted
    assert starts == pytest.approx(23.5)
    assert runtime == 20
    assert count_starts([], t0, t0 + timedelta(days=2)) is None


def test_unavailable_does_not_count_as_start():
    t0 = START
    timeline = [
        (t0, False),
        (t0 + timedelta(hours=1), True),
        (t0 + timedelta(hours=2), None),
        (t0 + timedelta(hours=3), True),
    ]
    starts, _ = count_starts(timeline, t0, t0 + timedelta(days=1))
    assert starts == 1


def test_nights_after_sunny_days_count_less():
    hours = make_hours()
    sunny = {START.date() + timedelta(days=d) for d in range(0, 40, 2)}
    for h in hours:
        h.sun = 800.0 if h.local_date in sunny and 9 <= h.local_hour <= 15 else 0.0
        after = (h.local_date - timedelta(days=1)) if h.local_hour < 6 else h.local_date
        if after in sunny and (h.local_hour >= 23 or h.local_hour < 6):
            h.rooms["b"] += 1.5  # stored solar heat
    assert sunny_days(hours) == sunny
    plain = analyse_rooms([*hours], ROOMS)
    for h in hours:
        h.sun = None
    unweighted = analyse_rooms(hours, ROOMS)
    b_sun = next(r for r in plain if r.config.room_id == "b")
    b_raw = next(r for r in unweighted if r.config.room_id == "b")
    assert b_sun.sun_hours > 0
    assert abs(b_sun.mean - 21.0) < abs(b_raw.mean - 21.0)


def test_advice_max_flow_and_cold_room():
    hours = make_hours(room_a=lambda t: 21.0 + 0.4 * t)
    res = run_analysis(hours, AnalysisConfig(rooms=ROOMS, max_flow=52), START + timedelta(days=40))
    keys = {(a.key, a.ident) for a in build_advice(res)}
    assert ("max_flow_reached", "") in keys
    assert ("room_cold", "a") in keys
    assert ("room_cold", "b") not in keys
