"""Tests for the findings of the second code review (0.9.0)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from analysis.curves import BuderusCurve, PointsCurve, curve_error, param_celsius
from analysis.efficiency import analyse_spread, count_starts
from analysis.engine import AnalysisConfig, run_analysis
from analysis.overrides import analyse_param_history, lasting_value
from analysis.recommendation import recommend
from analysis.rooms import RoomConfig, RoomResult, sunny_days

from .synthetic import START, make_hours

H = timedelta(hours=1)
ROOMS = [RoomConfig(r, r, target=21.0) for r in ("a", "b", "c")]


def _room(name: str, x_min: float, x_max: float, slope: float, at_mid: float) -> RoomResult:
    mid = (x_min + x_max) / 2
    return RoomResult(
        config=RoomConfig(name, name, target=21.0),
        n=200,
        mean=at_mid,
        slope=slope,
        intercept=at_mid - slope * mid,
        quality="good",
        x_min=x_min,
        x_max=x_max,
    )


def test_narrow_cold_data_is_judged_where_it_was_measured():
    """Nights of -8 to -5 °C, rooms on target: no advice from +5 °C values."""
    rooms = [_room(r, -8.0, -5.0, 0.3, 21.0) for r in "abc"]
    assert recommend(rooms, -0.9, BuderusCurve(), 60).status == "ok"


def test_mild_data_does_not_divide_by_zero():
    """All nights far above +5 °C: warm and cold reference point coincide."""
    rooms = [_room(r, 10.0, 16.0, 0.2, 19.5) for r in "abc"]
    rec = recommend(rooms, -0.9, BuderusCurve(), 70)
    assert rec.status == "change"
    assert rec.kind == "parallel"


def test_recommendation_never_exceeds_max_flow():
    rooms = [_room(r, -10.0, 8.0, 0.1, 18.0) for r in "abc"]
    model = BuderusCurve({"design": 55.0, "footpoint": 25.0, "offset": 0.0})
    free = recommend(rooms, -1.0, model, 80)
    assert free.status == "change"
    assert model.vl(-10, {**model.params, **free.params_new}) > 56
    capped = recommend(rooms, -1.0, model, 56)
    assert capped.status == "change"
    assert "max_flow" in capped.reasons
    assert model.vl(-10, {**model.params, **capped.params_new}) <= 56
    # every room equally cold: warmer in mild weather is still possible
    level = [_room(r, -10.0, 8.0, 0.0, 20.0) for r in "abc"]
    mild = recommend(level, -1.0, model, 55)
    assert mild.status == "change" and mild.params_new == {"design": 53, "offset": 1}
    assert mild.d_warm > 0.5 and "max_flow" in mild.reasons
    # too cold only in frost, where the curve is at the maximum: no way
    frost = [_room(r, -10.0, 8.0, 0.1, 20.5) for r in "abc"]
    limit = recommend(frost, -1.0, model, 55)
    assert limit.status == "flow_limit"
    assert limit.params_new == {} and limit.d_cold == 0


def test_no_second_step_while_the_change_is_hours_old():
    hours = make_hours(days=40)
    for h in hours:
        for r in ("a", "b", "c"):
            h.rooms[r] -= 1.5
    end = START + timedelta(days=40)
    cfg = AnalysisConfig(rooms=ROOMS, max_flow=80, model=BuderusCurve())
    assert run_analysis(hours, cfg, end).recommendation.status == "change"
    cfg.pending_change = True
    rec = run_analysis(hours, cfg, end).recommendation
    assert rec.status == "observing"
    assert rec.reasons == ["pending_change"]


def test_lasting_value_ignores_the_newest_change():
    series = [(START, 55.0), (START + 95 * H, 57.0)]
    assert lasting_value(series, START, START + 100 * H) == 55.0
    assert lasting_value(series, START, START + 110 * H) == 57.0
    assert lasting_value([], START, START + H) is None


def test_short_return_to_the_lasting_value_counts():
    series = [
        (START, 1.0),
        (START + 30 * H, 3.0),
        (START + 32 * H, 1.0),  # only 5 h, but it is the normal value
        (START + 37 * H, 3.0),
        (START + 39 * H, 1.0),
    ]
    _, temporary = analyse_param_history(series, START, START + 60 * H)
    assert temporary == {(START + i * H).timestamp() for i in (30, 31, 37, 38)}


def test_starts_per_day_of_a_new_sensor():
    start, end = START, START + timedelta(days=7)
    first = end - timedelta(days=2)
    timeline = []
    for i in range(16):  # 8 starts per day for the last two days
        timeline += [(first + i * 3 * H, False), (first + (i * 3 + 1) * H, True)]
    starts, _ = count_starts(timeline, start, end)
    assert starts == pytest.approx(8.0)
    assert count_starts([(start, None)], start, end) is None


def test_large_spread_of_district_heating_is_seen():
    hours = make_hours(days=10)
    for h in hours:
        h.flow_actual, h.return_temp = 75.0, 40.0
    assert analyse_spread(hours, "district")[0] == 35.0
    assert analyse_spread(hours, "air_hp")[0] is None


def test_short_winter_days_count_as_sunny():
    """The PV sensor reports 8 hours a day and is unavailable at night."""
    hours = make_hours(days=20)
    for h in hours:
        sunny = h.local_date.day % 2 == 0
        h.sun = (900.0 if sunny else 50.0) if 9 <= h.local_hour < 17 else None
    assert len(sunny_days(hours)) == 10


def test_impossible_curves_do_not_crash():
    assert curve_error("points", {"t_warm": -10.0, "t_cold": -10.0}) == "t_warm"
    assert curve_error("buderus", {"t_design": 20.0}) == "t_design"
    assert curve_error("buderus", {"t_design": -10.0}) is None
    assert PointsCurve({"t_warm": -10.0}).vl(0) == 45.0
    BuderusCurve({"t_design": 20.0}).vl(0)


def test_fahrenheit_parameters():
    assert param_celsius("design", 131.0, "°F") == 55.0
    assert param_celsius("offset", 1.8, "°F") == 1.0
    assert param_celsius("curve", 0.6, "°F") == 0.6
    assert param_celsius("design", 55.0, "°C") == 55.0
