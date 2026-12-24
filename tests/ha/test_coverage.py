"""Broader Home Assistant tests: statistics, costs, options flow, reconfigure, errors."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import math
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant import config_entries
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service
from pytest_homeassistant.components.recorder.common import (
    async_wait_recording_done,
)
from test_integration import CONFIG, ENERGY, TEMP, _states

from custom_components.heat_curve_advisor import _removal_message
from custom_components.heat_curve_advisor.analysis.data import HourRecord
from custom_components.heat_curve_advisor.analysis.recommendation import Recommendation
from custom_components.heat_curve_advisor.const import DOMAIN
from custom_components.heat_curve_advisor.coordinator import (
    HeatCurveCoordinator,
    on_fractions,
    short_hash,
)
from custom_components.heat_curve_advisor.costs import CostTracker, energy_dashboard
from custom_components.heat_curve_advisor.settings import validate
from custom_components.heat_curve_advisor.virtual import VirtualRoomManager, kept_info

POWER = {"device_class": "power", "unit_of_measurement": "W", "state_class": "measurement"}
FULL = {
    **CONFIG,
    "outdoor_damped": "sensor.thermostat_dampedoutdoortemp",
    "flow_actual": "sensor.flow_actual",
    "return_temp": "sensor.return_temp",
    "heat_heating": "sensor.heat_heating",
    "elec_heating": "sensor.elec_heating",
    "heat_dhw": "sensor.heat_dhw",
    "elec_dhw": "sensor.elec_dhw",
    "flag_entities": ["binary_sensor.dhw"],
    "compressor": "binary_sensor.compressor",
    "sun": "sensor.pv_power",
    "power": "sensor.hp_power",
    "price_source": "entity",
    "price_entity": "sensor.price",
    "pv_share": True,
    "rooms": {
        "sensor.room_1": {"name": "Room 1", "target": 21, "weight": 1, "extra_heat": False},
        "sensor.room_2": {"name": "Room 2", "target": 20, "weight": 1, "extra_heat": False},
        "sensor.room_3": {"name": "Room 3", "target": 21, "weight": 1, "extra_heat": False},
    },
    "data_from": "2020-01-01 00:00:00",
}


def _meta(entity_id: str, kind: str) -> dict:
    if kind == "energy":
        return {
            "mean_type": StatisticMeanType.NONE,
            "has_sum": True,
            "name": None,
            "source": "recorder",
            "statistic_id": entity_id,
            "unit_class": "energy",
            "unit_of_measurement": "kWh",
        }
    unit, unit_class = ("W", "power") if kind == "power" else ("°C", "temperature")
    return {
        "mean_type": StatisticMeanType.ARITHMETIC,
        "has_sum": False,
        "name": None,
        "source": "recorder",
        "statistic_id": entity_id,
        "unit_class": unit_class,
        "unit_of_measurement": unit,
    }


def _known(hass: HomeAssistant, *entry_ids: str) -> None:
    """Repair issues can only be linked to an entry Home Assistant knows."""
    for entry_id in entry_ids:
        MockConfigEntry(domain=DOMAIN, entry_id=entry_id, data=CONFIG).add_to_hass(hass)


async def _import_history(hass: HomeAssistant, days: int = 12) -> None:
    """Hourly statistics of a synthetic heat pump house for the last days."""
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    series: dict[str, list[dict]] = {}
    sums: dict[str, float] = {}

    def mean(eid: str, ts, value: float) -> None:
        series.setdefault(eid, []).append({"start": ts, "mean": value, "min": value, "max": value})

    def energy(eid: str, ts, value: float) -> None:
        sums[eid] = sums.get(eid, 0.0) + value
        series.setdefault(eid, []).append({"start": ts, "sum": sums[eid], "state": sums[eid]})

    ts = start
    i = 0
    while ts < end:
        day = i // 24
        local_hour = dt_util.as_local(ts).hour
        t = 6.0 - 8.0 * day / days + 2.5 * math.sin((local_hour - 9) / 24 * 2 * math.pi)
        flow = 48.5 - 0.9 * t
        dhw = local_hour in (1, 18)
        mean("sensor.boiler_outdoortemp", ts, t)
        mean("sensor.thermostat_dampedoutdoortemp", ts, t)
        mean("sensor.thermostat_hc1_targetflowtemp", ts, 60.0 if dhw else flow)
        mean("sensor.flow_actual", ts, flow)
        mean("sensor.return_temp", ts, flow - 4.0)
        mean("sensor.room_1", ts, 21.0 + 0.2 * t)
        mean("sensor.room_2", ts, 19.0 + 0.05 * t)
        mean("sensor.room_3", ts, 22.0)
        sunny = 9 <= local_hour <= 15 and day % 2 == 0
        mean("sensor.pv_power", ts, 1500.0 if sunny else 0.0)
        heat = max(0.0, 0.27 * (18.0 - t))
        elec = heat / (7.5 - 0.1 * (flow - t))
        energy("sensor.heat_heating", ts, 0.0 if dhw else heat)
        energy("sensor.elec_heating", ts, 0.0 if dhw else elec)
        energy("sensor.heat_dhw", ts, 2.0 if dhw else 0.0)
        energy("sensor.elec_dhw", ts, 0.8 if dhw else 0.0)
        energy("sensor.grid_import", ts, 0.6)
        energy("sensor.grid_export", ts, 0.3 if sunny else 0.0)
        energy("sensor.pv_energy", ts, 1.5 if sunny else 0.0)
        energy("sensor.bat_out", ts, 0.1)
        energy("sensor.bat_in", ts, 0.1)
        ts += timedelta(hours=1)
        i += 1
    for eid, rows in series.items():
        kind = (
            "energy"
            if eid.startswith(("sensor.heat_", "sensor.elec_", "sensor.grid_", "sensor.pv_e"))
            or eid.startswith("sensor.bat_")
            else "power"
            if eid == "sensor.pv_power"
            else "temp"
        )
        async_import_statistics(hass, _meta(eid, kind), rows)
    await async_wait_recording_done(hass)


def _more_states(hass: HomeAssistant) -> None:
    _states(hass)
    for eid in ("sensor.flow_actual", "sensor.return_temp", "sensor.room_3"):
        hass.states.async_set(eid, "40", TEMP)
    for eid in ("sensor.heat_heating", "sensor.elec_heating", "sensor.heat_dhw", "sensor.elec_dhw"):
        hass.states.async_set(eid, "100", ENERGY)
    hass.states.async_set("sensor.pv_power", "0", POWER)
    hass.states.async_set("sensor.hp_power", "1200", POWER)
    hass.states.async_set("binary_sensor.dhw", "on")
    hass.states.async_set("binary_sensor.compressor", "on")


PREFS = {
    "tariffs": [],
    "import": ["sensor.grid_import"],
    "export": ["sensor.grid_export"],
    "solar": ["sensor.pv_energy"],
    "battery_out": ["sensor.bat_out"],
    "battery_in": ["sensor.bat_in"],
}


async def test_full_analysis_with_statistics_and_costs(hass: HomeAssistant, freezer) -> None:
    """Real statistics: building, curve, rooms, efficiency, cycling, sun and costs."""
    now = dt_util.utcnow()
    # price and a lasting curve change recorded in the past
    freezer.move_to(now - timedelta(days=13))
    hass.states.async_set("sensor.price", "0.30", {"unit_of_measurement": "EUR/kWh"})
    hass.states.async_set("number.hc1_designtemp", "54", {"min": 30, "max": 90, "step": 1})
    hass.states.async_set("binary_sensor.compressor", "off")
    await async_wait_recording_done(hass)
    freezer.move_to(now - timedelta(days=5))
    hass.states.async_set("number.hc1_designtemp", "55", {"min": 30, "max": 90, "step": 1})
    hass.states.async_set("binary_sensor.compressor", "on")
    await async_wait_recording_done(hass)
    freezer.move_to(now - timedelta(days=2))
    hass.states.async_set("binary_sensor.compressor", "off")
    hass.states.async_set("binary_sensor.compressor", "on")
    await async_wait_recording_done(hass)
    freezer.move_to(now)
    _more_states(hass)
    await _import_history(hass)

    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=FULL)
    entry.add_to_hass(hass)
    with patch(
        "custom_components.heat_curve_advisor.costs.energy_dashboard",
        AsyncMock(return_value=PREFS),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data
        res = coordinator.data
        assert res.building is not None
        assert res.curve is not None
        assert res.rooms
        assert res.efficiency is not None and res.efficiency.cop is not None
        assert res.efficiency.starts_per_day is not None
        assert coordinator.today_energy["heating"] is not None
        assert coordinator.heating_per_day is not None
        assert coordinator.changes  # the lasting change of the design temperature
        if not coordinator.costs.hours:  # right after local midnight: book older hours
            coordinator.costs.costs_from = (now - timedelta(hours=6)).isoformat()
            await coordinator.async_refresh()
        info = coordinator.costs.summary(coordinator.conf)
        assert info["configured"] is True
        assert coordinator.costs.hours, "costs booked from the price history"
        assert coordinator.costs.last_share is not None
        # a second refresh books nothing twice
        before = dict(coordinator.costs.hours)
        await coordinator.async_refresh()
        assert all(coordinator.costs.hours[k] == v for k, v in before.items())
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_energy_dashboard_formats(hass: HomeAssistant) -> None:
    """Current and legacy grid formats of the Energy dashboard are read."""
    current = {
        "energy_sources": [
            {
                "type": "grid",
                "stat_energy_from": "sensor.imp",
                "stat_energy_to": "sensor.exp",
                "entity_energy_price": "sensor.price",
                "number_energy_price": None,
            },
            {"type": "solar", "stat_energy_from": "sensor.pv"},
            {"type": "battery", "stat_energy_from": "sensor.out", "stat_energy_to": "sensor.in"},
        ]
    }
    legacy = {
        "energy_sources": [
            {
                "type": "grid",
                "flow_from": [
                    {
                        "stat_energy_from": "sensor.imp",
                        "entity_energy_price": None,
                        "number_energy_price": 0.31,
                    }
                ],
                "flow_to": [{"stat_energy_to": "sensor.exp"}],
            }
        ]
    }
    target = "homeassistant.components.energy.data.async_get_manager"
    with patch(target, AsyncMock(return_value=SimpleNamespace(data=current))):
        out = await energy_dashboard(hass)
    assert out["tariffs"][0]["entity"] == "sensor.price"
    assert out["import"] == ["sensor.imp"] and out["export"] == ["sensor.exp"]
    assert out["solar"] == ["sensor.pv"]
    assert out["battery_out"] == ["sensor.out"] and out["battery_in"] == ["sensor.in"]
    with patch(target, AsyncMock(return_value=SimpleNamespace(data=legacy))):
        out = await energy_dashboard(hass)
    assert out["tariffs"] == [{"meter": "sensor.imp", "entity": None, "number": 0.31}]
    with patch(target, AsyncMock(side_effect=RuntimeError("no energy"))):
        out = await energy_dashboard(hass)
    assert out["import"] == [] and out["tariffs"] == []
    with patch(target, AsyncMock(return_value=SimpleNamespace(data={"new_format": []}))):
        out = await energy_dashboard(hass)
    assert out["import"] == []
    assert (await energy_dashboard(hass, "biomass"))["tariffs"] == []


async def test_cost_tracker_edge_cases(hass: HomeAssistant) -> None:
    """Price sources none/energy, unreadable price, statistic write failure."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    tracker = entry.runtime_data.costs
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)

    await tracker.async_update([], {"price_source": "none"}, end, 1.0)
    assert tracker.summary({})["configured"] is False

    hass.states.async_set("sensor.bad_price", "abc")
    hass.states.async_set("sensor.nan_price", "nan")
    hass.states.async_set("sensor.ct_price", "30", {"unit_of_measurement": "ct/kWh"})

    def current(entity=None, number=None):
        return tracker._current_price([{"meter": None, "entity": entity, "number": number}])

    assert current("sensor.bad_price") is None
    assert current("sensor.nan_price") is None
    assert current("sensor.missing") is None
    assert current("sensor.ct_price") == 0.3
    assert current(number=0.2) == 0.2
    hass.states.async_set("sensor.monthly", "30", {"unit_of_measurement": "EUR/month"})
    await tracker.async_update(
        [], {"price_source": "entity", "price_entity": "sensor.monthly"}, end, 1.0
    )
    assert tracker.price_now is None

    with patch(
        "custom_components.heat_curve_advisor.costs.energy_dashboard",
        AsyncMock(
            return_value={
                **PREFS,
                "tariffs": [{"meter": "sensor.grid_import", "entity": None, "number": 0.25}],
            }
        ),
    ):
        await tracker.async_update([], {"price_source": "energy"}, end, 1.0)
    assert tracker.price_now == 0.25

    with patch(
        "custom_components.heat_curve_advisor.costs.async_add_external_statistics",
        side_effect=RuntimeError("recorder busy"),
    ):
        tracker._write_statistics([{"start": end, "sum": 1.0, "state": 1.0}])
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_on_fractions() -> None:
    """Share of each hour a binary entity was on."""
    t0 = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    states = [
        SimpleNamespace(last_changed=t0, state="on"),
        SimpleNamespace(last_changed=t0 + timedelta(minutes=30), state="off"),
        SimpleNamespace(last_changed=t0 + timedelta(minutes=90), state="on"),
    ]
    out = on_fractions(states, t0, t0 + timedelta(hours=3))
    assert out[t0.timestamp()] == 0.5
    assert out[(t0 + timedelta(hours=1)).timestamp()] == 0.5
    assert out[(t0 + timedelta(hours=2)).timestamp()] == 1.0
    assert on_fractions([], t0, t0 + timedelta(hours=1)) == {}


