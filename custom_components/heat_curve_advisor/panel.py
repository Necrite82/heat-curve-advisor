"""Sidebar panel "Heat Curve Advisor" and the websocket command feeding it.

The panel only reads. The one action it offers ("I changed the curve")
presses the integration's own button entity.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.loader import async_get_integration
import voluptuous as vol

from .analysis.curves import MODELS
from .analysis.sources import HEAT_PUMPS, profile
from .const import (
    CONF_CURVE_ENTITIES,
    CONF_CURVE_MODEL,
    CONF_DATA_FROM,
    CONF_DESIGN_OUTDOOR,
    CONF_FLOW_TARGET,
    CONF_HEAT_SOURCE,
    CONF_MAX_FLOW,
    CONF_OUTDOOR,
    CONF_OUTDOOR_DAMPED,
    CONF_POWER,
    CONF_ROOM_EXTRA_HEAT,
    CONF_ROOM_TARGET,
    CONF_ROOM_WEIGHT,
    CONF_ROOMS,
    DOMAIN,
)
from .settings import (
    ws_applied,
    ws_config,
    ws_restore_apply,
    ws_restore_preview,
    ws_stop_automatic,
    ws_update,
)

PANEL_URL = "heat-curve-advisor"
STATIC_URL = "/heat_curve_advisor_static"
ELEMENT = "heat-curve-advisor-panel"
DATA_KEY = f"{DOMAIN}_panel"


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Register static files, websocket command (once) and the sidebar panel."""
    state = hass.data.setdefault(
        DATA_KEY, {"static": False, "panel": False, "lock": asyncio.Lock()}
    )
    async with state["lock"]:  # several entries are set up at the same time
        await _async_setup_panel(hass, state)


async def _async_setup_panel(hass: HomeAssistant, state: dict[str, Any]) -> None:
    if not state["static"]:
        websocket_api.async_register_command(hass, ws_data)
        websocket_api.async_register_command(hass, ws_config)
        websocket_api.async_register_command(hass, ws_update)
        for command in (ws_applied, ws_restore_preview, ws_restore_apply, ws_stop_automatic):
            websocket_api.async_register_command(hass, command)
        state["static"] = True
    # Without web server or frontend (e.g. minimal test setups) there is no
    # sidebar; the sensors work regardless.
    if state["panel"] or getattr(hass, "http", None) is None:
        return
    if "frontend" not in hass.config.components:
        return
    if not state.get("files"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
        )
        state["files"] = True

        @callback
        def _entry_changed(_change: ConfigEntryChange, changed: ConfigEntry) -> None:
            # An entry that is not loaded is disabled without an unload.
            if changed.domain == DOMAIN and changed.disabled_by:
                async_remove_panel_if_unused(hass, changed)

        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, _entry_changed)
    integration = await async_get_integration(hass, DOMAIN)
    title = "Heizkurven-Assistent" if hass.config.language == "de" else "Heat Curve Advisor"
    await panel_custom.async_register_panel(
        hass,
        webcomponent_name=ELEMENT,
        frontend_url_path=PANEL_URL,
        sidebar_title=title,
        sidebar_icon="mdi:home-thermometer-outline",
        module_url=f"{STATIC_URL}/{ELEMENT}.js?v={integration.version}",
        require_admin=False,
        config={},
    )
    state["panel"] = True


@callback
def async_remove_panel_if_unused(hass: HomeAssistant, gone: ConfigEntry) -> None:
    """Remove the sidebar entry with the last config entry (deleted or disabled)."""
    others = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != gone.entry_id and not e.disabled_by
    ]
    state = hass.data.get(DATA_KEY)
    if others or not state or not state["panel"]:
        return
    frontend.async_remove_panel(hass, PANEL_URL)
    state["panel"] = False


