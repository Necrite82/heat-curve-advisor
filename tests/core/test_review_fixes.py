"""Tests for the findings of the first code review."""

from __future__ import annotations

from datetime import timedelta

import pytest

from analysis.building import analyse_building
from analysis.curves import BuderusCurve
from analysis.data import aggregate_days
from analysis.engine import AnalysisConfig, run_analysis
from analysis.overrides import analyse_param_history
from analysis.recommendation import recommend
from analysis.rooms import RoomConfig, analyse_rooms

from .synthetic import START, make_hours

ROOMS = [RoomConfig(r, r, target=21.0) for r in ("a", "b", "c")]
H = timedelta(hours=1)


# --- temporary overrides (e.g. PV surplus heating) ------------------------


def test_short_override_is_not_a_change_and_is_excluded():
    t0 = START
    series = [
        (t0, 1.0),
        (t0 + 30 * H, 3.0),  # automation raises the offset ...
        (t0 + 34 * H, 1.0),  # ... and resets it 4 h later
        (t0 + 60 * H, None),  # unavailable (MQTT restart) is ignored
        (t0 + 61 * H, 1.0),
    ]
    changes, temporary = analyse_param_history(series, t0, t0 + 100 * H)
    assert changes == []
    assert temporary == {(t0 + i * H).timestamp() for i in range(30, 34)}


def test_lasting_change_is_detected_at_its_start():
    t0 = START
    series = [(t0, 1.0), (t0 + 50 * H, 2.0)]
    changes, temporary = analyse_param_history(series, t0, t0 + 100 * H)
    assert changes == [t0 + 50 * H]
    assert temporary == set()


def test_new_value_not_yet_lasting_is_kept_out():
    t0 = START
    series = [(t0, 1.0), (t0 + 95 * H, 2.0)]
    changes, temporary = analyse_param_history(series, t0, t0 + 100 * H)
    assert changes == []
    assert len(temporary) == 5


# --- no recommendation on old data after a change -------------------------


def test_no_recommendation_until_enough_data_after_change():
    hours = make_hours(days=40, room_a=lambda t: 20.0 + 0.15 * t)
    for h in hours:
        h.rooms["b"] = 20.0 + 0.15 * h.outdoor
        h.rooms["c"] = 20.0 + 0.15 * h.outdoor
    model = BuderusCurve({"design": 55, "footpoint": 25, "offset": 1})
    cfg = AnalysisConfig(rooms=ROOMS, max_flow=65, model=model)
    # Change 3 days before the end: wait time (2 d) is over, but only
    # ~24 h of data after the settling time exist.
    now = START + timedelta(days=40)
    res = run_analysis(hours, cfg, now=now, last_change=now - timedelta(days=3))
    assert res.recommendation.status == "observing"
    assert "collecting_after_change" in res.recommendation.reasons
    # Without the change the same data does produce a recommendation.
    res = run_analysis(hours, cfg, now=now)
    assert res.recommendation.status == "change"


def test_data_from_excludes_old_data():
    old = make_hours(days=20, curve=lambda t: 44.0 - 0.9 * t)
    new = make_hours(days=40)[20 * 24 :]
    cfg = AnalysisConfig(rooms=ROOMS, max_flow=65)
    res = run_analysis(
        old + new,
        cfg,
        now=START + timedelta(days=40),
        data_from=START + timedelta(days=20),
    )
    assert res.curve.vl(0) == pytest.approx(48.5, abs=0.4)


# --- missing meter hours ---------------------------------------------------


def test_days_with_missing_energy_hours_are_not_used():
    hours = make_hours()
    full = analyse_building(aggregate_days(hours))
    for h in hours:
        if h.local_hour % 2:
            h.heat_heating = None  # half of the meter hours missing
    assert aggregate_days(hours)[0].heat_heating is None
    assert analyse_building(aggregate_days(hours)) is None
    assert full is not None


def test_four_missing_energy_hours_do_not_lower_heat_load():
    """20 of 24 meter hours: the day is dropped instead of underestimated."""
    hours = make_hours()
    full = analyse_building(aggregate_days(hours))
    for h in hours:
        if h.local_hour < 4:
            h.heat_heating = None
    assert all(d.heat_heating is None for d in aggregate_days(hours))
    assert analyse_building(aggregate_days(hours)) is None
    # a complete day is still used and divided by its real number of hours
    assert full is not None
    assert full.heat_load(-10) == pytest.approx(7.0, abs=0.5)


# --- no wild extrapolation --------------------------------------------------