async def test_validate_reports_every_problem(hass: HomeAssistant) -> None:
    """The settings page gets a clear error for each wrong field."""
    _states(hass)
    hass.states.async_set("switch.x", "on")
    conf, errors = validate(
        hass,
        {
            "outdoor": "switch.x",
            "flow_target": "sensor.missing",
            "emitter": "lava",
            "max_flow": "hot",
            "curve_model": "magic",
            "heat_source": "unicorn",
            "price_source": "gold",
            "rooms": {},
            "virtual_write": True,
            "lookback_days": 5000,
            "price_fixed": None,
        },
    )
    assert errors["outdoor"] == "wrong_type"
    assert errors["flow_target"] == "unknown_entity"
    assert errors["emitter"] == "invalid"
    assert errors["max_flow"] == "not_a_number"
    assert errors["curve_model"] == "invalid"
    assert errors["heat_source"] == "invalid"
    assert errors["price_source"] == "invalid"
    assert errors["rooms"] == "required"
    assert errors["lookback_days"] == "out_of_range"
    assert errors["virtual_rooms"] == "required"
    assert errors["virtual_target"] == "required"
    assert errors["virtual_accept_risk"] == "accept_required"

    _, errors = validate(hass, {**CONFIG, "price_source": "entity"})
    assert errors["price_entity"] == "required"
    _, errors = validate(hass, {**CONFIG, "price_source": "fixed"})
    assert errors["price_fixed"] == "required"
    conf, errors = validate(
        hass,
        {
            **CONFIG,
            "flag_entities": ["switch.x", "sensor.room_1"],
            "compressor": "switch.x",
            "fuel": "sensor.boiler_nrgsuppheating",
            "fuel_factor": 10,
            "source_temp": "sensor.room_2",
            "power": "sensor.room_2",
            "virtual_rooms": ["sensor.room_1"],
            "virtual_stop_value": -1,
            "data_from": "2026-12-01 00:00:00",
        },
    )
    assert errors == {"flags.1": "wrong_type"}
    assert conf["flag_entities"] == ["switch.x"]
    assert conf["virtual_stop_value"] == -1


async def _menu(hass, flow_id, choice):
    return await hass.config_entries.options.async_configure(flow_id, {"next_step_id": choice})


