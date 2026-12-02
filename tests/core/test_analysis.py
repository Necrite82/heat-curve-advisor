"""Tests of the HA-free analysis core."""

from __future__ import annotations

from datetime import timedelta

import pytest

from analysis.building import analyse_building
from analysis.curve_fit import analyse_curve
from analysis.curves import (
    T_COLD,
    T_WARM,
    BuderusCurve,
    PointsCurve,
    ViessmannCurve,
    build_model,
)
from analysis.data import aggregate_days
from analysis.engine import AnalysisConfig, run_analysis
from analysis.recommendation import recommend
from analysis.regression import linear_fit, robust_linear_fit
from analysis.rooms import RoomConfig, analyse_rooms, bottleneck, is_night
from analysis.virtual_sensor import clamp_for_writing, virtual_room_temperature

from .synthetic import START, make_hours

ROOMS = [
    RoomConfig("a", "Room A", target=21.0),
    RoomConfig("b", "Room B", target=21.0),
    RoomConfig("c", "Room C", target=21.0),
    RoomConfig("stove", "Stove room", target=21.0, extra_heat=True),
]


def test_linear_fit_exact():
    fit = linear_fit([0, 1, 2, 3], [1, 3, 5, 7])
    assert fit.slope == pytest.approx(2)
    assert fit.intercept == pytest.approx(1)
    assert fit.r2 == pytest.approx(1)
    assert fit.solve_x(9) == pytest.approx(4)


def test_robust_fit_ignores_outlier():
    xs = list(range(20))
    ys = [2 * x for x in xs]
    ys[5] = 100
    fit = robust_linear_fit(xs, ys)
    assert fit.slope == pytest.approx(2, abs=0.01)


def test_building_model_matches_reference():
    res = analyse_building(aggregate_days(make_hours()))
    assert res is not None
    assert res.heat_loss_kw_per_k == pytest.approx(0.25, abs=0.02)
    assert res.heating_limit == pytest.approx(18, abs=1)
    assert res.heat_load(-10) == pytest.approx(7.0, abs=0.4)
    assert res.quality == "good"
    assert not res.estimated


def test_measured_curve_excludes_dhw_hours():
    curve = analyse_curve(make_hours(), max_flow=65)
    assert curve is not None
    assert curve.slope == pytest.approx(-0.9, abs=0.05)
    assert curve.vl(0) == pytest.approx(48.5, abs=0.3)
    assert curve.t_max_flow == pytest.approx((65 - 48.5) / -0.9, abs=1)
    assert curve.quality == "good"


def test_rooms_and_bottleneck():
    res = analyse_rooms(make_hours(), ROOMS)
    by_id = {r.config.room_id: r for r in res}
    assert by_id["a"].slope == pytest.approx(0.2, abs=0.03)
    assert abs(by_id["b"].slope) < 0.05
    # The stove room is analysed (values > 24 °C dropped) but never bottleneck.
    worst = bottleneck(res)
    assert worst.config.room_id == "a"
    assert worst.error(-10) == pytest.approx(-2.0, abs=0.3)


def test_is_night_wraps_midnight():
    assert is_night(23, 23, 6) and is_night(2, 23, 6)
    assert not is_night(6, 23, 6) and not is_night(12, 23, 6)


def test_viessmann_formula():
    m = ViessmannCurve({"slope": 1.4, "level": 0, "room_set": 20})
    assert m.vl(-10) == pytest.approx(63.2, abs=0.2)


def test_parallel_adjust_changes_shift_only():
    m = BuderusCurve({"design": 55, "footpoint": 25, "offset": 0})
    new, notes = m.adjust(2.0, 2.0, parallel=True)
    assert new["design"] == 55
    assert new["offset"] == 1
    assert notes == []


def test_steeper_adjust_raises_cold_end():
    m = BuderusCurve({"design": 55, "footpoint": 25, "offset": 0})
    new, _ = m.adjust(0.0, 2.0, parallel=False)
    assert m.vl(T_COLD, new) > m.vl(T_COLD)
    assert abs(m.vl(T_WARM, new) - m.vl(T_WARM)) < 1.0


def test_adjust_is_limited():
    m = BuderusCurve({"design": 55, "footpoint": 25, "offset": 0})
    new, notes = m.adjust(10.0, 10.0, parallel=True)
    assert new["offset"] == 1
    assert notes == ["limited"]


def test_points_parallel_moves_both_points():
    m = PointsCurve()
    new, _ = m.adjust(1.0, 1.0, parallel=True)
    assert new["vl_cold"] == m.params["vl_cold"] + 1
    assert new["vl_warm"] == m.params["vl_warm"] + 1


def test_build_model_unknown():
    assert build_model("none", {}) is None
    assert isinstance(build_model("viessmann", {}), ViessmannCurve)


def test_recommendation_steeper_for_reference():
    hours = make_hours()
    rooms = analyse_rooms(hours, ROOMS)
    model = BuderusCurve({"design": 55, "footpoint": 25, "offset": 1})
    # Rooms B and C fine, room A too cold when cold -> but A is only one of
    # three: single-room advice first.
    rec = recommend(rooms, -0.9, model, 65)
    assert rec.status == "room_level"
    assert rec.room == "Room A"


def test_recommendation_curve_change_when_all_rooms_cold():
    hours = make_hours(room_a=lambda t: 20.6 + 0.15 * t)
    for h in hours:
        h.rooms["b"] = 20.4 + 0.15 * h.outdoor
        h.rooms["c"] = 20.5 + 0.15 * h.outdoor
    rooms = analyse_rooms(hours, ROOMS)
    model = BuderusCurve({"design": 55, "footpoint": 25, "offset": 1})
    rec = recommend(rooms, -0.9, model, 65)
    assert rec.status == "change"
    assert rec.kind == "steeper"
    assert rec.params_new.get("design", 55) > 55
    assert rec.cost_pct > 0
    assert "too_cold" in rec.reasons


def test_recommendation_ok_and_insufficient():
    hours = make_hours(room_a=lambda t: 21.0)
    rooms = analyse_rooms(hours, ROOMS)
    assert recommend(rooms, -0.9, None, 65).status == "ok"
    assert recommend([], -0.9, None, 65).status == "insufficient_data"
    assert recommend(rooms, -0.9, None, 65, data_ok=False).status == ("insufficient_data")


def test_recommendation_waits_after_change():
    rooms = analyse_rooms(make_hours(), ROOMS)
    now = START + timedelta(days=40)
    rec = recommend(rooms, -0.9, None, 65, last_change=now - timedelta(days=1), now=now)
    assert rec.status == "observing"


def test_engine_uses_only_data_after_change():
    before = make_hours(days=20, curve=lambda t: 46.5 - 0.9 * t)
    after = make_hours(days=40)[20 * 24 :]
    hours = before + after
    change = START + timedelta(days=20)
    cfg = AnalysisConfig(rooms=ROOMS, max_flow=65)
    res = run_analysis(hours, cfg, now=START + timedelta(days=40), last_change=change)
    assert res.hours_used_from == change + timedelta(days=2)
    assert res.curve.vl(0) == pytest.approx(48.5, abs=0.4)
    assert res.building is not None
    assert res.bottleneck.config.room_id == "a"


def test_virtual_sensor():
    assert virtual_room_temperature([21.0, 21.4, 20.8, 25.5]) == 21.0
    # 23.9 is > 2 K above the median -> dropped
    assert virtual_room_temperature([21.0, 23.9, 20.9, 21.1]) == 21.0
    assert virtual_room_temperature([21.0, None]) is None
    assert clamp_for_writing(30) == 26 and clamp_for_writing(5) == 15
