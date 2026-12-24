"""Limits of a recommendation, remembered history and price units."""

from __future__ import annotations

from datetime import timedelta
import itertools

import pytest

from analysis.costs import price_unit
from analysis.curves import MODELS, BuderusCurve, PointsCurve, ViessmannCurve, build_model
from analysis.overrides import merge_history
from analysis.recommendation import MIN_GAIN, recommend
from analysis.rooms import RoomConfig, RoomResult

from .synthetic import START

GAIN = 2.0
CURVES = {
    "buderus": [
        {"design": d, "offset": o, "t_design": t}
        for d in (45.0, 54.0, 59.0)
        for o in (-10.0, 0.0, 10.0)
        for t in (-16.0, -10.0)
    ],
    "viessmann": [{"slope": s, "level": v} for s in (0.2, 1.2, 3.5) for v in (-13.0, 0.0, 4.0)],
    "vaillant": [{"curve": c, "room_set": r} for c in (0.1, 0.65, 1.2) for r in (17.5, 20.0, 30.0)],
    "points": [{"vl_cold": c, "t_cold": t} for c in (45.0, 56.0) for t in (-20.0, -10.0)],
}


def _rooms(e_warm: float, e_cold: float) -> list[RoomResult]:
    """Three rooms off by e_warm at +5 °C and e_cold at -10 °C."""
    slope = (e_warm - e_cold) / 15
    at0 = 21.0 + e_warm - 5 * slope
    return [
        RoomResult(
            config=RoomConfig(n, n, target=21.0),
            n=300,
            mean=at0,
            slope=slope,
            intercept=at0,
            quality="good",
            x_min=-10.0,
            x_max=8.0,
        )
        for n in "abc"
    ]


@pytest.mark.parametrize("key", list(MODELS))
def test_every_advice_keeps_all_limits(key: str) -> None:
    errors = (-2.0, -1.0, -0.4, 0.0, 0.5, 1.5)
    seen = 0
    for params, e_w, e_c, max_flow in itertools.product(
        CURVES[key], errors, errors, (None, 45.0, 55.0)
    ):
        model = build_model(key, params)
        rec = recommend(_rooms(e_w, e_c), -(GAIN - 1), model, max_flow)
        if rec.status != "change":
            assert rec.params_new == {}
            continue
        seen += 1
        new = {**model.params, **rec.params_new}
        for k, value in rec.params_new.items():
            spec = model.spec(k)
            assert abs(value - model.params[k]) <= spec.max_change + 1e-6
            assert spec.minimum <= value <= spec.maximum
        if max_flow is not None:
            for t in (5.0, -10.0, model.coldest()):
                assert model.vl(t, new) <= max(max_flow, model.vl(t)) + 1e-6
        # in the right direction and really better
        mean = (e_w + e_c) / 2
        if abs(mean) >= 0.3:
            assert (rec.d_warm + rec.d_cold) / 2 * -mean > -0.3 * abs(mean)
        want = (-e_w * GAIN, -e_c * GAIN)
        before = (want[0] ** 2 + want[1] ** 2) ** 0.5
        after = ((want[0] - rec.d_warm) ** 2 + (want[1] - rec.d_cold) ** 2) ** 0.5
        assert (before - after) / 2**0.5 / GAIN >= MIN_GAIN - 0.05
    assert seen > 50


def test_values_at_the_end_of_the_range():
    # offset at +10: the design temperature helps instead
    model = BuderusCurve({"design": 50.0, "offset": 10.0})
    rec = recommend(_rooms(-1.0, -1.0), -1.0, model, 80)
    assert rec.status == "change" and rec.d_warm > 0 and rec.d_cold > 0
    # both at the end: say so instead of "the curve fits"
    model = ViessmannCurve({"slope": 3.5, "level": 40.0})
    rec = recommend(_rooms(-1.0, -1.0), -1.0, model, None)
    assert rec.status == "param_limit"
    assert rec.params_new == {}


def test_maximum_flow_at_the_coldest_point_of_the_curve():
    model = PointsCurve({"t_cold": -15.0, "vl_cold": 56.0})
    rec = recommend(_rooms(0.0, -1.5), -1.0, model, 55)
    assert model.vl(-15, {**model.params, **rec.params_new}) <= 56


def test_neighbouring_steps_do_not_alternate():
    """Within half a step of the target nothing is recommended."""
    model = ViessmannCurve({"slope": 1.2, "level": 1.0})
    assert recommend(_rooms(-0.31, -0.31), -4.0, model, None).status == "change"
    assert recommend(_rooms(-0.31, 0.0), -0.5, model, None).status == "ok"


def test_history_is_remembered_beyond_the_recorder():
    end = START + timedelta(days=60)
    settled = end - timedelta(days=2)
    old, recent = START + timedelta(days=30), end - timedelta(hours=5)
    fresh = {old.timestamp(): 1.0, recent.timestamp(): 0.5}
    merged, stored = merge_history({}, fresh, START, settled)
    assert merged == fresh
    assert stored == {str(old.timestamp()): 1.0}  # recent hours may still change
    # later the recorder has purged the old states
    merged, again = merge_history(stored, {}, START, settled)
    assert merged == {old.timestamp(): 1.0}
    assert again == stored
    # out of the analysis period: forgotten
    assert merge_history(stored, {}, old + timedelta(hours=1), settled) == ({}, {})


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        ("EURct/kWh", (0.01, "energy")),
        ("ct./kWh", (0.01, "energy")),
        ("c€/kWh", (0.01, "energy")),
        ("snt/kWh", (0.01, "energy")),
        ("EUR/Smc", (1.0, "volume")),
        ("EUR/t", (0.001, "mass")),
        ("EUR/kWh", (1.0, "energy")),
        ("CHF/kWh", (1.0, "energy")),
        ("EUR/month", None),
    ],
)
def test_price_units(unit: str, expected: tuple | None) -> None:
    assert price_unit(unit) == expected