def test_small_outdoor_range_gives_parallel_only():
    hours = [h for h in make_hours(days=40) if 3.0 <= h.outdoor <= 7.5]
    for h in hours:
        for r in ("a", "b", "c"):
            # strong slope inside a narrow range would extrapolate wildly
            h.rooms[r] = 20.0 + 0.4 * (h.outdoor - 6.0)
    rooms = analyse_rooms(hours, ROOMS)
    rec = recommend(rooms, -0.9, None, 65)
    assert rec.status == "change"
    assert rec.kind == "parallel"
    assert "outdoor_range_small" in rec.reasons
    assert abs(rec.d_cold) < 4  # not driven by a -10 °C extrapolation


def test_room_values_are_not_extrapolated_to_minus_10():
    hours = [h for h in make_hours(days=40) if h.outdoor >= 2.0]
    rooms = analyse_rooms(hours, ROOMS)
    room_a = next(r for r in rooms if r.config.room_id == "a")
    assert room_a.x_min >= 2.0
    assert room_a.cold_point() == pytest.approx(room_a.x_min - 5.0)
    assert room_a.cold_point() > -10


def test_chart_points_are_thinned_and_progress_counted():
    hours = make_hours(days=40)
    cfg = AnalysisConfig(rooms=ROOMS, max_flow=65)
    res = run_analysis(hours, cfg, now=START + timedelta(days=40))
    assert 0 < len(res.points) <= 400
    assert res.progress_hours > 0


# --- similar nights: parallel shift instead of "not enough data" -----------


def _narrow_nights(days: int, too_cold: float = 0.0):
    hours = make_hours(days=days)
    for h in hours:
        night = h.local_hour >= 23 or h.local_hour < 6
        # nights 3.0–4.0 °C, days up to about 9 °C (enough for the curve)
        base = 3.0 + (h.local_date.toordinal() % 3) * 0.5
        h.t_out_damped = base if night else base + (h.local_hour % 6)
        h.t_out = h.t_out_damped
        if h.flow_target is not None and h.flow_target < 60:
            h.flow_target = 48.5 - 0.9 * h.t_out_damped
        for r in ("a", "b", "c"):
            h.rooms[r] = 21.0 - too_cold
    return hours


def test_similar_nights_give_parallel_shift():
    hours = _narrow_nights(days=10, too_cold=1.0)
    cfg = AnalysisConfig(rooms=ROOMS, max_flow=65, model=BuderusCurve())
    res = run_analysis(hours, cfg, now=START + timedelta(days=10))
    assert {r.quality for r in res.rooms if not r.config.extra_heat} == {"level"}
    assert res.recommendation.status == "change"
    assert res.recommendation.kind == "parallel"
    assert "outdoor_range_small" in res.recommendation.reasons
    assert res.blocker is None


def test_too_few_nights_names_the_blocker():
    hours = _narrow_nights(days=3)
    res = run_analysis(hours, AnalysisConfig(rooms=ROOMS, max_flow=65), START + timedelta(days=3))
    assert res.recommendation.status == "insufficient_data"
    assert res.blocker in ("rooms", "curve")
    assert res.night_range is not None


def test_hot_water_nights_count_for_rooms_not_for_the_curve():
    """Night hot water charging (e.g. cheap night tariff) must not starve the rooms."""
    hours = make_hours(days=6)
    for h in hours:
        if h.local_hour >= 23 or h.local_hour < 6:
            h.flags["dhw"] = 1.0  # hot water every night hour
            h.flow_target = 60.0
    rooms = analyse_rooms(hours, ROOMS)
    assert all(r.n >= 24 for r in rooms)
    from analysis.curve_fit import analyse_curve

    curve = analyse_curve(hours, 65)
    assert curve is not None
    # the curve never sees the 60 °C hot water hours
    assert curve.vl(0) < 55


def test_distribution_rooms_cool_and_warm():
    """Mean fits, but rooms differ in both directions: name them (valves, not curve)."""
    hours = make_hours(days=20)
    offsets = {"a": -1.2, "b": +1.2, "c": 0.0, "d": -0.8, "e": +0.9}
    for h in hours:
        for r, off in offsets.items():
            h.rooms[r] = 21.0 + off
    rooms = [RoomConfig(r, f"Room {r}", target=21.0) for r in offsets]
    res = run_analysis(hours, AnalysisConfig(rooms=rooms, max_flow=65), START + timedelta(days=20))
    rec = res.recommendation
    assert rec.status == "ok"
    assert rec.cool_rooms == ["Room a", "Room d"]
    assert rec.warm_rooms == ["Room b", "Room e"]
    assert "distribution" in rec.reasons


def test_no_distribution_hint_when_rooms_agree():
    hours = make_hours(days=20)
    for h in hours:
        for r in ("a", "b", "c"):
            h.rooms[r] = 21.1
    res = run_analysis(hours, AnalysisConfig(rooms=ROOMS, max_flow=65), START + timedelta(days=20))
    assert res.recommendation.cool_rooms == [] and res.recommendation.warm_rooms == []
