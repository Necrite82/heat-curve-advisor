"""Config flow, setup and diagnostics."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry

from custom_components.heat_curve_advisor.const import DOMAIN
from custom_components.heat_curve_advisor.diagnostics import (
    async_get_config_entry_diagnostics,
)

TEMP = {"device_class": "temperature", "unit_of_measurement": "°C", "state_class": "measurement"}
ENERGY = {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"}

CONFIG = {
    "outdoor": "sensor.boiler_outdoortemp",
    "emitter": "radiators",
    "flow_target": "sensor.thermostat_hc1_targetflowtemp",
    "max_flow": 60,
    "curve_model": "buderus",
    "curve_params": {"design": 55, "footpoint": 25, "offset": 0, "t_design": -10},
    "curve_entities": {"design": "number.hc1_designtemp"},
    "rooms": {
        "sensor.room_1": {"name": "Room 1", "target": 21, "weight": 1, "extra_heat": False},
    },
}


def _states(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.boiler_outdoortemp", "3.0", TEMP)
    hass.states.async_set("sensor.thermostat_dampedoutdoortemp", "3.5", TEMP)
    hass.states.async_set("sensor.thermostat_hc1_targetflowtemp", "45", TEMP)
    hass.states.async_set("sensor.boiler_nrgsuppheating", "1000", ENERGY)
    hass.states.async_set("sensor.room_1", "21.0", TEMP)
    hass.states.async_set("sensor.room_2", "20.5", TEMP)
    hass.states.async_set("number.hc1_designtemp", "55", {"min": 30, "max": 90, "step": 1})


async def test_config_flow(hass: HomeAssistant) -> None:
    """Walk through all steps."""
    _states(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "House", "outdoor": "sensor.boiler_outdoortemp"},
    )
    assert result["step_id"] == "circuit"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "emitter": "radiators",
            "flow_target": "sensor.thermostat_hc1_targetflowtemp",
            "max_flow": 60,
            "curve_model": "buderus",
        },
    )
    assert result["step_id"] == "curve"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"design": 55, "footpoint": 25, "offset": 1, "t_design": -10},
    )
    assert result["step_id"] == "energy"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"heat_heating": "sensor.boiler_nrgsuppheating"}
    )
    assert result["step_id"] == "rooms"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"rooms": ["sensor.room_1", "sensor.room_2"]}
    )
    assert result["step_id"] == "room"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target": 21, "weight": 1, "extra_heat": False}
    )
    assert result["step_id"] == "room"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"target": 21, "weight": 1, "extra_heat": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "House"
    data = result["data"]
    assert data["curve_params"]["offset"] == 1
    assert data["rooms"]["sensor.room_2"]["extra_heat"] is True


async def test_setup_without_statistics(hass: HomeAssistant) -> None:
    """Without data: entities exist, recommendation says so, repairs created."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.house_recommendation")
    assert state is not None
    assert state.state == "insufficient_data"
    issues = ir.async_get(hass).issues
    assert any(i[1].startswith("no_statistics_") for i in issues)

    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    assert "sensor.room_1" not in text
    assert "Room 1" not in text
    assert diag["result"]["recommendation"]["status"] == "insufficient_data"

    # Baseline taken once, not overwritten by later changes.
    coordinator = entry.runtime_data
    assert coordinator.baseline["entities"]["number.hc1_designtemp"]["state"] == "55"
    assert coordinator.baseline["curve_params"]["design"] == 55.0
    hass.states.async_set("number.hc1_designtemp", "58", {"min": 30, "max": 90, "step": 1})
    await coordinator.async_refresh()
    assert coordinator.baseline["entities"]["number.hc1_designtemp"]["state"] == "55"
    actions, _ = coordinator.plan_restore()
    assert [(a.entity_id, a.data) for a in actions] == [("number.hc1_designtemp", {"value": 55.0})]
    assert hass.states.get("sensor.house_original_settings_saved") is not None

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_unavailable_entity_is_no_change(hass: HomeAssistant) -> None:
    """MQTT restart: unavailable curve entity keeps its last value (review finding)."""
    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    hass.states.async_set("number.hc1_designtemp", "unavailable", {})
    await coordinator.async_refresh()
    assert coordinator.current_params["design"] == 55.0
    hass.states.async_set("number.hc1_designtemp", "55", {"min": 30, "max": 90, "step": 1})
    await coordinator.async_refresh()
    assert coordinator.changes == []
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_remove_optional_sensor(hass: HomeAssistant) -> None:
    """A sensor removed in the options must not come back (review finding)."""
    _states(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="House",
        data={**CONFIG, "heat_heating": "sensor.boiler_nrgsuppheating"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "energy"}
    )
    assert result["step_id"] == "energy"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "finish"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert "heat_heating" not in entry.runtime_data.conf
    assert entry.runtime_data.conf["flow_target"] == CONFIG["flow_target"]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_virtual_write_stop_value_and_failure(hass: HomeAssistant) -> None:
    """Writing only when enabled; stop value on switch-off; failures become repairs."""
    from pytest_homeassistant.common import async_mock_service

    _states(hass)
    hass.states.async_set("number.remote_temp", "0", {"min": -1, "max": 30})
    calls = async_mock_service(hass, "number", "set_value")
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
    manager = entry.runtime_data.virtual
    assert manager.value == 20.75

    await manager.async_set_write(True)
    assert calls[-1].data["value"] == 20.75
    await manager.async_set_write(False)
    assert calls[-1].data["value"] == -1
    count = len(calls)
    await manager.async_set_write(False)  # stop value only once
    assert len(calls) == count

    hass.services.async_remove("number", "set_value")
    manager.last_written = None
    await manager.async_set_write(True)
    issues = ir.async_get(hass).issues
    assert any(i[1].startswith("virtual_write_failed_") for i in issues)
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_panel_data_websocket(hass: HomeAssistant, hass_ws_client) -> None:
    """The panel's websocket command returns curve, rooms and mode."""
    _states(hass)
    client = await hass_ws_client(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await client.send_json({"id": 1, "type": "heat_curve_advisor/data"})
    msg = await client.receive_json()
    assert msg["success"]
    data = msg["result"]["entries"][0]
    assert data["curve"]["model"] == "buderus"
    assert {f["key"] for f in data["curve"]["free"]} == {"offset", "design"}
    assert data["mode"]["write_configured"] is False
    assert data["rooms"][0]["entity_id"] == "sensor.room_1"
    assert data["entities"]["curve_changed"].startswith("button.")
    assert data["recommendation"]["status"] == "insufficient_data"
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_settings_websocket(hass: HomeAssistant, hass_ws_client) -> None:
    """Settings page: read config, reject invalid, save valid (entry reloads)."""
    _states(hass)
    client = await hass_ws_client(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await client.send_json(
        {"id": 1, "type": "heat_curve_advisor/config", "entry_id": entry.entry_id}
    )
    msg = await client.receive_json()
    assert msg["success"]
    conf = msg["result"]["config"]
    assert any(e["id"] == "sensor.room_1" for e in msg["result"]["entities"]["temperature"])

    bad = {**conf, "outdoor": None, "virtual_write": True}
    await client.send_json(
        {"id": 2, "type": "heat_curve_advisor/update", "entry_id": entry.entry_id, "config": bad}
    )
    msg = await client.receive_json()
    assert msg["result"]["saved"] is False
    assert msg["result"]["errors"]["outdoor"] == "required"
    assert msg["result"]["errors"]["virtual_accept_risk"] == "accept_required"

    good = {**conf, "max_flow": 60}
    good["rooms"] = {
        **conf["rooms"],
        "sensor.room_1": {**conf["rooms"]["sensor.room_1"], "target": 20},
    }
    await client.send_json(
        {"id": 3, "type": "heat_curve_advisor/update", "entry_id": entry.entry_id, "config": good}
    )
    msg = await client.receive_json()
    assert msg["result"]["saved"] is True
    await hass.async_block_till_done()
    assert entry.options["max_flow"] == 60
    assert entry.options["rooms"]["sensor.room_1"]["target"] == 20
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_remove_keeps_heating_and_saves_backup(hass: HomeAssistant, tmp_path) -> None:
    """Deleting writes nothing, saves the original settings and notifies."""
    from unittest.mock import patch

    from pytest_homeassistant.common import async_mock_service

    _states(hass)
    calls = async_mock_service(hass, "number", "set_value")
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.baseline is not None

    with patch.object(hass.config, "path", lambda *p: str(tmp_path.joinpath(*p))):
        assert await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
    files = list(tmp_path.glob("heat_curve_advisor_backup_*.json"))
    assert len(files) == 1
    assert '"design": 55' in files[0].read_text(encoding="utf-8")
    assert calls == []


async def test_restore_websocket_writes_only_previewed(hass: HomeAssistant, hass_ws_client) -> None:
    """Preview lists the change; apply writes exactly that value."""
    from pytest_homeassistant.common import async_mock_service

    _states(hass)
    calls = async_mock_service(hass, "number", "set_value")
    client = await hass_ws_client(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    hass.states.async_set("number.hc1_designtemp", "58", {"min": 30, "max": 90, "step": 1})

    await client.send_json(
        {"id": 1, "type": "heat_curve_advisor/restore_preview", "entry_id": entry.entry_id}
    )
    msg = await client.receive_json()
    actions = msg["result"]["actions"]
    assert actions == [{"entity_id": "number.hc1_designtemp", "current": "58", "baseline": "55.0"}]

    await client.send_json(
        {
            "id": 2,
            "type": "heat_curve_advisor/restore_apply",
            "entry_id": entry.entry_id,
            "actions": actions,
        }
    )
    msg = await client.receive_json()
    assert msg["result"]["done"][0]["entity_id"] == "number.hc1_designtemp"
    assert calls[-1].data == {"entity_id": "number.hc1_designtemp", "value": 55.0}
    assert await hass.config_entries.async_unload(entry.entry_id)


VIRTUAL = {
    "virtual_rooms": ["sensor.room_1", "sensor.room_2", "sensor.room_3"],
    "virtual_write": True,
    "virtual_accept_risk": True,
    "virtual_target": "number.remote_temp",
    "virtual_stop_value": -1,
}


async def test_virtual_fresh_outlier_does_not_revive_stale_rooms(
    hass: HomeAssistant, freezer
) -> None:
    """Freshness counts per sensor: a fresh but dropped value keeps nothing alive."""
    from datetime import timedelta

    from pytest_homeassistant.common import async_mock_service

    _states(hass)
    hass.states.async_set("sensor.room_3", "20.0", TEMP)
    hass.states.async_set("number.remote_temp", "0", {"min": -1, "max": 30})
    calls = async_mock_service(hass, "number", "set_value")
    options = {**CONFIG, **VIRTUAL}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = entry.runtime_data.virtual
    assert manager.value == 20.5

    freezer.tick(timedelta(hours=3))
    hass.states.async_set("sensor.room_3", "30.0", TEMP)  # fresh, but implausible
    await hass.async_block_till_done()
    assert manager.value is None
    await manager.async_set_write(True)
    assert not [c for c in calls if c.data["value"] not in (-1,)]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_remove_with_automatic_on_reports_stop_value(hass: HomeAssistant, tmp_path) -> None:
    """Direct deletion with automatic mode on: stop value written and reported."""
    from unittest.mock import patch

    from pytest_homeassistant.common import async_mock_service

    _states(hass)
    hass.states.async_set("number.remote_temp", "0", {"min": -1, "max": 30})
    calls = async_mock_service(hass, "number", "set_value")
    options = {**CONFIG, **VIRTUAL, "virtual_rooms": ["sensor.room_1", "sensor.room_2"]}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await entry.runtime_data.virtual.async_set_write(True)
    assert calls[-1].data["value"] == 20.75

    with (
        patch.object(hass.config, "path", lambda *p: str(tmp_path.joinpath(*p))),
        patch(
            "custom_components.heat_curve_advisor.persistent_notification.async_create"
        ) as notify,
    ):
        assert await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
    assert calls[-1].data["value"] == -1
    message = notify.call_args[0][1]
    assert "-1" in message and "number.remote_temp" in message
    assert "Nothing was changed" not in message


async def test_remove_keeps_store_when_export_fails(hass: HomeAssistant, tmp_path) -> None:
    """If the backup file cannot be written, the internal copy is kept."""
    from unittest.mock import patch

    from homeassistant.helpers.storage import Store

    _states(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    missing = tmp_path / "missing_dir"
    with patch.object(hass.config, "path", lambda *p: str(missing.joinpath(*p))):
        assert await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
    data = await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_load()
    assert data and data.get("baseline")


async def test_restore_apply_rejects_changed_target(hass: HomeAssistant, hass_ws_client) -> None:
    """A renewed original value after the preview is not written."""
    from pytest_homeassistant.common import async_mock_service

    _states(hass)
    calls = async_mock_service(hass, "number", "set_value")
    client = await hass_ws_client(hass)
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    hass.states.async_set("number.hc1_designtemp", "58", {"min": 30, "max": 90, "step": 1})

    await client.send_json(
        {"id": 1, "type": "heat_curve_advisor/restore_preview", "entry_id": entry.entry_id}
    )
    actions = (await client.receive_json())["result"]["actions"]
    entry.runtime_data.baseline["entities"]["number.hc1_designtemp"]["state"] = "50"

    await client.send_json(
        {
            "id": 2,
            "type": "heat_curve_advisor/restore_apply",
            "entry_id": entry.entry_id,
            "actions": actions,
        }
    )
    result = (await client.receive_json())["result"]
    assert result["done"] == []
    assert result["skipped"]["number.hc1_designtemp"] == "changed_since_preview"
    assert not calls
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_efficiency_fields_survive_settings_and_setup(
    hass: HomeAssistant, hass_ws_client
) -> None:
    """Compressor, sun sensor and the advice switch are kept and used."""
    _states(hass)
    hass.states.async_set("binary_sensor.compressor", "on")
    hass.states.async_set(
        "sensor.pv_power", "1200", {"device_class": "power", "unit_of_measurement": "W"}
    )
    client = await hass_ws_client(hass)
    options = {
        **CONFIG,
        "compressor": "binary_sensor.compressor",
        "sun": "sensor.pv_power",
        "advice_repairs": False,
    }
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.data.efficiency is not None

    await client.send_json(
        {"id": 1, "type": "heat_curve_advisor/config", "entry_id": entry.entry_id}
    )
    conf = (await client.receive_json())["result"]["config"]
    await client.send_json(
        {"id": 2, "type": "heat_curve_advisor/update", "entry_id": entry.entry_id, "config": conf}
    )
    assert (await client.receive_json())["result"]["saved"] is True
    await hass.async_block_till_done()
    assert entry.options["compressor"] == "binary_sensor.compressor"
    assert entry.options["sun"] == "sensor.pv_power"
    assert entry.options["advice_repairs"] is False

    await client.send_json({"id": 3, "type": "heat_curve_advisor/data"})
    data = (await client.receive_json())["result"]["entries"][0]
    assert "efficiency" in data and data["sun"]["configured"] is True
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_condensing_boiler_setup(hass: HomeAssistant, hass_ws_client) -> None:
    """A gas condensing boiler: fuel meter, boiler sensors, settings round trip."""
    from homeassistant.helpers import entity_registry as er

    _states(hass)
    hass.states.async_set(
        "sensor.gas_meter",
        "1234.5",
        {"device_class": "gas", "unit_of_measurement": "m³", "state_class": "total_increasing"},
    )
    client = await hass_ws_client(hass)
    options = {
        **CONFIG,
        "heat_source": "condensing",
        "design_outdoor": -14.0,
        "fuel": "sensor.gas_meter",
        "fuel_efficiency": 0.93,
        "return_temp": "sensor.thermostat_hc1_targetflowtemp",
    }
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data._fuel_factor("sensor.gas_meter") == 10.0

    keys = {
        e.translation_key
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    assert "seasonal_efficiency" in keys
    assert "return_below_limit" in keys
    assert "cop_at_0" not in keys

    await client.send_json(
        {"id": 1, "type": "heat_curve_advisor/config", "entry_id": entry.entry_id}
    )
    result = (await client.receive_json())["result"]
    assert "condensing" in result["heat_sources"]
    await client.send_json(
        {
            "id": 2,
            "type": "heat_curve_advisor/update",
            "entry_id": entry.entry_id,
            "config": result["config"],
        }
    )
    assert (await client.receive_json())["result"]["saved"] is True
    await hass.async_block_till_done()
    assert entry.options["heat_source"] == "condensing"
    assert entry.options["design_outdoor"] == -14.0
    assert entry.options["fuel"] == "sensor.gas_meter"
    assert entry.options["fuel_efficiency"] == 0.93
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_costs_are_booked_per_hour_and_keep_old_prices(
    hass: HomeAssistant, hass_ws_client
) -> None:
    """Fixed price: hours are booked with the price of their time; settings keep the fields."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    from custom_components.heat_curve_advisor.analysis.data import HourRecord

    _states(hass)
    options = {**CONFIG, "price_source": "fixed", "price_fixed": 0.30, "fixed_costs": 12.0}
    entry = MockConfigEntry(domain=DOMAIN, title="House", data=CONFIG, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    tracker = coordinator.costs

    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=3)
    # start the booking three hours ago (independent of the time of day)
    tracker.hours = {}
    tracker.costs_from = start.isoformat()
    tracker.price_log = [[start.isoformat(), 0.30]]

    def hours_until(stop):
        out = []
        h = start
        while h < stop:
            local = dt_util.as_local(h)
            out.append(
                HourRecord(
                    start=h, local_hour=local.hour, local_date=local.date(), elec_heating=1.0
                )
            )
            h += timedelta(hours=1)
        return out

    conf = {**coordinator.conf, "pv_share": False}
    await tracker.async_update(hours_until(end), conf, end, 1.0)
    booked = dict(tracker.hours)
    assert booked and all(v[1] == 0.30 for v in booked.values())

    # price change: only new hours get the new price
    later = end + timedelta(hours=2)
    conf2 = {**conf, "price_fixed": 0.20}
    tracker._log_fixed(0.20, end)  # the change happens at `end`
    await tracker.async_update(hours_until(later), conf2, later, 1.0)
    for key in booked:
        assert tracker.hours[key][1] == 0.30
    new = [v for k, v in tracker.hours.items() if k not in booked]
    assert new and all(v[1] == 0.20 for v in new)

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "heat_curve_advisor/data"})
    costs = (await client.receive_json())["result"]["entries"][0]["costs"]
    assert costs["configured"] is True
    assert costs["fixed_month"] == 12.0

    await client.send_json(
        {"id": 2, "type": "heat_curve_advisor/config", "entry_id": entry.entry_id}
    )
    result = (await client.receive_json())["result"]
    assert "energy" in result["price_sources"]
    await client.send_json(
        {
            "id": 3,
            "type": "heat_curve_advisor/update",
            "entry_id": entry.entry_id,
            "config": result["config"],
        }
    )
    assert (await client.receive_json())["result"]["saved"] is True
    await hass.async_block_till_done()
    assert entry.options["price_source"] == "fixed"
    assert entry.options["price_fixed"] == 0.30
    assert entry.options["fixed_costs"] == 12.0
    assert await hass.config_entries.async_unload(entry.entry_id)
