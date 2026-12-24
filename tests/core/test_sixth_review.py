"""Advice about the measured rooms, too warm at the limit, new hot water meters."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from analysis.building import analyse_building
from analysis.curves import BuderusCurve, ViessmannCurve
from analysis.data import DayRecord
from analysis.recommendation import recommend
from analysis.rooms import RoomConfig, RoomResult


def _rooms(x_min: float, x_max: float, *ends: tuple[float, float]):
    """Rooms off by (at x_min, at +5 °C)."""
    out = []
    for i, (cold, warm) in enumerate(ends):
        slope = (warm - cold) / (5 - x_min)
        out.append(
            RoomResult(
                config=RoomConfig(str(i), f"r{i}"),
                n=300,
                mean=21 + warm - 5 * slope,
                slope=slope,
                intercept=21 + warm - 5 * slope,
                quality="good",
                x_min=x_min,
                x_max=x_max,
            )
        )
    return out


def test_no_advice_that_warms_rooms_that_are_too_warm():
    model = BuderusCurve({"design": 39, "footpoint": 21, "offset": 0, "t_design": -14})
    rooms = _rooms(-1.8, 13.3, (1.14, -0.35), (1.84, 0.49), (1.99, 0.62))
    rec = recommend(rooms, -model.slope_abs(), model, None)
    assert rec.reasons[0] == "too_warm"
    new = {**model.params, **rec.params_new}
    for t in (-1.8, 5.0):
        assert model.vl(t, new) - model.vl(t) < 0.15


@pytest.mark.parametrize(
    ("params", "ends", "reason", "sign"),
    [
        ({"slope": 1.1, "level": 2}, ((-0.26, -0.95), (-0.23, -0.96)), "too_cold", 1),
        ({"slope": 0.7, "level": 3}, ((0.33, 0.95), (0.34, 1.04)), "too_warm", -1),
    ],
)
def test_reason_and_direction_follow_the_measured_rooms(params, ends, reason, sign):
    model = ViessmannCurve(params)
    rec = recommend(_rooms(-1.0, 11.0, *ends), -model.slope_abs(), model, None)
    assert rec.status == "change" and rec.reasons[0] == reason
    assert rec.d_warm * sign > 0 and rec.d_cold * sign > 0
    assert rec.cost_pct * sign > 0


def test_warm_rooms_are_never_told_too_cool_at_the_maximum_flow():
    model = ViessmannCurve({"slope": 1.7, "level": 6})
    rooms = _rooms(-5.1, 14.0, (0.0, 2.0), (0.02, 2.05))
    rec = recommend(rooms, -model.slope_abs(), model, model.vl(-10))
    assert rec.status != "flow_limit"
    assert rec.reasons[0] == "too_warm"


def test_new_hot_water_meter_keeps_the_building_model():
    def days(metered: int) -> list[DayRecord]:
        out = []
        for i in range(90):
            t = 8 - 12 * (i % 30) / 30
            out.append(
                DayRecord(
                    day=date(2026, 10, 1) + timedelta(days=i),
                    t_out=t,
                    hours=24,
                    heat_heating=None,
                    elec_heating=None,
                    heat_dhw=6.0 if i >= 90 - metered else None,
                    elec_dhw=None,
                    fuel=(16 - t) * 5 + 7,
                )
            )
        return out

    for metered in (0, 2, 4, 90):
        result = analyse_building(days(metered), "condensing")
        assert result is not None and result.fit.n > 80


def test_a_shift_comes_before_a_slope_that_hardly_helps():
    model = ViessmannCurve({"slope": 1.8, "level": 6})
    rec = recommend(_rooms(2.0, 14.0, (1.0, 1.6), (1.0, 1.6)), -model.slope_abs(), model, None)
    assert rec.status == "change" and rec.reasons[0] == "too_warm"
    assert rec.d_warm < -0.8 and rec.cost_pct < 0


def test_no_saving_promised_for_a_step_that_costs_more():
    rec = recommend(_rooms(-3.5, 12.0, (-0.25, 0.88)), -1.0, None, None)
    assert rec.status == "change" and rec.cost_pct > 0
    assert rec.reasons[0] == "slope"
