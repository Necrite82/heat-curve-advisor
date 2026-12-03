"""Other heat sources: boilers, district heating, ground source heat pumps."""

from __future__ import annotations

from datetime import timedelta

import pytest

from analysis.advice import build_advice
from analysis.building import analyse_building
from analysis.data import aggregate_days
from analysis.efficiency import analyse_efficiency
from analysis.engine import AnalysisConfig, run_analysis
from analysis.rooms import RoomConfig
from analysis.sources import fuel_factor, profile, spread_band

from .synthetic import START, make_hours

ROOMS = [
    RoomConfig("a", "Room A", target=21.0),
    RoomConfig("b", "Room B", target=21.0),
    RoomConfig("c", "Room C", target=21.0),
]
NOW = START + timedelta(days=40)


def boiler_hours(return_offset: float = 10.0, efficiency: float = 0.92):
    """Gas boiler: fuel (kWh) instead of electricity, no heat meter."""
    hours = make_hours()
    for h in hours:
        heat = (h.heat_heating or 0.0) + (h.heat_dhw or 0.0)
        h.fuel = heat / efficiency
        h.heat_heating = None
        h.heat_dhw = None
        if h.flow_target is not None:
            h.flow_actual = h.flow_target
            h.return_temp = h.flow_target - return_offset
    return hours


def test_profiles_and_bands():
    assert profile("condensing").cost_per_k == pytest.approx(0.01)
    assert profile(None).cost_per_k == pytest.approx(0.025)
    assert spread_band("air_hp", "underfloor") == (3.0, 6.0)
    assert spread_band("district", "radiators") == (15.0, None)
    assert fuel_factor("m³") == 10.0 and fuel_factor("kWh") == 1.0


def test_building_from_fuel_is_estimated_and_close():
    reference = analyse_building(aggregate_days(make_hours()))
    hours = boiler_hours()
    # a heat pump setting ignores the fuel meter
    assert analyse_building(aggregate_days(hours), "air_hp") is None
    res = analyse_building(aggregate_days(hours), "condensing", fuel_efficiency=0.92)
    assert res is not None and res.estimated
    assert res.heat_loss_kw_per_k == pytest.approx(reference.heat_loss_kw_per_k, rel=0.1)


def test_boiler_efficiency_with_heat_meter():
    hours = make_hours()
    for h in hours:
        h.fuel = ((h.heat_heating or 0.0) + (h.heat_dhw or 0.0)) / 0.9
    eff = analyse_efficiency(aggregate_days(hours), hours, "condensing")
    assert eff.seasonal_efficiency == pytest.approx(0.9, abs=0.01)
    assert eff.cop is None and eff.cost_per_k is None


def test_condensing_return_too_high_advice():
    hours = boiler_hours(return_offset=-12.0)  # return above the flow: always > 55 °C
    for h in hours:
        if h.return_temp is not None:
            h.return_temp = 60.0
    res = run_analysis(
        hours, AnalysisConfig(rooms=ROOMS, max_flow=75, heat_source="condensing"), NOW
    )
    keys = {a.key for a in build_advice(res)}
    assert "condensing_return_high" in keys
    assert res.recommendation.cost_source == "rule"


def test_condensing_low_return_no_advice():
    hours = boiler_hours(return_offset=15.0)
    res = run_analysis(
        hours, AnalysisConfig(rooms=ROOMS, max_flow=75, heat_source="condensing"), NOW
    )
    assert "condensing_return_high" not in {a.key for a in build_advice(res)}
    assert res.efficiency.below_limit_share == pytest.approx(1.0)


def test_district_small_spread_and_high_return():
    hours = make_hours()
    for h in hours:
        if h.flow_target is not None:
            h.flow_actual = h.flow_target + 20
            h.return_temp = h.flow_actual - 6.0
    res = run_analysis(hours, AnalysisConfig(rooms=ROOMS, max_flow=90, heat_source="district"), NOW)
    keys = {a.key for a in build_advice(res)}
    assert {"spread_low", "district_return_high"} <= keys


def test_underfloor_heat_pump_small_spread_is_fine():
    hours = make_hours()
    for h in hours:
        if h.flow_target is not None:
            h.flow_actual = h.flow_target
            h.return_temp = h.flow_target - 3.5
    radiators = run_analysis(hours, AnalysisConfig(rooms=ROOMS, max_flow=65), NOW)
    underfloor = run_analysis(
        hours, AnalysisConfig(rooms=ROOMS, max_flow=65, emitter="underfloor"), NOW
    )
    assert "spread_low" in {a.key for a in build_advice(radiators)}
    assert "spread_low" not in {a.key for a in build_advice(underfloor)}


def test_ground_source_needs_brine_temperature():
    hours = make_hours()
    for h in hours:
        brine = 4.0
        h.source_temp = brine
        if h.flow_target is not None:
            h.flow_actual = h.flow_target
        lift = (h.flow_target or 30.0) - brine
        h.elec_heating = (h.heat_heating or 0.0) / (8.0 - 0.1 * lift) if h.heat_heating else 0.0
    eff = analyse_efficiency(aggregate_days(hours), hours, "ground_hp")
    # constant brine: COP depends on the flow only, which the fit recognises
    assert eff.cost_per_k is not None
    for h in hours:
        h.source_temp = None
    eff = analyse_efficiency(aggregate_days(hours), hours, "ground_hp")
    assert eff.cost_per_k is None


def test_design_outdoor_used_for_max_flow_advice():
    hours = make_hours()
    res = run_analysis(hours, AnalysisConfig(rooms=ROOMS, max_flow=58), NOW)
    t_max = res.curve.t_max_flow
    keys_cold = {a.key for a in build_advice(res, t_design=t_max - 2)}
    keys_mild = {a.key for a in build_advice(res, t_design=t_max + 2)}
    assert "max_flow_reached" in keys_cold
    assert "max_flow_reached" not in keys_mild
