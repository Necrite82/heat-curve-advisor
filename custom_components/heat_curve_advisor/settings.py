"""Settings editing from the sidebar page (admin only).

The page reads the configuration with "heat_curve_advisor/config" and saves
with "heat_curve_advisor/update". Saving validates everything and stores the
complete configuration as options (like the options flow), which reloads the
entry. Writing to the heating controller still requires the explicit risk
acceptance.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .analysis.baseline import same_value
from .analysis.costs import parse_price, price_unit
from .analysis.curves import MODELS, curve_error
from .analysis.sources import FUEL_FACTORS, HEAT_SOURCES
from .const import (
    CONF_ADVICE,
    CONF_COMPRESSOR,
    CONF_CURVE_ENTITIES,
    CONF_CURVE_MODEL,
    CONF_CURVE_PARAMS,
    CONF_DATA_FROM,
    CONF_DESIGN_OUTDOOR,
    CONF_ELEC_DHW,
    CONF_ELEC_HEATING,
    CONF_EMITTER,
    CONF_FIXED_COSTS,
    CONF_FLAG_ENTITIES,
    CONF_FLOW_ACTUAL,
    CONF_FLOW_TARGET,
    CONF_FUEL,
    CONF_FUEL_EFFICIENCY,
    CONF_FUEL_FACTOR,
    CONF_HEAT_DHW,
    CONF_HEAT_HEATING,
    CONF_HEAT_SOURCE,
    CONF_LOOKBACK_DAYS,
    CONF_MAX_FLOW,
    CONF_MAX_VALID_ROOM,
    CONF_NIGHT_END,
    CONF_NIGHT_START,
    CONF_OUTDOOR,
    CONF_OUTDOOR_DAMPED,
    CONF_POWER,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FIXED,
    CONF_PRICE_SOURCE,
    CONF_PV_SHARE,
    CONF_RETURN,
    CONF_ROOM_EXTRA_HEAT,
    CONF_ROOM_TARGET,
    CONF_ROOM_WEIGHT,
    CONF_ROOMS,
    CONF_SOURCE_TEMP,
    CONF_SUN,
    CONF_VIRTUAL_ACCEPT,
    CONF_VIRTUAL_ROOMS,
    CONF_VIRTUAL_STOP_VALUE,
    CONF_VIRTUAL_TARGET,
    CONF_VIRTUAL_WRITE,
    CURVE_FIELDS,
    CURVE_MODELS,
    DOMAIN,
    EMITTERS,
    FIXED_RANGE,
    MAX_FIXED_COSTS,
    MAX_PRICE,
    PRICE_SOURCES,
    STOP_RANGE,
)
from .costs import energy_dashboard

SENSOR_TEMP = (CONF_OUTDOOR, CONF_OUTDOOR_DAMPED, CONF_FLOW_TARGET, CONF_FLOW_ACTUAL, CONF_RETURN)
SENSOR_ENERGY = (CONF_HEAT_HEATING, CONF_ELEC_HEATING, CONF_HEAT_DHW, CONF_ELEC_DHW)
REQUIRED = (CONF_OUTDOOR, CONF_FLOW_TARGET)


def _entities(hass: HomeAssistant) -> dict[str, list[dict[str, Any]]]:
    """Candidate entities for the pickers, grouped by kind."""
    out: dict[str, list[dict[str, Any]]] = {
        "temperature": [],
        "energy": [],
        "flag": [],
        "number": [],
        "sun": [],
        "fuel": [],
        "power": [],
        "price": [],
        "curve": [],
    }
    for state in hass.states.async_all():
        domain = state.domain
        attrs = state.attributes
        item = {
            "id": state.entity_id,
            "name": str(attrs.get("friendly_name", state.entity_id)),
            "state": state.state,
            "unit": attrs.get("unit_of_measurement"),
            "statistics": attrs.get("state_class") is not None,
        }
        if domain == "sensor" and (
            attrs.get("device_class") == "temperature"
            or attrs.get("unit_of_measurement") in ("°C", "°F")
        ):
            out["temperature"].append(item)
        elif domain == "sensor" and (
            attrs.get("device_class") == "energy"
            or attrs.get("unit_of_measurement") in ("kWh", "Wh")
        ):
            out["energy"].append(item)
        elif domain == "sensor" and (
            attrs.get("device_class") in ("power", "irradiance")
            or attrs.get("unit_of_measurement") in ("W", "kW", "W/m²")
        ):
            out["sun"].append(item)
            if attrs.get("device_class") == "power" or attrs.get("unit_of_measurement") in (
                "W",
                "kW",
            ):
                out["power"].append(item)
        elif domain in ("sensor", "input_number", "number") and (
            attrs.get("device_class") == "monetary"
            or (price_unit(attrs.get("unit_of_measurement")) or (0, None))[1] is not None
        ):
            out["price"].append(item)
        elif domain == "sensor" and (
            attrs.get("device_class") in ("gas", "volume", "weight")
            or attrs.get("unit_of_measurement") in FUEL_FACTORS
        ):
            out["fuel"].append(item)
        elif domain in ("binary_sensor", "switch", "input_boolean"):
            out["flag"].append(item)
        elif domain in ("number", "input_number"):
            out["number"].append(item)
        # Pickers that take entities of several groups.
        if domain in ("number", "input_number") or (
            domain == "sensor"
            and attrs.get("unit_of_measurement") in (None, "", "°C", "°F", "K")
            and parse_price(state.state) is not None
        ):
            out["curve"].append(item)
        if domain == "sensor" and attrs.get("device_class") == "energy":
            out["sun"].append(item)
            out["fuel"].append(item)
    for items in out.values():
        items.sort(key=lambda x: x["name"].lower())
    return out


def _curve_info() -> dict[str, Any]:
    info: dict[str, Any] = {}
    for key, (adjustable, fixed) in CURVE_FIELDS.items():
        cls = MODELS.get(key)
        if cls is None:
            info[key] = {"adjustable": [], "fixed": []}
            continue
        model = cls()
        info[key] = {
            "adjustable": [
                {
                    "key": k,
                    "min": model.spec(k).minimum,
                    "max": model.spec(k).maximum,
                    "step": model.spec(k).step,
                    "default": cls.defaults[k],
                }
                for k in adjustable
            ],
            "fixed": [{"key": k, "default": cls.defaults[k]} for k in fixed],
        }
    return info


@callback
def circuit_taken(hass: HomeAssistant, entry: ConfigEntry | None, flow_target: str) -> bool:
    """Another entry already analyses the circuit with this flow target."""
    return any(
        (entry is None or other.entry_id != entry.entry_id)
        and flow_target in (other.unique_id, (other.options or other.data).get(CONF_FLOW_TARGET))
        for other in hass.config_entries.async_entries(DOMAIN)
    )


@callback
def virtual_error(
    hass: HomeAssistant,
    entry: ConfigEntry | None,
    vrooms: list[str],
    rooms: list[str],
    write: bool,
    target: str | None,
    stop_value: float | None,
) -> tuple[str, str] | None:
    """(field, error) of the automatic mode settings, or None."""
    if any(r not in rooms for r in vrooms):
        return CONF_VIRTUAL_ROOMS, "not_in_rooms"
    if write and len(vrooms) < 2:
        return CONF_VIRTUAL_ROOMS, "two_rooms"
    if write and target:
        for other in hass.config_entries.async_entries(DOMAIN):
            conf = other.options or other.data
            if (
                (entry is None or other.entry_id != entry.entry_id)
                and conf.get(CONF_VIRTUAL_WRITE)
                and conf.get(CONF_VIRTUAL_TARGET) == target
            ):
                # Two circuits would overwrite each other every 5 minutes.
                return CONF_VIRTUAL_TARGET, "target_used"
    state = hass.states.get(target) if target else None
    if stop_value is not None and state is not None:
        low, high = state.attributes.get("min"), state.attributes.get("max")
        if (low is not None and stop_value < low) or (high is not None and stop_value > high):
            return CONF_VIRTUAL_STOP_VALUE, "stop_out_of_range"
    return None


def in_future(start: Any) -> bool:
    """A start of the data in the future would hide everything."""
    when = dt_util.parse_datetime(str(start or ""))
    return when is not None and dt_util.as_utc(when) > dt_util.utcnow()


def lacks_statistics(state: State) -> bool:
    """A sensor without long-term statistics (unknown while it is unavailable)."""
    return state.state != STATE_UNAVAILABLE and not state.attributes.get("state_class")


def price_errors(
    hass: HomeAssistant, source: str, entity_id: str | None, fixed: float | None
) -> dict[str, str]:
    """What is missing or wrong for the chosen price source."""
    if source == "fixed" and fixed is None:
        return {CONF_PRICE_FIXED: "required"}
    if source != "entity":
        return {}
    if not entity_id:
        return {CONF_PRICE_ENTITY: "required"}
    state = hass.states.get(entity_id)
    if state is None:
        return {CONF_PRICE_ENTITY: "unknown_entity"}
    found = price_unit(state.attributes.get("unit_of_measurement"))
    # "812 EUR" from a running total is an amount of money, not a price.
    total = state.attributes.get("state_class") in ("total", "total_increasing")
    if found is None or (found[1] is None and total):
        return {CONF_PRICE_ENTITY: "price_unit"}
    return {}


def validate(
    hass: HomeAssistant, conf: dict[str, Any], entry: ConfigEntry | None = None
) -> tuple[dict[str, Any], dict[str, str]]:
    """Check a complete configuration. Returns (cleaned config, errors by field)."""
    errors: dict[str, str] = {}
    out: dict[str, Any] = {}

    def entity(key: str, value: Any, domains: tuple[str, ...]) -> str | None:
        if value in (None, ""):
            return None
        if not isinstance(value, str) or value.split(".", 1)[0] not in domains:
            errors[key] = "wrong_type"
            return None
        if hass.states.get(value) is None:
            errors[key] = "unknown_entity"
            return None
        return value

    def number(
        key: str, value: Any, low: float, high: float, default: float | None = None
    ) -> float | None:
        if value == "" and default is not None:
            errors[key] = "required"  # emptied by the user: no silent default
            return default
        if value in (None, ""):
            return default
        try:
            v = float(value)
        except (TypeError, ValueError):
            errors[key] = "not_a_number"
            return default
        if not low <= v <= high:
            errors[key] = "out_of_range"
        return v

    for key in SENSOR_TEMP + SENSOR_ENERGY:
        v = entity(key, conf.get(key), ("sensor",))
        if v:
            out[key] = v
            if key in SENSOR_TEMP and lacks_statistics(hass.states.get(v)):  # type: ignore[arg-type]
                errors[key] = "no_statistics"
    for key in REQUIRED:
        if key not in out and key not in errors:
            errors[key] = "required"

    emitter = conf.get(CONF_EMITTER, "radiators")
    if emitter not in EMITTERS:
        errors[CONF_EMITTER] = "invalid"
    out[CONF_EMITTER] = emitter
    out[CONF_MAX_FLOW] = number(CONF_MAX_FLOW, conf.get(CONF_MAX_FLOW), 25, 80, 55.0)

    model = conf.get(CONF_CURVE_MODEL, "none")
    if model not in CURVE_MODELS:
        errors[CONF_CURVE_MODEL] = "invalid"
        model = "none"
    out[CONF_CURVE_MODEL] = model
    adjustable, fixed = CURVE_FIELDS[model]
    params_in = conf.get(CONF_CURVE_PARAMS) or {}
    ents_in = conf.get(CONF_CURVE_ENTITIES) or {}
    params: dict[str, float] = {}
    ents: dict[str, str] = {}
    cls = MODELS.get(model)
    for key in adjustable + fixed:
        default = cls.defaults[key] if cls else None
        if key in adjustable and cls:
            spec = cls().spec(key)
            low, high = spec.minimum, spec.maximum
        else:
            low, high = FIXED_RANGE
        v = number(f"curve.{key}", params_in.get(key), low, high, default)
        if v is not None:
            params[key] = v
    impossible = curve_error(model, params)
    if impossible:
        errors.setdefault(f"curve.{impossible}", "curve_impossible")
    for key in adjustable:
        v = entity(f"curve.{key}_entity", ents_in.get(key), ("number", "input_number", "sensor"))
        if v:
            ents[key] = v
    out[CONF_CURVE_PARAMS] = params
    out[CONF_CURVE_ENTITIES] = ents

    flags = []
    for i, value in enumerate(conf.get(CONF_FLAG_ENTITIES) or []):
        v = entity(f"flags.{i}", value, ("binary_sensor", "switch", "input_boolean"))
        if v:
            flags.append(v)
    if flags:
        out[CONF_FLAG_ENTITIES] = flags
    compressor = entity(
        CONF_COMPRESSOR, conf.get(CONF_COMPRESSOR), ("binary_sensor", "switch", "input_boolean")
    )
    if compressor:
        out[CONF_COMPRESSOR] = compressor
    sun = entity(CONF_SUN, conf.get(CONF_SUN), ("sensor",))
    if sun:
        out[CONF_SUN] = sun
    out[CONF_ADVICE] = bool(conf.get(CONF_ADVICE, True))
    source = conf.get(CONF_HEAT_SOURCE, "air_hp")
    if source not in HEAT_SOURCES:
        errors[CONF_HEAT_SOURCE] = "invalid"
        source = "air_hp"
    out[CONF_HEAT_SOURCE] = source
    out[CONF_DESIGN_OUTDOOR] = number(
        CONF_DESIGN_OUTDOOR, conf.get(CONF_DESIGN_OUTDOOR), -30, 5, -10.0
    )
    fuel = entity(CONF_FUEL, conf.get(CONF_FUEL), ("sensor",))
    if fuel:
        out[CONF_FUEL] = fuel
    for key, low, high in ((CONF_FUEL_FACTOR, 0.001, 10000), (CONF_FUEL_EFFICIENCY, 0.5, 1.1)):
        v = number(key, conf.get(key), low, high)
        if v is not None:
            out[key] = v
    power = entity(CONF_POWER, conf.get(CONF_POWER), ("sensor",))
    if power:
        out[CONF_POWER] = power
    price_source = conf.get(CONF_PRICE_SOURCE, "energy")
    if price_source not in PRICE_SOURCES:
        errors[CONF_PRICE_SOURCE] = "invalid"
        price_source = "energy"
    out[CONF_PRICE_SOURCE] = price_source
    # Values of a price source that is not chosen are hidden on the page: an
    # outdated one is dropped instead of blocking every save.
    chosen = set(errors)
    price_entity = entity(
        CONF_PRICE_ENTITY, conf.get(CONF_PRICE_ENTITY), ("sensor", "input_number", "number")
    )
    price_fixed = number(CONF_PRICE_FIXED, conf.get(CONF_PRICE_FIXED), 0, MAX_PRICE)
    for key, source_name, value in (
        (CONF_PRICE_ENTITY, "entity", price_entity),
        (CONF_PRICE_FIXED, "fixed", price_fixed),
    ):
        if price_source != source_name and key in set(errors) - chosen:
            del errors[key]
        elif value is not None:
            out[key] = value
    for key, error in price_errors(hass, price_source, price_entity, price_fixed).items():
        errors.setdefault(key, error)
    fixed_costs = number(CONF_FIXED_COSTS, conf.get(CONF_FIXED_COSTS), 0, MAX_FIXED_COSTS)
    if fixed_costs is not None:
        out[CONF_FIXED_COSTS] = fixed_costs
    out[CONF_PV_SHARE] = bool(conf.get(CONF_PV_SHARE, True))
    src_temp = entity(CONF_SOURCE_TEMP, conf.get(CONF_SOURCE_TEMP), ("sensor",))
    if src_temp:
        out[CONF_SOURCE_TEMP] = src_temp

    rooms: dict[str, Any] = {}
    for entity_id, room in (conf.get(CONF_ROOMS) or {}).items():
        v = entity(f"rooms.{entity_id}", entity_id, ("sensor",))
        if not v:
            continue
        if lacks_statistics(hass.states.get(v)):  # type: ignore[arg-type]
            errors[f"rooms.{v}"] = "no_statistics"
        rooms[v] = {
            "name": str(room.get("name") or v),
            CONF_ROOM_TARGET: number(f"rooms.{v}.target", room.get(CONF_ROOM_TARGET), 10, 28, 21.0),
            CONF_ROOM_WEIGHT: number(f"rooms.{v}.weight", room.get(CONF_ROOM_WEIGHT), 0, 3, 1.0),
            CONF_ROOM_EXTRA_HEAT: bool(room.get(CONF_ROOM_EXTRA_HEAT)),
        }
    if not rooms:
        errors[CONF_ROOMS] = "required"
    out[CONF_ROOMS] = rooms

    if conf.get(CONF_DATA_FROM):
        out[CONF_DATA_FROM] = str(conf[CONF_DATA_FROM])
        if in_future(conf[CONF_DATA_FROM]):
            errors[CONF_DATA_FROM] = "in_future"
    out[CONF_LOOKBACK_DAYS] = number(CONF_LOOKBACK_DAYS, conf.get(CONF_LOOKBACK_DAYS), 14, 365, 60)
    out[CONF_NIGHT_START] = number(CONF_NIGHT_START, conf.get(CONF_NIGHT_START), 0, 23, 23)
    out[CONF_NIGHT_END] = number(CONF_NIGHT_END, conf.get(CONF_NIGHT_END), 0, 23, 6)
    for key in (CONF_LOOKBACK_DAYS, CONF_NIGHT_START, CONF_NIGHT_END):
        out[key] = int(out[key])  # full days and hours
    if out[CONF_NIGHT_START] == out[CONF_NIGHT_END]:
        errors.setdefault(CONF_NIGHT_END, "same_night")
    out[CONF_MAX_VALID_ROOM] = number(
        CONF_MAX_VALID_ROOM, conf.get(CONF_MAX_VALID_ROOM), 20, 30, 24
    )

    vrooms = list(conf.get(CONF_VIRTUAL_ROOMS) or [])
    if vrooms:
        out[CONF_VIRTUAL_ROOMS] = vrooms
    write = bool(conf.get(CONF_VIRTUAL_WRITE))
    accept = bool(conf.get(CONF_VIRTUAL_ACCEPT))
    target = entity(CONF_VIRTUAL_TARGET, conf.get(CONF_VIRTUAL_TARGET), ("number", "input_number"))
    if write and not vrooms:
        errors[CONF_VIRTUAL_ROOMS] = "required"
    if write and not target and CONF_VIRTUAL_TARGET not in errors:
        errors[CONF_VIRTUAL_TARGET] = "required"
    if write and not accept:
        errors[CONF_VIRTUAL_ACCEPT] = "accept_required"
    out[CONF_VIRTUAL_WRITE] = write
    out[CONF_VIRTUAL_ACCEPT] = accept
    if target:
        out[CONF_VIRTUAL_TARGET] = target
    stop = number(CONF_VIRTUAL_STOP_VALUE, conf.get(CONF_VIRTUAL_STOP_VALUE), *STOP_RANGE)
    if stop is not None:
        out[CONF_VIRTUAL_STOP_VALUE] = stop
    problem = virtual_error(hass, entry, vrooms, list(rooms), write, target, stop)
    if problem:
        errors.setdefault(*problem)
    return out, errors


def _entry(hass: HomeAssistant, entry_id: str):
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/applied",
        vol.Required("entry_id"): str,
        # what the page showed; other values are never taken over
        vol.Required("params"): {str: vol.Coerce(float)},
    }
)
@websocket_api.async_response
async def ws_applied(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The user has set the recommendation: start observing, take over typed values."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Entry not loaded")
        return
    coordinator = entry.runtime_data
    if coordinator.typed_params(msg["params"]) and not connection.user.is_admin:
        # Taking them over changes the settings.
        connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Administrators only")
        return
    ok = await coordinator.async_applied(msg["params"])
    connection.send_result(msg["id"], {"applied": ok})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/config", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_config(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Current configuration plus everything the settings page needs."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Entry not loaded")
        return
    conf = entry.runtime_data.conf
    tariffs = (await energy_dashboard(hass, conf.get(CONF_HEAT_SOURCE, "air_hp")))["tariffs"]
    connection.send_result(
        msg["id"],
        {
            "config": conf,
            "entities": _entities(hass),
            "emitters": EMITTERS,
            "heat_sources": HEAT_SOURCES,
            "curve_models": CURVE_MODELS,
            "curve_info": _curve_info(),
            "baseline_ts": (entry.runtime_data.baseline or {}).get("ts"),
            "price_sources": PRICE_SOURCES,
            "energy_price": {
                "entity": ", ".join(t["entity"] for t in tariffs if t["entity"]) or None,
                "number": next((t["number"] for t in tariffs if t["number"] is not None), None),
            },
            "currency": hass.config.currency,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/update",
        vol.Required("entry_id"): str,
        vol.Required("config"): dict,
        # the settings the form was filled with
        vol.Optional("base"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_update(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Validate and save; the entry reloads with the new settings."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Entry not loaded")
        return
    if "base" in msg and msg["base"] != dict(entry.options or entry.data):
        # An old form must not undo what was changed elsewhere since.
        connection.send_result(msg["id"], {"saved": False, "changed": True, "errors": {}})
        return
    conf, errors = validate(hass, msg["config"], entry)
    if conf.get(CONF_FLOW_TARGET) and circuit_taken(hass, entry, conf[CONF_FLOW_TARGET]):
        errors.setdefault(CONF_FLOW_TARGET, "already_used")
    if errors:
        connection.send_result(msg["id"], {"saved": False, "errors": errors})
        return
    hass.config_entries.async_update_entry(entry, options=conf)
    connection.send_result(msg["id"], {"saved": True, "errors": {}, "config": conf})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/restore_preview", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@callback
def ws_restore_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """What restoring the original settings would change (nothing is written)."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Entry not loaded")
        return
    coordinator = entry.runtime_data
    actions, skipped = coordinator.plan_restore()
    connection.send_result(
        msg["id"],
        {
            "baseline_ts": (coordinator.baseline or {}).get("ts"),
            "actions": [
                {"entity_id": a.entity_id, "current": a.current, "baseline": a.baseline}
                for a in actions
            ],
            "skipped": skipped,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/restore_apply",
        vol.Required("entry_id"): str,
        vol.Required("actions"): [dict],
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_restore_apply(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Write exactly the previewed values (each skipped if it changed since)."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Entry not loaded")
        return
    coordinator = entry.runtime_data
    shown = {
        a.get("entity_id"): (str(a.get("current")), str(a.get("baseline"))) for a in msg["actions"]
    }
    actions, not_possible = coordinator.plan_restore()
    # Only what the user saw: the target value must be the one shown (the
    # saved original settings may have been renewed since the preview), and an
    # entity whose current value changed since is skipped by async_restore.
    previewed = []
    target_changed: dict[str, str] = {}
    for a in actions:
        if a.entity_id not in shown:
            continue
        current, target = shown[a.entity_id]
        if not same_value(a.baseline, target):
            target_changed[a.entity_id] = "changed_since_preview"
            continue
        previewed.append(type(a)(a.entity_id, a.domain, a.service, a.data, current, a.baseline))
    done, skipped, failed = await coordinator.async_restore(previewed)
    # Everything the user saw is accounted for, e.g. what went offline since.
    planned = {a.entity_id for a in actions}
    gone = {k: not_possible.get(k, "already_set") for k in shown if k not in planned}
    skipped = {**gone, **target_changed, **skipped}
    connection.send_result(
        msg["id"],
        {
            "done": [{"entity_id": a.entity_id, "baseline": a.baseline} for a in done],
            "skipped": skipped,
            "failed": failed,
        },
    )


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/stop_automatic", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_stop_automatic(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Switch automatic mode off (writes the stop value) and keep it off."""
    entry = _entry(hass, msg["entry_id"])
    if entry is None:
        connection.send_error(msg["id"], "not_found", "Entry not loaded")
        return
    coordinator = entry.runtime_data
    stopped, kept = True, None
    if coordinator.virtual is not None:
        stopped = await coordinator.virtual.async_set_write(False)
        kept = coordinator.virtual.kept_value()
    conf = dict(coordinator.conf)
    if conf.get(CONF_VIRTUAL_WRITE):
        conf[CONF_VIRTUAL_WRITE] = False
        hass.config_entries.async_update_entry(entry, options=conf)
    connection.send_result(msg["id"], {"stopped": stopped, "kept": kept})