async def test_options_flow_all_steps(hass: HomeAssistant) -> None:
    """Walk through every options step, including the guided removal."""
    _states(hass)
    hass.states.async_set("sensor.no_stats", "3", {"unit_of_measurement": "°C"})
    async_mock_service(hass, "number", "set_value")
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    options = hass.config_entries.options

    result = await options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    assert result["type"] is FlowResultType.MENU

    result = await _menu(hass, flow_id, "general")
    result = await options.async_configure(flow_id, {"outdoor": "sensor.no_stats"})
    assert result["errors"] == {"outdoor": "no_statistics"}
    result = await options.async_configure(flow_id, {"outdoor": "sensor.boiler_outdoortemp"})
    assert result["type"] is FlowResultType.MENU

    result = await _menu(hass, flow_id, "circuit")
    circuit = {
        "heat_source": "air_hp",
        "design_outdoor": -12,
        "emitter": "radiators",
        "flow_target": "sensor.thermostat_hc1_targetflowtemp",
        "max_flow": 60,
        "curve_model": "buderus",
    }
    result = await options.async_configure(flow_id, circuit)
    assert result["step_id"] == "curve"
    result = await options.async_configure(
        flow_id, {"design": 55, "footpoint": 25, "offset": 1, "t_design": -10}
    )
    assert result["type"] is FlowResultType.MENU

    result = await _menu(hass, flow_id, "energy")
    result = await options.async_configure(
        flow_id, {"price_source": "fixed", "price_fixed": 0.3, "pv_share": False}
    )
    assert result["type"] is FlowResultType.MENU

    result = await _menu(hass, flow_id, "rooms")
    result = await options.async_configure(flow_id, {"rooms": ["sensor.room_1", "sensor.room_2"]})
    assert result["step_id"] == "room"
    result = await options.async_configure(
        flow_id, {"target": 21, "weight": 1, "extra_heat": False}
    )
    result = await options.async_configure(flow_id, {"target": 20, "weight": 1, "extra_heat": True})
    assert result["type"] is FlowResultType.MENU

    result = await _menu(hass, flow_id, "advanced")
    result = await options.async_configure(
        flow_id,
        {
            "lookback_days": 30,
            "night_start": 22,
            "night_end": 6,
            "max_valid_room": 24,
            "advice_repairs": False,
        },
    )
    assert result["type"] is FlowResultType.MENU

    result = await _menu(hass, flow_id, "virtual")
    result = await options.async_configure(
        flow_id, {"virtual_write": True, "virtual_accept_risk": False}
    )
    assert result["errors"] == {"virtual_accept_risk": "accept_required"}
    result = await options.async_configure(
        flow_id, {"virtual_write": True, "virtual_accept_risk": True}
    )
    assert result["errors"] == {"virtual_target": "target_required"}
    result = await options.async_configure(
        flow_id, {"virtual_write": False, "virtual_accept_risk": False}
    )
    assert result["type"] is FlowResultType.MENU

    result = await _menu(hass, flow_id, "baseline")
    result = await options.async_configure(flow_id, {"renew": True, "confirm": False})
    assert result["errors"] == {"confirm": "confirm_required"}
    result = await options.async_configure(flow_id, {"renew": True, "confirm": True})
    assert result["type"] is FlowResultType.MENU

    hass.states.async_set("number.hc1_designtemp", "58", {"min": 30, "max": 90, "step": 1})
    result = await _menu(hass, flow_id, "restore")
    result = await options.async_configure(flow_id, {"confirm": False})
    assert result["errors"] == {"confirm": "confirm_required"}
    result = await options.async_configure(flow_id, {"confirm": True})
    assert result["step_id"] == "restore_result"
    result = await options.async_configure(flow_id, {})
    assert result["type"] is FlowResultType.MENU
    assert "undo_restore" in result["menu_options"]

    result = await _menu(hass, flow_id, "undo_restore")
    assert result["step_id"] == "undo_restore"
    result = await options.async_configure(flow_id, {"confirm": False})
    assert result["errors"] == {"confirm": "confirm_required"}

    result = await options.async_init(entry.entry_id)
    flow_id = result["flow_id"]
    result = await _menu(hass, flow_id, "remove")
    result = await options.async_configure(flow_id, {"choice": "keep"})
    assert result["step_id"] == "remove_done"
    result = await options.async_configure(flow_id, {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["virtual_write"] is False
    await hass.async_block_till_done()

    result = await options.async_init(entry.entry_id)
    result = await _menu(hass, result["flow_id"], "finish")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_config_flow_checks_and_reconfigure(hass: HomeAssistant) -> None:
    """Sensors without statistics are refused; one entry per circuit; reconfigure."""
    _states(hass)
    hass.states.async_set("sensor.no_stats", "3", {"unit_of_measurement": "°C"})
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"name": "House", "outdoor": "sensor.no_stats"}
    )
    assert result["errors"] == {"outdoor": "no_statistics"}

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="House",
        data=CONFIG,
        unique_id="sensor.thermostat_hc1_targetflowtemp",
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"name": "House", "outdoor": "sensor.boiler_outdoortemp"}
    )
    assert result["step_id"] == "circuit"
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {
            "heat_source": "air_hp",
            "design_outdoor": -10,
            "emitter": "radiators",
            "flow_target": "sensor.thermostat_hc1_targetflowtemp",
            "max_flow": 60,
            "curve_model": "none",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"flow_target": "already_used"}

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    base = {
        "outdoor": "sensor.boiler_outdoortemp",
        "heat_source": "air_hp",
        "design_outdoor": -14,
        "emitter": "underfloor",
        "flow_target": "sensor.thermostat_hc1_targetflowtemp",
        "max_flow": 45,
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**base, "flow_actual": "sensor.no_stats"}
    )
    assert result["errors"] == {"flow_actual": "no_statistics"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], base)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["emitter"] == "underfloor"
    assert entry.data["design_outdoor"] == -14
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_switch_reports_write_failure(hass: HomeAssistant) -> None:
    """Turning automatic mode on with an unreachable controller raises a clear error."""
    _states(hass)
    hass.states.async_set("number.remote_temp", "0", {"min": -1, "max": 30})
    options = {
        **CONFIG,
        "virtual_rooms": ["sensor.room_1", "sensor.room_2"],
        "virtual_write": True,
        "virtual_accept_risk": True,
        "virtual_target": "number.remote_temp",
        "virtual_stop_value": -1,
    }
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    switch = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "switch"
    )
    calls = async_mock_service(hass, "number", "set_value")
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert calls
    hass.services.async_remove("number", "set_value")
    entry.runtime_data.virtual.last_written = None
    try:
        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    except HomeAssistantError as err:
        assert err.translation_key == "write_failed"
    else:
        raise AssertionError("expected HomeAssistantError")
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_panel_registration_with_frontend(hass: HomeAssistant) -> None:
    """With a web server and frontend the sidebar panel and static files are registered."""
    from custom_components.heat_curve_advisor import panel

    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    hass.config.components.add("frontend")
    with (
        patch.object(panel.panel_custom, "async_register_panel", AsyncMock()) as register,
        patch.object(panel.frontend, "async_remove_panel") as remove,
    ):
        await panel.async_setup_panel(hass)
        await panel.async_setup_panel(hass)  # second entry: nothing twice
        assert register.call_count == 1
        hass.http.async_register_static_paths.assert_called_once()
        gone = MockConfigEntry(domain=DOMAIN, title="Gone", data=CONFIG)
        other = MockConfigEntry(domain=DOMAIN, title="Other", data=CONFIG)
        other.add_to_hass(hass)
        panel.async_remove_panel_if_unused(hass, gone)
        remove.assert_not_called()  # another entry still needs it
        panel.async_remove_panel_if_unused(hass, other)
        remove.assert_called_once()


def test_removal_message_variants() -> None:
    """German and English texts for every removal situation."""
    entry = SimpleNamespace(title="House")
    baseline = {"curve_params": {"design": 55}, "entities": {"number.x": {"state": "1"}}}
    for lang in ("de", "en"):
        hass = SimpleNamespace(config=SimpleNamespace(language=lang))
        text, title = _removal_message(hass, entry, baseline, "file.json", {})
        assert "55" in text and "file.json" in text and title
        text, _ = _removal_message(
            hass,
            entry,
            baseline,
            None,
            {"active": True, "target": "number.remote", "stop_written": None, "last_written": 20.5},
        )
        assert "20.5" in text and "number.remote" in text
        text, _ = _removal_message(
            hass, entry, None, None, {"active": True, "target": "number.remote", "stop_written": -1}
        )
        assert "-1" in text
        text, _ = _removal_message(
            hass,
            entry,
            None,
            None,
            {"active": True, "target": "number.remote", "stop_value": -1, "last_written": 20.5},
        )
        assert "-1" in text and "20.5" in text


