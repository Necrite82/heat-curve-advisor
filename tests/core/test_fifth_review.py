"""Money units, suggestions, broken sensors, warm summers and mixed deviations."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from analysis.costs import price_unit
from analysis.curves import BuderusCurve
from analysis.data import drop_outdoor_faults
from analysis.engine import AnalysisConfig, run_analysis
from analysis.overrides import analyse_param_history
from analysis.recommendation import recommend
from analysis.rooms import RoomConfig
from analysis.suggest import EntityInfo, suggest, suggest_rooms

from .synthetic import START, make_hours
from .test_fourth_review import _room

ROOMS = [RoomConfig("a", "A"), RoomConfig("b", "B"), RoomConfig("c", "C")]


@pytest.mark.parametrize(
    "unit",
    ["ct/kWh", "cts/kWh", "€c/kWh", "ct €/kWh", "EURct/kWh", "US¢/kWh", "ct per kWh", "øre/kWh"],
)
def test_cents_in_every_spelling(unit):
    assert price_unit(unit) == (0.01, "energy")


def test_money_and_what_is_none():
    for unit in ("EUR/kWh", "€/kWh", "Kč/kWh", "CHF/kWh", "R$/kWh"):
        assert price_unit(unit) == (1.0, "energy")
    assert price_unit("EUR") == (1.0, None)
    assert price_unit("ct") == (0.01, None)
    assert price_unit(None) == (1.0, None)
    for unit in ("W", "%", "°C", "kWh", "W/m³"):
        assert price_unit(unit) is None


def _temp(entity_id: str, name: str = "", **kw) -> EntityInfo:
    return EntityInfo(entity_id, name, "temperature", "°C", "measurement", **kw)


def _energy(entity_id: str, name: str = "") -> EntityInfo:
    return EntityInfo(entity_id, name, "energy", "kWh", "total_increasing")


def test_limits_and_hot_water_are_no_suggestion():
    found = suggest(
        [
            _temp("sensor.flow_set_max"),
            _temp("sensor.min_flow_target"),
            _temp("sensor.flow_target"),
            _energy("sensor.heat_energy_hot_water", "Heating hot water"),
            _energy("sensor.heat_meter", "Heating heat"),
            EntityInfo("binary_sensor.fridge_compressor", "", None, None, None),
            EntityInfo("binary_sensor.compressor_fault", "", None, None, None),
            EntityInfo("binary_sensor.compressor", "", None, None, None),
        ]
    )
    assert [c[0] for c in found["flow_target"]] == ["sensor.flow_target"]
    assert "sensor.heat_energy_hot_water" not in [c[0] for c in found["heat_heating"]]
    assert [c[0] for c in found["compressor"]] == ["binary_sensor.compressor"]


def test_machine_temperatures_are_no_rooms():
    rooms = suggest_rooms(
        [
            _temp("sensor.living_temperature", area="living", value=21.0),
            _temp("sensor.supply_temperature", area="cellar", value=22.0),
            _temp("sensor.hot_gas", area="garage", value=21.0),
            _temp("sensor.tank", area="utility", value=48.0),
        ]
    )
    assert rooms == ["sensor.living_temperature"]


def test_outdoor_faults_are_dropped():
    hours = make_hours(days=3)
    hours[30] = replace(hours[30], t_out=-127.0)
    hours[31] = replace(hours[31], t_out=85.0)
    drop_outdoor_faults(hours)
    assert hours[30].t_out is None and hours[31].t_out is None
    temps = [h.t_out for h in hours if h.t_out is not None]
    assert temps and min(temps) > -50 and max(temps) < 55


def test_summer_without_heat_gives_no_recommendation():
    hours = [
        replace(h, t_out=22.0, t_out_damped=22.0, flow_target=20.0, heat_heating=0.0)
        for h in make_hours(days=20)
    ]
    result = run_analysis(hours, AnalysisConfig(rooms=ROOMS), START + timedelta(days=20))
    assert result.recommendation.status == "insufficient_data"


def test_too_cool_in_frost_and_too_warm_when_mild():
    """Rooms off in opposite directions call for another slope."""
    model = BuderusCurve({"design": 55, "footpoint": 25, "offset": 0, "t_design": -10})
    rooms = [_room("A", 0.0, slope=0.15), _room("B", 0.0, slope=0.15)]
    rec = recommend(rooms, -1.0, model, 75.0)
    assert rec.status == "change"
    assert rec.kind == "steeper"
    assert rec.reasons[0] == "mixed"
    assert rec.d_cold > 0 > rec.d_warm


def test_long_histories_stay_fast():
    changes = [(START + timedelta(minutes=10 * i), 55.0 + i % 2) for i in range(20000)]
    lasting, _ = analyse_param_history(changes, START, START + timedelta(days=150))
    assert len(lasting) <= 1