def _entity_id(hass: HomeAssistant, domain: str, entry: ConfigEntry, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")


def _r(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(value, digits)


def entry_data(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Everything the panel shows for one config entry (JSON-serialisable)."""
    coordinator = entry.runtime_data
    conf = coordinator.conf
    res = coordinator.data
    manager = coordinator.virtual

    model_key = conf.get(CONF_CURVE_MODEL)
    model_cls = MODELS.get(model_key or "")
    params = dict(coordinator.current_params)
    free: list[dict[str, Any]] = []
    if model_cls is not None:
        model = model_cls(params)
        params = dict(model.params)
        for key in model_cls.free:
            spec = model.spec(key)
            free.append({"key": key, "min": spec.minimum, "max": spec.maximum, "step": spec.step})

    results = {r.config.room_id: r for r in (res.rooms if res else [])}
    bottleneck_id = res.bottleneck.config.room_id if res and res.bottleneck else None
    rooms = []
    for entity_id, room in conf.get(CONF_ROOMS, {}).items():
        r = results.get(entity_id)
        rooms.append(
            {
                "entity_id": entity_id,
                "name": room.get("name", entity_id),
                "target": room.get(CONF_ROOM_TARGET, 21.0),
                "weight": room.get(CONF_ROOM_WEIGHT, 1.0),
                "extra_heat": bool(room.get(CONF_ROOM_EXTRA_HEAT)),
                "bottleneck": entity_id == bottleneck_id,
                "slope": _r(r.slope) if r else None,
                "judged_at": _r(r.cold_point(), 1) if r else None,
                "deviation_cold": _r(r.error(r.cold_point()), 1) if r else None,
                "quality": r.quality if r else None,
                "ignored": bool(res and entity_id in res.ignored_rooms),
            }
        )

    rec = res.recommendation if res else None
    building = res.building if res else None
    curve = res.curve if res else None
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "mode": {
            "write_configured": bool(manager and manager.target),
            "writing": bool(manager and manager.target and manager.write_enabled),
            "switch": _entity_id(hass, "switch", entry, "virtual_write"),
            # status of the virtual room sensor (safety rules B1-B3)
            "virtual_value": manager.value if manager else None,
            "virtual_reported": manager.updated.isoformat()
            if manager and manager.updated
            else None,
            "last_written": manager.last_written if manager else None,
            "target": manager.target if manager else None,
            "stop_value": manager.stop_value if manager else None,
        },
        "entities": {
            "outdoor": conf.get(CONF_OUTDOOR_DAMPED) or conf.get(CONF_OUTDOOR),
            "flow_target": conf.get(CONF_FLOW_TARGET),
            "curve_changed": _entity_id(hass, "button", entry, "curve_changed"),
            "recalculate": _entity_id(hass, "button", entry, "recalculate"),
            "virtual": _entity_id(hass, "sensor", entry, "virtual_room_temperature"),
        },
        "curve": {
            "model": model_key if model_cls else None,
            "params": params,
            "free": free,
            # without an entity: taken over when the user confirms a change
            "typed": [k for k in params if k not in conf.get(CONF_CURVE_ENTITIES, {})],
            "max_flow": conf.get(CONF_MAX_FLOW),
            "design_outdoor": conf.get(CONF_DESIGN_OUTDOOR),
            "measured": None
            if curve is None
            else {
                "intercept": _r(curve.fit.intercept),
                "slope": _r(curve.slope, 3),
                "r2": _r(curve.fit.r2),
                "quality": curve.quality,
                "x_min": _r(curve.fit.x_min, 1),
                "x_max": _r(curve.fit.x_max, 1),
            },
            "points": res.points if res else [],
            "points_before": res.points_before if res else [],
        },
        "recommendation": None
        if rec is None
        else {
            "status": rec.status,
            "kind": rec.kind,
            "d_warm": rec.d_warm,
            "d_cold": rec.d_cold,
            "params_old": rec.params_old,
            "params_new": rec.params_new,
            "cost_pct": rec.cost_pct,
            "cost_source": rec.cost_source,
            "room": rec.room,
            "reasons": rec.reasons,
            "cool_rooms": rec.cool_rooms,
            "warm_rooms": rec.warm_rooms,
        },
        "progress": {
            "hours": res.progress_hours if res else 0,
            "needed": res.progress_needed if res else 72,
            "last_change": coordinator.last_change.isoformat() if coordinator.last_change else None,
            "data_from": conf.get(CONF_DATA_FROM),
            "settle_start": res.settle_start.isoformat() if res and res.settle_start else None,
            "settle_until": res.settle_until.isoformat() if res and res.settle_until else None,
            "blocker": res.blocker if res else None,
            "night_range": list(res.night_range) if res and res.night_range else None,
        },
        "rooms": rooms,
        "building": None
        if building is None
        else {
            "heat_loss": _r(building.heat_loss_kw_per_k, 3),
            "heating_limit": _r(building.heating_limit, 1),
            "load_m10": _r(building.heat_load(-10), 1),
            "load_m15": _r(building.heat_load(-15), 1),
            "load_m20": _r(building.heat_load(-20), 1),
            "quality": building.quality,
            "estimated": building.estimated,
            "days": building.fit.n,
        },
        "efficiency": _efficiency(res),
        "costs": {
            **coordinator.costs.summary(conf),
            "power_entity": conf.get(CONF_POWER),
            "today_heating": coordinator.today_energy.get("heating"),
            "today_dhw": coordinator.today_energy.get("dhw"),
            "heating_per_day": coordinator.heating_per_day,
            "unit": coordinator.costs.meter_unit,
            # the power sensor measures electricity: no costs with a fuel price
            "power_costs": conf.get(CONF_HEAT_SOURCE, "air_hp") in HEAT_PUMPS,
        },
        "sun": {"configured": bool(conf.get("sun")), "days": res.sunny_days if res else 0},
    }


def _efficiency(res: Any) -> dict[str, Any] | None:
    eff = getattr(res, "efficiency", None)
    if eff is None:
        return None
    cop = eff.cop
    return {
        "cop_at_0": _r(cop.at(0.0), 2) if cop else None,
        "cop_pct_per_k": _r(cop.pct_per_k, 1) if cop else None,
        "cop_quality": cop.quality if cop else None,
        "cop_days": cop.fit.n if cop else 0,
        "cop_line": [_r(cop.fit.intercept, 3), _r(cop.fit.slope, 4)] if cop else None,
        "cop_range": [_r(cop.fit.x_min, 1), _r(cop.fit.x_max, 1)] if cop else None,
        "cop_points": cop.points if cop else [],
        "cop_period": eff.cop_period,
        "cop_dhw": eff.cop_dhw,
        "dhw_share": eff.dhw_share_heat,
        "spread": eff.spread,
        "spread_hours": eff.spread_hours,
        "starts_per_day": eff.starts_per_day,
        "runtime_minutes": eff.runtime_minutes,
        "cost_per_k": eff.cost_per_k,
        "rule_cost_per_k": profile(eff.source).cost_per_k,
        "source": eff.source,
        "spread_low": eff.spread_low,
        "spread_high": eff.spread_high,
        "seasonal_efficiency": eff.seasonal_efficiency,
        "return_median": eff.return_median,
        "return_limit": eff.return_limit,
        "below_limit_share": eff.below_limit_share,
    }


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/data"})
@callback
def ws_data(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the panel data of all loaded entries."""
    enabled = [e for e in hass.config_entries.async_entries(DOMAIN) if not e.disabled_by]
    entries = [
        e
        for e in enabled
        if e.state is ConfigEntryState.LOADED and getattr(e, "runtime_data", None)
    ]
    connection.send_result(
        msg["id"],
        {
            "entries": [entry_data(hass, e) for e in entries],
            # reloading or failed to start
            "not_loaded": len(enabled) - len(entries),
        },
    )