async def test_websocket_unknown_entry_and_stop_automatic(
    hass: HomeAssistant, hass_ws_client
) -> None:
    """Every page command answers not_found for an unknown entry; stop switches writing off."""
    _states(hass)
    hass.states.async_set("number.remote_temp", "0", {"min": -1, "max": 30})
    async_mock_service(hass, "number", "set_value")
    options = {
        **CONFIG,
        "virtual_rooms": ["sensor.room_1", "sensor.room_2"],
        "virtual_write": True,
        "virtual_accept_risk": True,
        "virtual_target": "number.remote_temp",
        "virtual_stop_value": -1,
    }
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    commands = [
        {"type": "heat_curve_advisor/config"},
        {"type": "heat_curve_advisor/update", "config": {}},
        {"type": "heat_curve_advisor/restore_preview"},
        {"type": "heat_curve_advisor/restore_apply", "actions": []},
        {"type": "heat_curve_advisor/stop_automatic"},
    ]
    for i, cmd in enumerate(commands, start=1):
        await client.send_json({"id": i, "entry_id": "nope", **cmd})
        msg = await client.receive_json()
        assert msg["success"] is False
        assert msg["error"]["code"] == "not_found"

    await client.send_json(
        {"id": 10, "type": "heat_curve_advisor/stop_automatic", "entry_id": entry.entry_id}
    )
    assert (await client.receive_json())["result"] == {"stopped": True, "kept": None}
    await hass.async_block_till_done()
    assert entry.options["virtual_write"] is False
    assert await hass.config_entries.async_unload(entry.entry_id)


VIRTUAL = {
    "rooms": {
        **CONFIG["rooms"],
        "sensor.room_2": {"name": "Room 2", "target": 21, "weight": 1, "extra_heat": False},
    },
    "virtual_rooms": ["sensor.room_1", "sensor.room_2"],
    "virtual_write": True,
    "virtual_accept_risk": True,
    "virtual_target": "number.remote_temp",
    "virtual_stop_value": -1,
}
LIMITS = {"min": -1, "max": 30, "step": 0.1}


def _controller(hass: HomeAssistant) -> list[float]:
    """A number entity that takes the written value (like a real controller)."""
    written: list[float] = []

    async def set_value(call) -> None:
        written.append(call.data["value"])
        hass.states.async_set("number.remote_temp", str(call.data["value"]), LIMITS)

    hass.states.async_set("number.remote_temp", "0", LIMITS)
    hass.services.async_register("number", "set_value", set_value)
    return written


async def _virtual_entry(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="House", data=CONFIG, options={**CONFIG, **VIRTUAL, **options}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _failed_write(hass: HomeAssistant) -> bool:
    return any(i[1].startswith("virtual_write_failed_") for i in ir.async_get(hass).issues)


async def test_virtual_unavailable_target_is_a_failure(hass: HomeAssistant) -> None:
    """Home Assistant skips unavailable entities silently: that is not "written"."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass)
    manager = entry.runtime_data.virtual
    assert manager.write_enabled is True  # right after the opt-in
    await manager._async_tick()
    assert written == [20.8]
    await manager._async_tick()
    assert written == [20.8]  # the controller has it: nothing to do

    # controller offline: switching off cannot be confirmed ...
    hass.states.async_set("number.remote_temp", "unavailable")
    assert await manager.async_set_write(False) is False
    assert _failed_write(hass)
    assert manager.active is not None
    # ... so the timer repeats the stop value until it works
    hass.states.async_set("number.remote_temp", "20.8", LIMITS)
    await manager._async_tick()
    assert written == [20.8, -1]
    assert manager.active is None
    assert not _failed_write(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_rewrites_after_controller_restart(hass: HomeAssistant) -> None:
    """The controller lost our value: it is sent again."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass)
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    hass.states.async_set("number.remote_temp", "-1", LIMITS)
    await manager._async_tick()
    assert written == [20.8, 20.8]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert written[-1] == -1


async def test_virtual_stop_is_owed_after_a_crash(hass: HomeAssistant, hass_storage) -> None:
    """Our value was active, then Home Assistant came back without room values."""
    _states(hass)
    written = _controller(hass)
    hass.states.async_set("sensor.room_1", "unavailable")
    hass.states.async_set("sensor.room_2", "unavailable")
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=CONFIG | VIRTUAL)
    hass_storage[f"{DOMAIN}.{entry.entry_id}.virtual"] = {
        "version": 1,
        "key": f"{DOMAIN}.{entry.entry_id}.virtual",
        "data": {"enabled": True, "active": {"target": "number.remote_temp", "stop_value": -1}},
    }
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = entry.runtime_data.virtual
    assert manager.write_enabled is True
    await manager._async_tick()
    assert written == [-1]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_switch_stays_off_and_available(hass: HomeAssistant) -> None:
    """Off survives a reload; stopping elsewhere updates the switch."""
    _states(hass)
    _controller(hass)
    entry = await _virtual_entry(hass)
    switch = next(
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.domain == "switch"
    )
    assert hass.states.get(switch).state == "on"
    await entry.runtime_data.virtual.async_set_write(False)
    assert hass.states.get(switch).state == "off"
    entry.runtime_data.async_set_update_error(RuntimeError("no data"))
    assert hass.states.get(switch).state == "off"  # not unavailable
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(switch).state == "off"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_target_removed_releases_the_old_one(hass: HomeAssistant) -> None:
    """Writing switched off in the options while the controller was offline."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass)
    await entry.runtime_data.virtual._async_tick()
    hass.states.async_set("number.remote_temp", "unavailable")
    hass.config_entries.async_update_entry(entry, options={**CONFIG})
    await hass.async_block_till_done()
    manager = entry.runtime_data.virtual
    assert manager is not None and manager.target is None
    hass.states.async_set("number.remote_temp", "20.8", LIMITS)
    await manager._async_tick()
    assert written == [20.8, -1]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_validate_new_checks(hass: HomeAssistant) -> None:
    """Virtual rooms, stop value, night, curve and price unit are checked."""
    _states(hass)
    hass.states.async_set("number.remote_temp", "0", LIMITS)
    hass.states.async_set("sensor.monthly", "30", {"unit_of_measurement": "EUR/month"})
    full = {**CONFIG, **VIRTUAL}
    assert validate(hass, full)[1] == {}
    checks = [
        ({"virtual_rooms": ["sensor.room_1"]}, "virtual_rooms", "two_rooms"),
        ({"virtual_rooms": ["sensor.room_1", "sensor.x"]}, "virtual_rooms", "not_in_rooms"),
        ({"virtual_stop_value": -5}, "virtual_stop_value", "stop_out_of_range"),
        ({"night_start": 6, "night_end": 6}, "night_end", "same_night"),
        ({"curve_params": {"t_design": 20}}, "curve.t_design", "curve_impossible"),
        (
            {"price_source": "entity", "price_entity": "sensor.monthly"},
            "price_entity",
            "price_unit",
        ),
    ]
    for change, field, error in checks:
        assert validate(hass, {**full, **change})[1] == {field: error}


async def test_one_entry_per_circuit_also_after_changes(
    hass: HomeAssistant, hass_ws_client
) -> None:
    """The unique id follows the flow target; a used circuit is refused."""
    _states(hass)
    hass.states.async_set("sensor.flow_2", "40", TEMP)
    first = MockConfigEntry(domain=DOMAIN, title="One", data=CONFIG)
    second = MockConfigEntry(
        domain=DOMAIN, title="Two", data={**CONFIG, "flow_target": "sensor.flow_2"}
    )
    for entry in (first, second):
        entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(first.entry_id)
    await hass.async_block_till_done()
    assert first.unique_id == CONFIG["flow_target"]
    assert second.unique_id == "sensor.flow_2"
    client = await hass_ws_client(hass)
    await client.send_json(
        {
            "id": 1,
            "type": "heat_curve_advisor/update",
            "entry_id": second.entry_id,
            "config": dict(CONFIG),
        }
    )
    result = (await client.receive_json())["result"]
    assert result["errors"] == {"flow_target": "already_used"}
    for entry in (first, second):
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_flow_refuses_removed_virtual_room(hass: HomeAssistant) -> None:
    """Removing a room the automatic mode uses leads back to its settings."""
    _states(hass)
    _controller(hass)
    entry = await _virtual_entry(hass)
    options = hass.config_entries.options
    flow_id = (await options.async_init(entry.entry_id))["flow_id"]
    await _menu(hass, flow_id, "rooms")
    await options.async_configure(flow_id, {"rooms": ["sensor.room_1"]})
    await options.async_configure(flow_id, {"target": 21, "weight": 1, "extra_heat": False})
    result = await _menu(hass, flow_id, "finish")
    assert result["step_id"] == "virtual"
    assert result["errors"] == {"virtual_rooms": "not_in_rooms"}
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_issue_ids_hide_entity_ids(hass: HomeAssistant) -> None:
    """Issue ids are part of the analytics; replaced sensors leave no issue behind."""
    _states(hass)
    room = CONFIG["rooms"]["sensor.room_1"]
    data = {**CONFIG, "rooms": {"sensor.ghost_1": room}}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def ids() -> set[str]:
        return {i for d, i in ir.async_get(hass).issues if d == DOMAIN}

    def issue(entity_id: str) -> str:
        return f"no_statistics_{entry.entry_id}_{short_hash(entity_id)}"

    assert issue("sensor.ghost_1") in ids()
    assert not any("ghost" in i for i in ids())
    rooms = {"sensor.ghost_2": room}
    hass.config_entries.async_update_entry(entry, options={**CONFIG, "rooms": rooms})
    await hass.async_block_till_done()
    assert issue("sensor.ghost_2") in ids()
    assert issue("sensor.ghost_1") not in ids()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_nothing_after_the_stop_value_on_shutdown(hass: HomeAssistant) -> None:
    """The timer still runs while Home Assistant stops: it must not write again."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass)
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    await manager._async_ha_stop()
    await manager._async_tick()
    assert written == [20.8, -1]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert written == [20.8, -1]


