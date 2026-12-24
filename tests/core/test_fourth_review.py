"""Boosts, forgotten history, unheated nights, warm rooms, measured flow and units."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from analysis.costs import price_for_meter
from analysis.curve_fit import MeasuredCurve
from analysis.curves import BuderusCurve, PointsCurve, curve_error
from analysis.engine import AnalysisConfig, run_analysis
from analysis.overrides import analyse_param_history, lasting_value, merge_points
from analysis.recommendation import recommend
from analysis.regression import LinearFit
from analysis.rooms import RoomConfig, RoomResult, analyse_rooms
from analysis.sources import fuel_factor
from analysis.suggest import EntityInfo, suggest

from .synthetic import START, make_hours

END = START + timedelta(days=10)


def _room(name: str, error: float, slope: float = 0.0) -> RoomResult:
    return RoomResult(
        config=RoomConfig(name, name, target=21.0),
        n=300,
        mean=21.0 + error,
        slope=slope,
        intercept=21.0 + error,
        quality="good",
        x_min=-10.0,
        x_max=8.0,
    )


def _measured(intercept: float, slope: float = -1.0) -> MeasuredCurve:
    fit = LinearFit(
        slope=slope, intercept=intercept, r2=0.95, n=300, x_min=-8.0, x_max=10.0, residual_std=0.5
    )
    return MeasuredCurve(fit=fit, quality="good", t_max_flow=None)


def test_two_boosts_a_day_are_no_curve_change():
    """The normal value never lasts 12 h in one piece, but it is the usual one."""
    changes = [(START, 55.0)]
    for d in range(10):
        for h in (6, 17):
            changes.append((START + timedelta(days=d, hours=h), 60.0))
            changes.append((START + timedelta(days=d, hours=h + 2), 55.0))
    lasting, temporary = analyse_param_history(changes, START, END)
    assert lasting == []
    assert len(temporary) == 10 * 4
    assert lasting_value(changes, START, END) == 55.0


def test_values_are_remembered_beyond_the_recorder():
    old = START + timedelta(days=1)
    _, stored = merge_points({}, [(old, 55.0)], START)
    # the state history no longer reaches back to the old value
    later = START + timedelta(days=30)
    series, stored = merge_points(stored, [(later, 57.0)], START)
    assert series == [(old, 55.0), (later, 57.0)]
    changes, _ = analyse_param_history(series, START, later + timedelta(days=1))
    assert changes == [later]
    # only the value valid at the start is kept
    series, _ = merge_points(stored, [], later + timedelta(days=1))
    assert [v for _, v in series] == [57.0]


def test_nights_without_heating_and_broken_values_do_not_count():
    hours = make_hours(days=20)
    rooms = [RoomConfig("a", "A")]
    normal = analyse_rooms(hours, rooms)[0]
    off = [replace(h, flow_target=0.0) if h.start < END else h for h in hours]
    assert analyse_rooms(off, rooms)[0].n < normal.n * 0.6
    nan = [replace(h, rooms={**h.rooms, "a": float("nan")}) if h.start < END else h for h in hours]
    result = analyse_rooms(nan, rooms)[0]
    assert result.n < normal.n and result.mean == result.mean


def test_rooms_far_too_warm_are_named():
    hours = [replace(h, rooms={**h.rooms, "a": 27.0}) for h in make_hours(days=20)]
    config = AnalysisConfig(rooms=[RoomConfig("a", "A"), RoomConfig("b", "B")])
    result = run_analysis(hours, config, END + timedelta(days=11))
    assert result.ignored_rooms == ["a"]
    # a high target raises the limit
    config = AnalysisConfig(rooms=[RoomConfig("a", "A", target=25.0), RoomConfig("b", "B")])
    assert run_analysis(hours, config, END + timedelta(days=11)).ignored_rooms == []


def test_one_warm_room_does_not_lower_the_curve():
    model = BuderusCurve({"design": 55.0, "offset": 0.0})
    rooms = [_room("a", 2.0), _room("b", -0.1), _room("c", 0.0)]
    rec = recommend(rooms, -1.0, model, 60)
    assert rec.status == "room_level"
    assert rec.room == "a" and rec.warm_rooms == ["a"]
    assert rec.params_new == {}


def test_cool_rooms_are_named_although_the_mean_fits():
    rooms = [_room("a", -0.7), _room("b", -0.6), _room("c", 0.5), _room("d", 0.45)]
    rec = recommend(rooms, -1.0, BuderusCurve({"design": 55.0, "offset": 0.0}), 60)
    assert rec.status == "ok"
    assert rec.cool_rooms == ["a", "b"] and "cool_rooms" in rec.reasons


def test_measured_flow_decides_about_the_maximum():
    """The controller runs hotter than the model says: no higher curve at the maximum."""
    model = BuderusCurve({"design": 50.0, "offset": 0.0})
    rooms = [_room(n, -1.0) for n in "abc"]
    assert recommend(rooms, -1.0, model, 55, measured=None).status == "change"
    hot = _measured(model.vl(0) + 5.0, (model.vl(-10) - model.vl(10)) / -20)
    rec = recommend(rooms, -1.0, model, 55, measured=hot)
    # At most the mild end may be raised.
    assert rec.d_cold <= 0.25
    assert "max_flow" in rec.reasons and "curve_mismatch" in rec.reasons


def test_points_curve_is_shifted_as_a_whole():
    model = PointsCurve({"t_cold": -10.0, "vl_cold": 48.0, "t_warm": 15.0, "vl_warm": 28.0})
    rec = recommend([_room(n, -1.0) for n in "abc"], -0.8, model, 60)
    assert rec.status == "change" and rec.kind == "parallel"
    moved = {round(rec.params_new[k] - rec.params_old[k], 3) for k in ("vl_cold", "vl_warm")}
    assert len(moved) == 1 and moved.pop() > 0


def test_impossible_points_curve():
    assert curve_error("points", {"vl_cold": 30.0, "vl_warm": 35.0}) == "vl_cold"
    assert curve_error("points", {"vl_cold": 45.0, "vl_warm": 28.0}) is None


@pytest.mark.parametrize(
    ("unit", "meter", "expected"),
    [
        ("EUR/m³", "m³", (1.0, False)),
        ("EUR/L", "m³", (1000.0, False)),
        ("ct/kWh", "m³", (0.01, True)),
        ("EUR/kWh", "kWh", (1.0, False)),
        ("EUR/kg", "m³", None),
        ("EUR/m³", "kWh", None),
        ("EUR/month", "kWh", None),
    ],
)
def test_price_must_fit_the_meter(unit: str, meter: str, expected: tuple | None) -> None:
    found = price_for_meter(unit, meter)
    if expected is None:
        assert found is None
    else:
        assert found is not None and found[0] == pytest.approx(expected[0])
        if meter != "kWh":
            assert found[1] is expected[1]


def test_fuel_factor_and_own_value():
    assert fuel_factor("m³") == 10.0
    assert fuel_factor("m³", 11.2) == 11.2
    assert fuel_factor("kWh", 11.2) == 1.0  # already energy


def test_backup_and_dashboard_devices_are_not_suggested():
    def info(entity_id: str) -> EntityInfo:
        return EntityInfo(entity_id, entity_id, "temperature", "°C", "measurement")

    found = suggest([info("sensor.ups_outdoor_temperature"), info("sensor.outdoor_temperature")])
    assert found["outdoor"][0][0] == "sensor.outdoor_temperature"