async def test_virtual_upgrade_owes_the_stop_value(hass: HomeAssistant) -> None:
    """Before 0.9 nothing was stored: "on" means a value of ours may be active."""
    _states(hass)
    written = _controller(hass)
    manager = VirtualRoomManager(
        hass, "old", ["sensor.room_1", "sensor.room_2"], 24.0, "number.remote_temp", -1.0
    )
    await manager.async_start()
    await manager.async_restore_enabled("on")
    assert manager.write_enabled is True
    assert await manager.async_set_write(False) is True
    assert written == [-1]
    await manager.async_shutdown()

    was_off = VirtualRoomManager(hass, "off", [], 24.0, "number.remote_temp", -1.0)
    await was_off.async_restore_enabled("off")
    assert was_off.active is None and was_off.write_enabled is False


async def test_virtual_target_renamed_or_gone(hass: HomeAssistant, freezer) -> None:
    """The stop value follows a renamed entity; a deleted one does not block."""
    _known(hass, "x", "y")
    _states(hass)
    _controller(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create("number", "test", "remote", suggested_object_id="old_id")
    calls = async_mock_service(hass, "number", "set_value")
    active = {"target": "number.old_id", "registry_id": old.id, "stop_value": -1}
    registry.async_update_entity("number.old_id", new_entity_id="number.new_id")
    hass.states.async_set("number.new_id", "20.8", LIMITS)
    stored = {"enabled": True, "active": active}
    manager = VirtualRoomManager(hass, "x", [], 24.0, None, None, stored)
    await manager._async_tick()
    assert [c.data for c in calls] == [{"entity_id": "number.new_id", "value": -1}]
    assert manager.active is None

    active = {"target": "number.deleted", "registry_id": None, "stop_value": -1}
    stored = {"enabled": True, "active": active}
    manager = VirtualRoomManager(hass, "y", [], 24.0, None, None, stored)
    await manager._async_tick()
    assert manager.active is not None  # may still be loading: tried for a week
    freezer.move_to(dt_util.utcnow() + timedelta(days=8))
    await manager._async_tick()
    assert manager.active is None
    assert len(calls) == 1


async def test_virtual_hanging_call_does_not_block(hass: HomeAssistant) -> None:
    """A controller that never answers counts as a failed write."""
    _states(hass)
    hass.states.async_set("number.remote_temp", "0", LIMITS)

    async def hang(call) -> None:
        await asyncio.Event().wait()

    hass.services.async_register("number", "set_value", hang)
    with patch("custom_components.heat_curve_advisor.virtual.WRITE_TIMEOUT", 0.01):
        entry = await _virtual_entry(hass)
        manager = entry.runtime_data.virtual
        await manager._async_tick()
        assert await manager.async_set_write(False) is False
        assert manager.active is not None
        assert _failed_write(hass)
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_failed_first_analysis_releases_the_controller(
    hass: HomeAssistant, hass_storage
) -> None:
    """A stop value still owed does not wait until the analysis works."""
    _states(hass)
    written = _controller(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=CONFIG | VIRTUAL)
    hass_storage[f"{DOMAIN}.{entry.entry_id}.virtual"] = {
        "version": 1,
        "key": f"{DOMAIN}.{entry.entry_id}.virtual",
        "data": {"enabled": True, "active": {"target": "number.remote_temp", "stop_value": -1}},
    }
    entry.add_to_hass(hass)
    with patch.object(HeatCurveCoordinator, "_async_update_data", side_effect=UpdateFailed("x")):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert written == [-1]


async def test_restore_never_touches_the_virtual_target(hass: HomeAssistant) -> None:
    """A room temperature in the original settings is no setting."""
    _states(hass)
    _controller(hass)
    entry = await _virtual_entry(hass)
    coordinator = entry.runtime_data
    await coordinator.virtual._async_tick()
    saved = {"state": "21.3", "domain": "number"}
    coordinator.baseline["entities"]["number.remote_temp"] = saved
    actions, skipped = coordinator.plan_restore()
    assert "number.remote_temp" not in {a.entity_id for a in actions}
    assert skipped["number.remote_temp"] == "virtual_target"
    await coordinator.async_update_baseline()
    # still there for looking it up
    assert coordinator.baseline["entities"]["number.remote_temp"] == saved
    # also after writing was removed from the options
    hass.config_entries.async_update_entry(entry, options={**CONFIG})
    await hass.async_block_till_done()
    assert "number.remote_temp" in entry.runtime_data.virtual_targets
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_applied_takes_over_typed_values(hass: HomeAssistant, hass_ws_client) -> None:
    """Values without an entity follow the recommendation the user has set."""
    _states(hass)
    config = {
        **CONFIG,
        "curve_model": "viessmann",
        "curve_params": {"slope": 1.2, "level": 0.0, "room_set": 20.0},
        "curve_entities": {},
    }
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=config)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.data.recommendation = Recommendation(
        status="change", params_old={"slope": 1.2}, params_new={"slope": 1.3}
    )
    client = await hass_ws_client(hass)
    command = {"type": "heat_curve_advisor/applied", "entry_id": entry.entry_id}
    await client.send_json({"id": 1, **command, "params": {"slope": 1.4}})
    assert (await client.receive_json())["result"] == {"applied": False}
    await client.send_json({"id": 2, **command, "params": {"slope": 1.3}})
    assert (await client.receive_json())["result"] == {"applied": True}
    await hass.async_block_till_done()
    assert entry.options["curve_params"] == {"slope": 1.3, "level": 0.0, "room_set": 20.0}
    assert [c["source"] for c in entry.runtime_data.changes] == ["button"]
    await client.send_json({"id": 3, **command, "entry_id": "nope", "params": {}})
    assert (await client.receive_json())["error"]["code"] == "not_found"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_costs_repair_nan_half_hours_and_units(hass: HomeAssistant, hass_storage) -> None:
    """Old "nan" prices are stored as null; unusable units are reported."""
    _known(hass, "c1", "c2")
    key = f"{DOMAIN}.c1.costs"
    hours = {"2026-12-01T10:00:00+00:00": [1.0, None, 1.0]}
    hours["2026-12-01T11:00:00+00:00"] = [2.0, 0.3, 1.0]
    hass_storage[key] = {"version": 1, "key": key, "data": {"hours": hours, "last_sum": None}}
    tracker = CostTracker(hass, "c1", "House")
    await tracker.async_load()
    assert list(tracker.hours) == ["2026-12-01T11:00:00+00:00"]
    assert tracker.last_sum == pytest.approx(0.6)

    hass.states.async_set("sensor.price", "5", {"unit_of_measurement": "EUR/month"})
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    conf = {"price_source": "entity", "price_entity": "sensor.price", "pv_share": False}
    issues = ir.async_get(hass)
    await tracker.async_update([], conf, end, 1.0)
    assert issues.async_get_issue(DOMAIN, "price_unit_c1") is not None
    await tracker.async_update([], {"price_source": "fixed", "price_fixed": 0.3}, end, 1.0)
    assert issues.async_get_issue(DOMAIN, "price_unit_c1") is None

    # local midnight at half past the hour (India): hours still match the statistics
    await hass.config.async_set_time_zone("Asia/Kolkata")
    fixed = CostTracker(hass, "c2", "House")
    await fixed.async_load()
    records = [
        HourRecord(
            start=end - timedelta(hours=i),
            local_hour=0,
            local_date=(end - timedelta(hours=i)).date(),
            elec_heating=1.0,
        )
        for i in range(30, 0, -1)
    ]
    conf = {"price_source": "fixed", "price_fixed": 0.3, "pv_share": False}
    fixed.costs_from = (end - timedelta(hours=20, minutes=30)).isoformat()
    fixed.price_log = [[fixed.costs_from, 0.3]]
    await fixed.async_update(records, conf, end, 1.0)
    assert len(fixed.hours) == 20


async def test_virtual_new_target_while_the_old_one_is_offline(hass: HomeAssistant) -> None:
    """The old target is released later; the new one is written right away."""
    _states(hass)
    _controller(hass)
    entry = await _virtual_entry(hass)
    await entry.runtime_data.virtual._async_tick()
    hass.states.async_set("number.remote_temp", "unavailable", LIMITS)
    hass.states.async_set("number.other", "-1", LIMITS)
    calls = async_mock_service(hass, "number", "set_value")
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "virtual_target": "number.other"}
    )
    await hass.async_block_till_done()
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    assert calls[-1].data == {"entity_id": "number.other", "value": 20.8}
    assert [h["target"] for h in manager.owed] == ["number.remote_temp"]
    issue = f"virtual_release_failed_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue) is not None

    hass.states.async_set("number.remote_temp", "20.8", LIMITS)
    await manager._async_tick()
    assert {"entity_id": "number.remote_temp", "value": -1} in [c.data for c in calls]
    assert manager.owed == []
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue) is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_unsuitable_target_and_unit(hass: HomeAssistant) -> None:
    """A target that cannot take a room temperature is never written; units are kept."""
    _states(hass)
    hass.states.async_set("number.remote_temp", "40", {"min": 35, "max": 60, "step": 1})
    calls = async_mock_service(hass, "number", "set_value")
    entry = await _virtual_entry(hass, virtual_stop_value=None)
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    assert calls == [] and manager.active is None
    assert _failed_write(hass)

    fahrenheit = {"min": 40, "max": 90, "step": 0.5, "unit_of_measurement": "°F"}
    hass.states.async_set("number.remote_temp", "60", fahrenheit)
    await manager._async_tick()
    assert calls[-1].data["value"] == 69.5  # 20.75 °C
    assert not _failed_write(hass)

    # a room sensor with a unit that is no temperature does not count
    hass.states.async_set("sensor.room_1", "50", {"unit_of_measurement": "%"})
    assert manager.value is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_setup_forgets_an_unused_store(hass: HomeAssistant, hass_storage) -> None:
    """Without a virtual sensor the stored switch position is forgotten."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    key = f"{DOMAIN}.{entry.entry_id}.virtual"
    hass_storage[key] = {"version": 1, "key": key, "data": {"enabled": False, "active": None}}
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.virtual is None
    assert hass_storage[key]["data"]["enabled"] is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_restore_again_keeps_the_first_undo_values(hass: HomeAssistant) -> None:
    """A second try after a partial failure does not lose what was there before."""
    _states(hass)
    limits = {"min": 30, "max": 90, "step": 1}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async_mock_service(hass, "number", "set_value")
    coordinator = entry.runtime_data
    hass.states.async_set("number.hc1_designtemp", "58", limits)
    coordinator.pre_restore = {
        "ts": dt_util.utcnow().isoformat(),
        "entities": {"number.first": {"state": "3", "domain": "number"}},
    }
    actions, _ = coordinator.plan_restore()
    done, _, failed = await coordinator.async_restore(actions)
    assert len(done) == 1 and failed == {}
    assert set(coordinator.pre_restore["entities"]) == {"number.first", "number.hc1_designtemp"}
    # nothing to do: the undo values stay as they are
    before = coordinator.pre_restore
    assert await coordinator.async_restore([]) == ([], {}, {})
    assert coordinator.pre_restore is before
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_price_outage_is_bridged_then_reported(hass: HomeAssistant, freezer) -> None:
    """A missing price is bridged for a day; later nothing is booked until it is back."""
    _known(hass, "p1")
    unit = {"unit_of_measurement": "EUR/kWh"}
    hass.states.async_set("sensor.price", "0.30", unit)
    await async_wait_recording_done(hass)
    tracker = CostTracker(hass, "p1", "House")
    await tracker.async_load()
    conf = {"price_source": "entity", "price_entity": "sensor.price", "pv_share": False}
    issues = ir.async_get(hass)

    async def update() -> int:
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        records = [
            HourRecord(
                start=end - timedelta(hours=i),
                local_hour=0,
                local_date=(end - timedelta(hours=i)).date(),
                elec_heating=1.0,
            )
            for i in range(60, 0, -1)
        ]
        await tracker.async_update(records, conf, end, 1.0)
        return len(tracker.hours)

    await update()
    assert tracker.price_now == 0.3
    start = dt_util.utcnow()
    hass.states.async_set("sensor.price", "unavailable", unit)
    freezer.move_to(start + timedelta(hours=5))
    booked = await update()
    assert booked >= 5
    assert issues.async_get_issue(DOMAIN, "price_missing_p1") is None
    freezer.move_to(start + timedelta(hours=30))
    assert await update() == booked
    assert issues.async_get_issue(DOMAIN, "price_missing_p1") is not None
    hass.states.async_set("sensor.price", "0.40", unit)
    await async_wait_recording_done(hass)
    assert await update() > booked
    assert issues.async_get_issue(DOMAIN, "price_missing_p1") is None


async def test_costs_convert_the_price_to_the_fuel_meter(hass: HomeAssistant, freezer) -> None:
    """A price per kWh with a meter in m³, and a unit that does not fit."""
    _known(hass, "f1")
    now = dt_util.utcnow()
    freezer.move_to(now - timedelta(hours=5))
    hass.states.async_set("sensor.gas", "12", {"unit_of_measurement": "ct/kWh"})
    hass.states.async_set("sensor.wrong", "1.2", {"unit_of_measurement": "EUR/kg"})
    await async_wait_recording_done(hass)
    freezer.move_to(now)
    tracker = CostTracker(hass, "f1", "House")
    await tracker.async_load()
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    rec = HourRecord(
        start=end - timedelta(hours=1),
        local_hour=0,
        local_date=end.date(),
        fuel=20.0,  # kWh: 2 m³
    )
    conf = {"heat_source": "condensing", "price_source": "entity", "price_entity": "sensor.gas"}
    await tracker.async_update([rec], {**conf, "price_entity": "sensor.wrong"}, end, 10.0, "m³")
    assert tracker.hours == {}
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "price_unit_f1")
    assert issue is not None and issue.translation_placeholders["meter"] == "m³"
    tracker.costs_from = (end - timedelta(hours=1)).isoformat()
    await tracker.async_update([rec], conf, end, 10.0, "m³")
    assert ir.async_get(hass).async_get_issue(DOMAIN, "price_unit_f1") is None
    assert tracker.meter_unit == "m³"
    assert tracker.last_sum == pytest.approx(2.4)


async def test_page_data_while_an_entry_is_not_loaded(hass: HomeAssistant, hass_ws_client) -> None:
    """The page can tell "starting" from "nothing set up"."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heat_curve_advisor/data"})
    result = (await client.receive_json())["result"]
    assert result["not_loaded"] == 0 and len(result["entries"]) == 1
    assert result["entries"][0]["rooms"][0]["ignored"] is False
    assert await hass.config_entries.async_unload(entry.entry_id)
    await client.send_json({"id": 2, "type": "heat_curve_advisor/data"})
    assert (await client.receive_json())["result"] == {"entries": [], "not_loaded": 1}


async def test_validate_prices_and_statistics(hass: HomeAssistant) -> None:
    """Hidden price fields never block saving; sensors need long-term statistics."""
    _states(hass)
    hass.states.async_set("sensor.no_stats", "20", {"unit_of_measurement": "°C"})
    conf, errors = validate(
        hass, {**CONFIG, "price_source": "energy", "price_entity": "sensor.gone"}
    )
    assert errors == {} and "price_entity" not in conf
    _, errors = validate(hass, {**CONFIG, "price_source": "entity", "price_entity": "sensor.gone"})
    assert errors == {"price_entity": "unknown_entity"}
    room = CONFIG["rooms"]["sensor.room_1"]
    _, errors = validate(hass, {**CONFIG, "rooms": {"sensor.no_stats": room}})
    assert errors == {"rooms.sensor.no_stats": "no_statistics"}
    _, errors = validate(hass, {**CONFIG, "return_temp": "sensor.no_stats"})
    assert errors == {"return_temp": "no_statistics"}
    # an unavailable sensor has no attributes: it is not refused
    hass.states.async_set("sensor.room_1", "unavailable")
    assert validate(hass, dict(CONFIG))[1] == {}


async def test_flows_check_prices_and_rooms(hass: HomeAssistant) -> None:
    """The options dialogs refuse the same things as the page."""
    _states(hass)
    hass.states.async_set("sensor.no_stats", "20", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.monthly", "30", {"unit_of_measurement": "EUR/month"})
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    options = hass.config_entries.options
    flow_id = (await options.async_init(entry.entry_id))["flow_id"]
    await _menu(hass, flow_id, "energy")
    for user_input, errors in (
        ({"price_source": "entity"}, {"price_entity": "required"}),
        ({"price_source": "fixed"}, {"price_fixed": "required"}),
        (
            {"price_source": "entity", "price_entity": "sensor.monthly"},
            {"price_entity": "price_unit"},
        ),
    ):
        result = await options.async_configure(flow_id, {**user_input, "pv_share": True})
        assert result["errors"] == errors
    result = await options.async_configure(flow_id, {"price_source": "none", "pv_share": True})
    assert result["type"] is FlowResultType.MENU
    await _menu(hass, flow_id, "rooms")
    result = await options.async_configure(flow_id, {"rooms": []})
    assert result["errors"] == {"rooms": "rooms_required"}
    result = await options.async_configure(flow_id, {"rooms": ["sensor.no_stats"]})
    assert result["errors"] == {"rooms": "room_no_statistics"}
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_applied_typed_values_need_an_administrator(
    hass: HomeAssistant, hass_ws_client, hass_read_only_access_token
) -> None:
    """Taking over typed values changes the settings."""
    _states(hass)
    config = {
        **CONFIG,
        "curve_model": "viessmann",
        "curve_params": {"slope": 1.2, "level": 0.0, "room_set": 20.0},
        "curve_entities": {},
    }
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=config)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass, hass_read_only_access_token)
    command = {"type": "heat_curve_advisor/applied", "entry_id": entry.entry_id}
    await client.send_json({"id": 1, **command, "params": {"slope": 1.3}})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_stop_value_entered_later(hass: HomeAssistant) -> None:
    """Without a stop value our last value stays; a later stop value is written once."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass, virtual_stop_value=None)
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    assert await manager.async_set_write(False) is True
    assert written == [20.8]
    options = {**entry.options, "virtual_stop_value": -1}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done()
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    assert written == [20.8, -1]
    assert manager.active is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_two_entries_never_write_to_one_target(hass: HomeAssistant) -> None:
    """They would overwrite each other every five minutes."""
    _states(hass)
    _controller(hass)
    entry = await _virtual_entry(hass)
    conf = {**CONFIG, **VIRTUAL}
    assert validate(hass, conf, entry)[1] == {}
    other = MockConfigEntry(domain=DOMAIN, title="Two", data=CONFIG)
    assert validate(hass, conf, other)[1] == {"virtual_target": "target_used"}
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_deactivated_entry_reports_an_open_value(hass: HomeAssistant) -> None:
    """Repair issues of a deactivated entry are hidden: a notification tells it."""
    _states(hass)
    _controller(hass)
    entry = await _virtual_entry(hass)
    await entry.runtime_data.virtual._async_tick()
    hass.states.async_set("number.remote_temp", "unavailable")
    with patch(
        "custom_components.heat_curve_advisor.persistent_notification.async_create"
    ) as notify:
        await hass.config_entries.async_set_disabled_by(
            entry.entry_id, config_entries.ConfigEntryDisabler.USER
        )
        await hass.async_block_till_done()
    assert "number.remote_temp" in notify.call_args[0][1]


async def test_missing_status_entity_is_reported(hass: HomeAssistant) -> None:
    """A deleted curve or status entity would silently spoil the analysis."""
    _states(hass)
    conf = {**CONFIG, "flag_entities": ["binary_sensor.gone"]}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=conf)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"entity_missing_{entry.entry_id}_{short_hash('binary_sensor.gone')}"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_placeholders == {"entity": "binary_sensor.gone"}
    hass.states.async_set("binary_sensor.gone", "off")
    await entry.runtime_data.async_refresh()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_settings_page_checks(hass: HomeAssistant, hass_ws_client) -> None:
    """Emptied numbers, a future start, running totals and a form that is out of date."""
    _states(hass)
    total = {"unit_of_measurement": "EUR", "state_class": "total"}
    hass.states.async_set("sensor.costs", "812", total)
    future = (dt_util.now() + timedelta(days=3)).isoformat()
    for change, field, error in (
        ({"max_flow": ""}, "max_flow", "required"),
        ({"data_from": future}, "data_from", "in_future"),
        (
            {"price_source": "entity", "price_entity": "sensor.costs"},
            "price_entity",
            "price_unit",
        ),
    ):
        assert validate(hass, {**CONFIG, **change})[1] == {field: error}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    command = {"type": "heat_curve_advisor/update", "entry_id": entry.entry_id}
    config = {**CONFIG, "max_flow": 50}
    await client.send_json(
        {"id": 1, **command, "config": config, "base": {**CONFIG, "max_flow": 45}}
    )
    result = (await client.receive_json())["result"]
    assert result["changed"] is True and result["saved"] is False
    await client.send_json({"id": 2, **command, "config": config, "base": dict(CONFIG)})
    assert (await client.receive_json())["result"]["saved"] is True
    await hass.async_block_till_done()
    assert entry.options["max_flow"] == 50
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_setup_keeps_cleared_fields_empty(hass: HomeAssistant) -> None:
    """A suggestion that was cleared does not come back; a future start is refused."""
    _states(hass)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )

    def suggested(result, key: str):
        field = next(k for k in result["data_schema"].schema if k == key)
        return (field.description or {}).get("suggested_value")

    assert suggested(flow, "outdoor_damped") == "sensor.thermostat_dampedoutdoortemp"
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"],
        {
            "name": "Cellar",
            "outdoor": "sensor.boiler_outdoortemp",
            "data_from": (dt_util.now() + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"),
        },
    )
    assert result["errors"] == {"data_from": "in_future"}
    assert suggested(result, "outdoor_damped") is None
    hass.config_entries.flow.async_abort(flow["flow_id"])


async def test_removal_tells_a_failed_stop(hass: HomeAssistant) -> None:
    """The guided removal does not hide that the controller still holds our value."""
    _states(hass)
    _controller(hass)
    entry = await _virtual_entry(hass)
    await entry.runtime_data.virtual._async_tick()
    hass.states.async_set("number.remote_temp", "unavailable")
    options = hass.config_entries.options
    flow_id = (await options.async_init(entry.entry_id))["flow_id"]
    await _menu(hass, flow_id, "remove")
    result = await options.async_configure(flow_id, {"choice": "keep"})
    assert result["step_id"] == "remove_done"
    assert "stop value" in result["description_placeholders"]["stop"]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_costs_own_supply_meter_and_late_gas_meter(hass: HomeAssistant) -> None:
    """The tariff of the heat pump's own meter; a gas price waits for the meter's unit."""
    _known(hass, "o1", "o2")
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=1)
    day = dt_util.as_local(start).date()
    rec = HourRecord(start=start, local_hour=0, local_date=day, elec_heating=3.0, fuel=20.0)
    dashboard = "custom_components.heat_curve_advisor.costs.energy_dashboard"
    tariffs = [
        {"meter": "sensor.house", "entity": None, "number": 0.35},
        {"meter": "sensor.hp", "entity": None, "number": 0.24},
    ]
    prefs = {**PREFS, "import": ["sensor.house", "sensor.hp"], "tariffs": tariffs}
    tracker = CostTracker(hass, "o1", "House")
    await tracker.async_load()
    tracker.costs_from = start.isoformat()
    with patch(dashboard, AsyncMock(return_value=prefs)):
        await tracker.async_update([rec], {"elec_heating": "sensor.hp"}, end, 1.0)
    assert tracker.last_sum == pytest.approx(0.72)

    gas = {**PREFS, "tariffs": [{"meter": "sensor.gas", "entity": None, "number": 90.0}]}
    conf = {"heat_source": "condensing", "fuel": "sensor.gas"}
    tracker = CostTracker(hass, "o2", "House")
    await tracker.async_load()
    tracker.costs_from = start.isoformat()
    with patch(dashboard, AsyncMock(return_value=gas)):
        await tracker.async_update([rec], conf, end, 1.0, "MWh")
        assert tracker.hours == {}  # the meter is not loaded yet
        hass.states.async_set("sensor.gas", "7", {"unit_of_measurement": "MWh"})
        await tracker.async_update([rec], conf, end, 1000.0, "MWh")
    assert tracker.last_sum == pytest.approx(1.8)  # 20 kWh at 90 per MWh


async def test_kept_value_is_told_and_a_manual_one_respected(hass: HomeAssistant) -> None:
    """Without a stop value the removal says so; a value set by hand is never replaced."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass, virtual_stop_value=None)
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    ours = written[-1]
    options = hass.config_entries.options
    flow_id = (await options.async_init(entry.entry_id))["flow_id"]
    await _menu(hass, flow_id, "remove")
    result = await options.async_configure(flow_id, {"choice": "keep"})
    note = result["description_placeholders"]["stop"]
    assert "number.remote_temp" in note and str(ours) in note
    info = await manager.async_shutdown()
    assert info["active"] is False and info["kept"]["value"] == ours
    text, _ = _removal_message(hass, entry, None, None, info)
    assert str(ours) in text
    hass.states.async_set("number.remote_temp", "17", LIMITS)
    assert manager.kept_value() is None
    manager.stop_value = -1.0
    await manager._async_tick()
    assert manager.active is None and written == [ours]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_kept_value_with_a_late_or_unavailable_controller(hass: HomeAssistant) -> None:
    """What we sent counts, not what the controller shows at the moment of stopping."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass, virtual_stop_value=None)
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    ours = written[-1]
    hass.states.async_set("number.remote_temp", "unavailable", LIMITS)
    await manager.async_set_write(False)
    assert manager.active["kept"] == ours and manager.active["shown"] is None
    hass.states.async_set("number.remote_temp", str(ours), LIMITS)
    manager.stop_value = -1.0
    await manager._async_tick()
    assert written == [ours, -1] and manager.active is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_undo_after_partial_failures(hass: HomeAssistant) -> None:
    """Old undo values are not revived, and a failed undo can be finished."""
    _states(hass)
    limits = {"min": 0, "max": 90, "step": 1}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    broken = {"number.a"}

    async def set_value(call) -> None:
        eid = call.data["entity_id"]
        eid = eid if isinstance(eid, str) else eid[0]
        if eid in broken:
            raise HomeAssistantError("timeout")
        hass.states.async_set(eid, str(call.data["value"]), limits)

    hass.services.async_register("number", "set_value", set_value)
    hass.states.async_set("number.a", "60", limits)
    hass.states.async_set("number.b", "3", limits)
    coordinator = entry.runtime_data

    def saved(a: str, b: str) -> dict:
        return {
            k: {"state": v, "domain": "number"} for k, v in {"number.a": a, "number.b": b}.items()
        }

    coordinator.baseline = {"ts": "2026-01-01", "curve_params": {}, "entities": saved("55", "5")}
    month_ago = (dt_util.utcnow() - timedelta(days=30)).isoformat()
    coordinator.pre_restore = {
        "ts": month_ago,
        "entities": {"number.a": saved("50", "0")["number.a"]},
    }
    actions, _ = coordinator.plan_restore()
    done, _, failed = await coordinator.async_restore(actions)
    assert [a.entity_id for a in done] == ["number.b"] and set(failed) == {"number.a"}
    actions, _ = coordinator.plan_restore("pre_restore")
    assert [(a.entity_id, float(a.baseline)) for a in actions] == [("number.b", 3.0)]

    # both restored; the undo of one of them fails and is tried again
    hass.states.async_set("number.a", "55", limits)
    coordinator.pre_restore = {"ts": month_ago, "entities": saved("60", "3")}
    actions, _ = coordinator.plan_restore("pre_restore")
    done, _, failed = await coordinator.async_restore(actions, undo=True)
    assert set(failed) == {"number.a"}
    broken.clear()
    actions, _ = coordinator.plan_restore("pre_restore")
    assert [(a.entity_id, float(a.baseline)) for a in actions] == [("number.a", 60.0)]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_costs_mixed_tariffs_no_meter_and_reload(hass: HomeAssistant) -> None:
    """A number and an entity are both per kWh; no meter means no 0.00; the pause survives."""
    _known(hass, "m1")
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=1)
    rec = HourRecord(
        start=start, local_hour=0, local_date=dt_util.as_local(start).date(), elec_heating=2.0
    )
    hass.states.async_set("sensor.day", "40", {"unit_of_measurement": "ct/kWh"})
    tariffs = [
        {"meter": "sensor.t1", "entity": "sensor.day", "number": None},
        {"meter": "sensor.t2", "entity": None, "number": 0.20},
    ]
    prefs = {**PREFS, "import": ["sensor.t1", "sensor.t2"], "tariffs": tariffs}
    tracker = CostTracker(hass, "m1", "House")
    await tracker.async_load()
    dashboard = "custom_components.heat_curve_advisor.costs.energy_dashboard"
    conf = {"price_source": "energy", "pv_share": False}
    with patch(dashboard, AsyncMock(return_value=prefs)):
        await tracker.async_update([], conf, end, 1.0)
        assert tracker.price_now == pytest.approx(0.30)  # the mean of both
        assert tracker.price_factor == 0.01
        info = tracker.summary(conf)
        assert info["configured"] is False and info["no_meter"] is True
        assert tracker.summary({**conf, "elec_heating": "sensor.hp"})["configured"] is True

    fixed = {"price_source": "fixed", "price_fixed": 0.30, "elec_heating": "sensor.hp"}
    await tracker.async_update([rec], fixed, end, 1.0)
    await tracker.async_update([rec], {**fixed, "price_source": "none"}, end, 1.0)
    since = tracker.fixed_until
    assert since is not None
    again = CostTracker(hass, "m1", "House")
    await again.async_load()
    assert again.fixed_until == since


async def test_unknown_curve_type_forgets_its_entities(hass: HomeAssistant) -> None:
    """No curve type, no curve fields - and nothing left behind to complain about."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    options = hass.config_entries.options
    flow_id = (await options.async_init(entry.entry_id))["flow_id"]
    await _menu(hass, flow_id, "circuit")
    result = await options.async_configure(
        flow_id,
        {
            "heat_source": "air_hp",
            "design_outdoor": -12,
            "emitter": "radiators",
            "flow_target": CONFIG["flow_target"],
            "curve_model": "none",
        },
    )
    assert result["type"] is FlowResultType.MENU and "curve" not in result["menu_options"]
    await _menu(hass, flow_id, "finish")
    await hass.async_block_till_done()
    assert entry.options["curve_entities"] == {} and entry.options["curve_params"] == {}
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_rounded_value_stays_ours(hass: HomeAssistant, freezer) -> None:
    """A late or rounded answer of the controller does not cancel the later stop value."""
    _states(hass)
    written = _controller(hass)
    entry = await _virtual_entry(hass, virtual_stop_value=None)
    manager = entry.runtime_data.virtual
    await manager._async_tick()
    ours = written[-1]
    freezer.tick(timedelta(minutes=4))
    hass.states.async_set("number.remote_temp", "21", LIMITS)
    await manager.async_set_write(False)
    assert manager.active["kept"] == ours and manager.active["shown"] == 21
    manager.stop_value = -1.0
    await manager._async_tick()
    assert written == [ours, -1] and manager.active is None
    held = {"target": "number.remote_temp", "kept": 20.8, "shown": None}
    assert kept_info(hass, held) is None
    hass.states.async_set("number.remote_temp", "20.8", LIMITS)
    assert kept_info(hass, held) == {"target": "number.remote_temp", "value": 20.8}
    assert kept_info(hass, {**held, "kept": "20.8"}) is not None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_undo_waits_for_an_unavailable_entity(hass: HomeAssistant) -> None:
    """What could not be undone yet stays on the list, what was undone does not."""
    _states(hass)
    limits = {"min": 0, "max": 90, "step": 1}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    async_mock_service(hass, "number", "set_value")
    coordinator = entry.runtime_data
    hass.states.async_set("number.a", "55", limits)
    hass.states.async_set("number.b", "unavailable", limits)
    coordinator.pre_restore = {
        "ts": dt_util.utcnow().isoformat(),
        "entities": {
            "number.a": {"state": "60"},
            "number.b": {"state": "3"},
            "number.c": {"state": "7"},
        },
    }
    actions, _ = coordinator.plan_restore("pre_restore")
    hass.states.async_set("number.c", "5", limits)  # back since the preview
    done, _, _ = await coordinator.async_restore(actions, undo=True)
    assert len(done) == 1
    assert coordinator.pre_restore["entities"] == {
        "number.b": {"state": "3"},
        "number.c": {"state": "7"},
    }
    assert await hass.config_entries.async_unload(entry.entry_id)
