"""Config and options flow for Heat Curve Advisor."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    selector,
)
import voluptuous as vol

from .analysis.curves import MODELS, curve_error
from .analysis.sources import HEAT_SOURCES
from .analysis.suggest import EntityInfo, is_clear, suggest, suggest_rooms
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
    DEFAULT_LOOKBACK_DAYS,
    DEFAULT_MAX_FLOW,
    DEFAULT_ROOM_TARGET,
    DOMAIN,
    EMITTERS,
    FIXED_RANGE,
    MAX_FIXED_COSTS,
    MAX_PRICE,
    PRICE_SOURCES,
    STOP_RANGE,
)
from .settings import circuit_taken, in_future, lacks_statistics, price_errors, virtual_error

# Fields of the circuit and the energy step (cleared when left empty).
CIRCUIT_KEYS = [
    CONF_HEAT_SOURCE,
    CONF_DESIGN_OUTDOOR,
    CONF_EMITTER,
    CONF_FLOW_TARGET,
    CONF_FLOW_ACTUAL,
    CONF_RETURN,
    CONF_MAX_FLOW,
    CONF_CURVE_MODEL,
]
# Core sensors that can be changed with "Reconfigure" (curve model: options).
RECONFIGURE_KEYS = [
    CONF_OUTDOOR,
    CONF_OUTDOOR_DAMPED,
    *[k for k in CIRCUIT_KEYS if k != CONF_CURVE_MODEL],
]
ENERGY_KEYS = [
    CONF_HEAT_HEATING,
    CONF_ELEC_HEATING,
    CONF_HEAT_DHW,
    CONF_ELEC_DHW,
    CONF_FLAG_ENTITIES,
    CONF_COMPRESSOR,
    CONF_SUN,
    CONF_FUEL,
    CONF_FUEL_FACTOR,
    CONF_FUEL_EFFICIENCY,
    CONF_SOURCE_TEMP,
    CONF_POWER,
    CONF_PRICE_SOURCE,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FIXED,
    CONF_FIXED_COSTS,
    CONF_PV_SHARE,
]

# Why a saved setting is not written back.
SKIP_REASONS = {
    "de": {
        "missing": "gibt es nicht mehr",
        "unavailable": "gerade nicht erreichbar",
        "invalid": "gesicherter Wert ist keine Zahl",
        "unit_changed": "Einheit hat sich geändert",
        "out_of_range": "außerhalb des erlaubten Bereichs",
        "option_missing": "Auswahl gibt es nicht mehr",
        "changed_since_preview": "wurde inzwischen geändert",
        "virtual_target": "wird von der Automatik beschrieben, keine Einstellung",
    },
    "en": {
        "missing": "no longer exists",
        "unavailable": "not reachable right now",
        "invalid": "the saved value is not a number",
        "unit_changed": "the unit has changed",
        "out_of_range": "outside the allowed range",
        "option_missing": "this option no longer exists",
        "changed_since_preview": "has been changed meanwhile",
        "virtual_target": "written by automatic mode, not a setting",
    },
}

STOP_FAILED = {
    "de": "\n\n**Achtung:** Der Wert beim Stoppen ließ sich nicht schreiben. In der "
    "Heizungsregelung steht noch die letzte virtuelle Raumtemperatur. Bitte dort selbst "
    "zurücksetzen.",
    "en": "\n\n**Attention:** The stop value could not be written. The heating controller "
    "still holds the last virtual room temperature. Please reset it there yourself.",
}

STOP_KEPT = {
    "de": "\n\n**Achtung:** In `{target}` steht vermutlich noch die letzte virtuelle "
    "Raumtemperatur ({value}), denn es ist kein Wert beim Stoppen eingestellt. Bitte am "
    "Regler prüfen und zurücksetzen.",
    "en": "\n\n**Attention:** `{target}` probably still holds the last virtual room temperature "
    "({value}) because no stop value is set. Please check and reset it on your controller.",
}
OBSERVING = {
    "de": "Eine Beobachtungsphase wurde gestartet.",
    "en": "An observation period has started.",
}

TEMP_SENSOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="temperature")
)
ENERGY_SENSOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="energy")
)
ROOM_SENSORS = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="temperature", multiple=True)
)
FLAG_ENTITIES = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain=["binary_sensor", "switch", "input_boolean"], multiple=True
    )
)
PARAM_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["number", "input_number", "sensor"])
)
COMPRESSOR_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["binary_sensor", "switch", "input_boolean"])
)
FUEL_METER = selector.EntitySelector(
    selector.EntitySelectorConfig(
        domain="sensor", device_class=["gas", "volume", "energy", "weight"]
    )
)
POWER_SENSOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="power")
)
PRICE_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["sensor", "input_number", "number"])
)
SUN_SENSOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class=["power", "irradiance", "energy"])
)
WRITE_TARGET = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["number", "input_number"])
)


def _number(
    minimum: float, maximum: float, step: float | str, unit: str | None = None
) -> selector.NumberSelector:
    config = selector.NumberSelectorConfig(
        min=minimum,
        max=maximum,
        step=step,
        mode=selector.NumberSelectorMode.BOX,
    )
    if unit is not None:  # the selector rejects an empty unit
        config["unit_of_measurement"] = unit
    return selector.NumberSelector(config)


def _select(options: list[str], key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=key,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _opt(key: str, value: Any) -> vol.Optional:
    """Optional field pre-filled with a value (or suggestion) if known."""
    if value in (None, "", []):
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": value})


def _req(key: str, value: Any) -> vol.Required:
    if value in (None, "", []):
        return vol.Required(key)
    return vol.Required(key, description={"suggested_value": value})


def _entity_infos(hass: HomeAssistant) -> list[EntityInfo]:
    """Collect what the suggestion rules need, locally from the registries."""
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    infos: list[EntityInfo] = []
    for state in hass.states.async_all(("sensor", "binary_sensor")):
        entry = ent_reg.async_get(state.entity_id)
        area = entry.area_id if entry else None
        if area is None and entry and entry.device_id:
            device = dev_reg.async_get(entry.device_id)
            area = device.area_id if device else None
        try:
            value: float | None = float(state.state)
        except ValueError:
            value = None
        if value is not None and state.attributes.get("unit_of_measurement") == "°F":
            value = (value - 32) * 5 / 9
        infos.append(
            EntityInfo(
                entity_id=state.entity_id,
                name=str(state.attributes.get("friendly_name", "")),
                device_class=state.attributes.get("device_class"),
                unit=state.attributes.get("unit_of_measurement"),
                state_class=state.attributes.get("state_class"),
                area=area,
                value=value,
                entity_category=entry.entity_category if entry else None,
            )
        )
    return infos


class _FlowBase:
    """Shared step logic for config and options flow."""

    hass: HomeAssistant
    _data: dict[str, Any]
    _suggestions: dict[str, list[tuple[str, int]]]
    _room_queue: list[str]
    _answered: set[str]  # fields the user has seen and sent
    _bad_room: str = ""  # room sensor that cannot be used

    def _init_suggestions(self) -> None:
        infos = _entity_infos(self.hass)
        # The flow target of another circuit cannot be chosen again.
        used = {
            (e.options or e.data).get(CONF_FLOW_TARGET)
            for e in self.hass.config_entries.async_entries(DOMAIN)
        }
        self._suggestions = {
            key: [c for c in cands if key != CONF_FLOW_TARGET or c[0] not in used]
            for key, cands in suggest(infos).items()
        }
        self._suggested_rooms = suggest_rooms(infos)

    def _value(self, key: str) -> Any:
        """Current value, else a clear suggestion."""
        if key in self._data or key in self._answered:
            return self._data.get(key)  # emptied on purpose: stays empty
        cands = self._suggestions.get(key, [])
        return cands[0][0] if cands and is_clear(cands) else None

    def _hints(self, keys: list[str]) -> str:
        """Text listing candidates for fields without a clear suggestion."""
        lines = []
        for key in keys:
            cands = self._suggestions.get(key, [])
            if (
                key not in self._data
                and key not in self._answered
                and cands
                and not is_clear(cands)
            ):
                lines.append(f"- {key}: " + ", ".join(c[0] for c in cands))
        # Language-neutral marker; empty when there is nothing to show (an
        # empty line followed by "-" would be rendered as a heading).
        return ("\n\n🔎\n" + "\n".join(lines)) if lines else ""

    def _check_statistics(self, keys: list[str]) -> dict[str, str]:
        """Selected sensors must exist and have long-term statistics."""
        errors: dict[str, str] = {}
        for key in keys:
            entity_id = self._data.get(key)
            if not entity_id:
                continue
            state = self.hass.states.get(entity_id)
            if state is None:
                errors[key] = "unknown_entity"
            elif lacks_statistics(state):
                errors[key] = "no_statistics"
        return errors

    def _check_energy(self) -> dict[str, str]:
        """The chosen price source needs its entity or number."""
        return price_errors(
            self.hass,
            self._data.get(CONF_PRICE_SOURCE, "energy"),
            self._data.get(CONF_PRICE_ENTITY),
            self._data.get(CONF_PRICE_FIXED),
        )

    def _check_data_from(self) -> dict[str, str]:
        """A start in the future would hide all data."""
        return {CONF_DATA_FROM: "in_future"} if in_future(self._data.get(CONF_DATA_FROM)) else {}

    def _check_rooms(self, selected: list[str]) -> dict[str, str]:
        """At least one room, all of them with long-term statistics."""
        if not selected:
            return {CONF_ROOMS: "rooms_required"}
        for entity_id in selected:
            state = self.hass.states.get(entity_id)
            if state is None or lacks_statistics(state):
                self._bad_room = entity_id
                return {CONF_ROOMS: "room_no_statistics"}
        return {}

    def _clean(self, user_input: dict[str, Any], keys: list[str]) -> None:
        """Store input; drop optional fields that were cleared."""
        self._answered.update(keys)
        for key in keys:
            if key in user_input and user_input[key] not in (None, "", []):
                self._data[key] = user_input[key]
            else:
                self._data.pop(key, None)

    # --- schemas -------------------------------------------------------

    def _schema_general(self) -> vol.Schema:
        return vol.Schema(
            {
                _req(CONF_OUTDOOR, self._value(CONF_OUTDOOR)): TEMP_SENSOR,
                _opt(CONF_OUTDOOR_DAMPED, self._value(CONF_OUTDOOR_DAMPED)): TEMP_SENSOR,
            }
        )

    def _schema_circuit(self) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(
                    CONF_HEAT_SOURCE, default=self._data.get(CONF_HEAT_SOURCE, "air_hp")
                ): _select(HEAT_SOURCES, "heat_source"),
                vol.Required(
                    CONF_EMITTER, default=self._data.get(CONF_EMITTER, "radiators")
                ): _select(EMITTERS, "emitter"),
                _req(CONF_FLOW_TARGET, self._value(CONF_FLOW_TARGET)): TEMP_SENSOR,
                _opt(CONF_FLOW_ACTUAL, self._value(CONF_FLOW_ACTUAL)): TEMP_SENSOR,
                _opt(CONF_RETURN, self._value(CONF_RETURN)): TEMP_SENSOR,
                vol.Required(
                    CONF_MAX_FLOW, default=self._data.get(CONF_MAX_FLOW, DEFAULT_MAX_FLOW)
                ): _number(25, 80, 1, UnitOfTemperature.CELSIUS),
                vol.Required(
                    CONF_DESIGN_OUTDOOR, default=self._data.get(CONF_DESIGN_OUTDOOR, -10.0)
                ): _number(-30, 5, 1, UnitOfTemperature.CELSIUS),
                vol.Required(
                    CONF_CURVE_MODEL, default=self._data.get(CONF_CURVE_MODEL, "none")
                ): _select(CURVE_MODELS, "curve_model"),
            }
        )

    def _schema_curve(self) -> vol.Schema:
        model = self._data[CONF_CURVE_MODEL]
        adjustable, fixed = CURVE_FIELDS[model]
        defaults = MODELS[model].defaults
        params = self._data.get(CONF_CURVE_PARAMS, {})
        entities = self._data.get(CONF_CURVE_ENTITIES, {})
        schema: dict[Any, Any] = {}
        for key in adjustable:
            spec = MODELS[model]().spec(key)
            schema[vol.Required(key, default=params.get(key, defaults[key]))] = _number(
                spec.minimum, spec.maximum, spec.step
            )
            schema[_opt(f"{key}_entity", entities.get(key))] = PARAM_ENTITY
        for key in fixed:
            schema[vol.Required(key, default=params.get(key, defaults[key]))] = _number(
                *FIXED_RANGE, 0.5, UnitOfTemperature.CELSIUS
            )
        return vol.Schema(schema)

    def _schema_energy(self) -> vol.Schema:
        return vol.Schema(
            {
                _opt(CONF_HEAT_HEATING, self._value(CONF_HEAT_HEATING)): ENERGY_SENSOR,
                _opt(CONF_ELEC_HEATING, self._value(CONF_ELEC_HEATING)): ENERGY_SENSOR,
                _opt(CONF_HEAT_DHW, self._value(CONF_HEAT_DHW)): ENERGY_SENSOR,
                _opt(CONF_ELEC_DHW, self._value(CONF_ELEC_DHW)): ENERGY_SENSOR,
                _opt(CONF_FLAG_ENTITIES, self._data.get(CONF_FLAG_ENTITIES)): FLAG_ENTITIES,
                _opt(CONF_COMPRESSOR, self._value(CONF_COMPRESSOR)): COMPRESSOR_ENTITY,
                _opt(CONF_SUN, self._value(CONF_SUN)): SUN_SENSOR,
                _opt(CONF_FUEL, self._value(CONF_FUEL)): FUEL_METER,
                _opt(CONF_FUEL_FACTOR, self._data.get(CONF_FUEL_FACTOR)): _number(
                    0.001, 10000, "any"
                ),
                _opt(CONF_FUEL_EFFICIENCY, self._data.get(CONF_FUEL_EFFICIENCY)): _number(
                    0.5, 1.1, 0.01
                ),
                _opt(CONF_SOURCE_TEMP, self._value(CONF_SOURCE_TEMP)): TEMP_SENSOR,
                _opt(CONF_POWER, self._value(CONF_POWER)): POWER_SENSOR,
                vol.Required(
                    CONF_PRICE_SOURCE, default=self._data.get(CONF_PRICE_SOURCE, "energy")
                ): _select(PRICE_SOURCES, "price_source"),
                _opt(CONF_PRICE_ENTITY, self._data.get(CONF_PRICE_ENTITY)): PRICE_ENTITY,
                _opt(CONF_PRICE_FIXED, self._data.get(CONF_PRICE_FIXED)): _number(
                    0, MAX_PRICE, "any"
                ),
                _opt(CONF_FIXED_COSTS, self._data.get(CONF_FIXED_COSTS)): _number(
                    0, MAX_FIXED_COSTS, 0.01
                ),
                vol.Required(
                    CONF_PV_SHARE, default=self._data.get(CONF_PV_SHARE, True)
                ): selector.BooleanSelector(),
            }
        )

    def _schema_rooms(self, selected: list[str] | None = None) -> vol.Schema:
        current = selected or list(self._data.get(CONF_ROOMS, {})) or self._suggested_rooms
        return vol.Schema({_req(CONF_ROOMS, current): ROOM_SENSORS})

    def _schema_room(self, entity_id: str) -> vol.Schema:
        room = self._data.get(CONF_ROOMS, {}).get(entity_id, {})
        return vol.Schema(
            {
                vol.Required(
                    CONF_ROOM_TARGET, default=room.get(CONF_ROOM_TARGET, DEFAULT_ROOM_TARGET)
                ): _number(10, 28, 0.5, UnitOfTemperature.CELSIUS),
                vol.Required(CONF_ROOM_WEIGHT, default=room.get(CONF_ROOM_WEIGHT, 1)): _number(
                    0, 3, 1
                ),
                vol.Required(
                    CONF_ROOM_EXTRA_HEAT, default=room.get(CONF_ROOM_EXTRA_HEAT, False)
                ): selector.BooleanSelector(),
            }
        )

    def _room_name(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return str(state.attributes.get("friendly_name", entity_id)) if state else entity_id

    # --- input handling ------------------------------------------------

    def _store_curve(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Store the curve; returns errors (a curve that cannot exist)."""
        model = self._data[CONF_CURVE_MODEL]
        adjustable, fixed = CURVE_FIELDS[model]
        self._data[CONF_CURVE_PARAMS] = {
            k: float(user_input[k]) for k in adjustable + fixed if k in user_input
        }
        self._data[CONF_CURVE_ENTITIES] = {
            k: user_input[f"{k}_entity"] for k in adjustable if user_input.get(f"{k}_entity")
        }
        impossible = curve_error(model, self._data[CONF_CURVE_PARAMS])
        return {impossible: "curve_impossible"} if impossible else {}

    def _start_rooms(self, selected: list[str]) -> None:
        old = self._data.get(CONF_ROOMS, {})
        self._data[CONF_ROOMS] = {eid: old.get(eid, {}) for eid in selected}
        self._room_queue = list(selected)

    def _store_room(self, entity_id: str, user_input: dict[str, Any]) -> None:
        self._data[CONF_ROOMS][entity_id] = {
            "name": self._room_name(entity_id),
            CONF_ROOM_TARGET: float(user_input[CONF_ROOM_TARGET]),
            CONF_ROOM_WEIGHT: float(user_input[CONF_ROOM_WEIGHT]),
            CONF_ROOM_EXTRA_HEAT: bool(user_input[CONF_ROOM_EXTRA_HEAT]),
        }


class HeatCurveAdvisorConfigFlow(_FlowBase, ConfigFlow, domain=DOMAIN):
    """Initial setup."""

    VERSION = 1

    def __init__(self) -> None:
        self._data = {}
        self._suggestions = {}
        self._suggested_rooms: list[str] = []
        self._room_queue = []
        self._answered = set()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: name and outdoor temperature."""
        if not self._suggestions:
            self._init_suggestions()
        if user_input is not None:
            self._data[CONF_NAME] = user_input[CONF_NAME]
            self._clean(user_input, [CONF_OUTDOOR, CONF_OUTDOOR_DAMPED, CONF_DATA_FROM])
            errors = self._check_statistics([CONF_OUTDOOR, CONF_OUTDOOR_DAMPED])
            errors.update(self._check_data_from())
            if not errors:
                return await self.async_step_circuit()
        else:
            errors = {}
        schema = (
            vol.Schema(
                {
                    vol.Required(
                        CONF_NAME, default=self._data.get(CONF_NAME, "Heat Curve Advisor")
                    ): str
                }
            )
            .extend(self._schema_general().schema)
            .extend(
                {_opt(CONF_DATA_FROM, self._data.get(CONF_DATA_FROM)): selector.DateTimeSelector()}
            )
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"hints": self._hints([CONF_OUTDOOR, CONF_OUTDOOR_DAMPED])},
        )

    async def async_step_circuit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: heating circuit and curve model."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._clean(
                user_input,
                CIRCUIT_KEYS,
            )
            errors = self._check_statistics([CONF_FLOW_TARGET, CONF_FLOW_ACTUAL, CONF_RETURN])
            if circuit_taken(self.hass, None, self._data.get(CONF_FLOW_TARGET, "")):
                errors[CONF_FLOW_TARGET] = "already_used"
            if not errors:
                # One entry per heating circuit. A setup left open in another
                # window must not block this one.
                await self.async_set_unique_id(
                    self._data[CONF_FLOW_TARGET], raise_on_progress=False
                )
                self._abort_if_unique_id_configured()
                if self._data[CONF_CURVE_MODEL] == "none":
                    return await self.async_step_energy()
                return await self.async_step_curve()
        return self.async_show_form(
            step_id="circuit",
            data_schema=self._schema_circuit(),
            errors=errors,
            description_placeholders={
                "hints": self._hints([CONF_FLOW_TARGET, CONF_FLOW_ACTUAL, CONF_RETURN])
            },
        )

    async def async_step_curve(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 3: current heating curve parameters."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._store_curve(user_input)
            if not errors:
                return await self.async_step_energy()
        return self.async_show_form(
            step_id="curve", data_schema=self._schema_curve(), errors=errors
        )

    async def async_step_energy(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 4: energy meters and status entities."""
        keys = ENERGY_KEYS
        errors: dict[str, str] = {}
        if user_input is not None:
            self._clean(user_input, keys)
            errors = self._check_energy()
            if not errors:
                return await self.async_step_rooms()
        return self.async_show_form(
            step_id="energy",
            data_schema=self._schema_energy(),
            errors=errors,
            description_placeholders={
                "hints": self._hints(
                    [CONF_HEAT_HEATING, CONF_ELEC_HEATING, CONF_HEAT_DHW, CONF_ELEC_DHW]
                )
            },
        )

    async def async_step_rooms(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 5: room sensors."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._check_rooms(user_input[CONF_ROOMS])
            if not errors:
                self._start_rooms(user_input[CONF_ROOMS])
                return await self.async_step_room()
        return self.async_show_form(
            step_id="rooms",
            data_schema=self._schema_rooms(user_input[CONF_ROOMS] if user_input else None),
            errors=errors,
            description_placeholders={"sensor": self._bad_room},
        )

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 6 (per room): target, weight, extra heat source."""
        if user_input is not None:
            self._store_room(self._room_queue.pop(0), user_input)
        if not self._room_queue:
            return self.async_create_entry(title=self._data.pop(CONF_NAME), data=self._data)
        entity_id = self._room_queue[0]
        return self.async_show_form(
            step_id="room",
            data_schema=self._schema_room(entity_id),
            description_placeholders={"room": self._room_name(entity_id)},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the core sensors of the heating circuit without removing the entry."""
        entry = self._get_reconfigure_entry()
        if not self._data:
            # Options replace the setup data entirely: a field cleared there
            # must not come back, not even as a suggestion.
            self._data = dict(entry.options or entry.data)
        errors: dict[str, str] = {}
        if user_input is not None:
            self._clean(user_input, RECONFIGURE_KEYS)
            errors = self._check_statistics(
                [CONF_OUTDOOR, CONF_OUTDOOR_DAMPED, CONF_FLOW_TARGET, CONF_FLOW_ACTUAL, CONF_RETURN]
            )
            if circuit_taken(self.hass, entry, self._data.get(CONF_FLOW_TARGET, "")):
                errors[CONF_FLOW_TARGET] = "already_used"
            if not errors:
                # The update listener reloads the entry.
                if entry.options:
                    return self.async_update_and_abort(entry, options=self._data)
                return self.async_update_and_abort(entry, data=self._data)
        general = self._schema_general().schema
        circuit = {
            k: v for k, v in self._schema_circuit().schema.items() if str(k) != CONF_CURVE_MODEL
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema({**general, **circuit}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options flow."""
        return HeatCurveAdvisorOptionsFlow()


class HeatCurveAdvisorOptionsFlow(_FlowBase, OptionsFlow):
    """Change settings later; menu based."""

    def __init__(self) -> None:
        self._data = {}
        self._suggestions = {}
        self._suggested_rooms = []
        self._room_queue = []
        self._restore_result: tuple[str, str, str] = ("-", "-", "")
        self._restore_plan: list[Any] = []
        self._removing = False
        self._stop_failed = False
        self._answered = set()
        self._virtual_errors: dict[str, str] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Main menu."""
        if not self._data:
            self._data = dict(self.config_entry.options or self.config_entry.data)
        menu = ["general", "circuit"]
        if self._data.get(CONF_CURVE_MODEL, "none") != "none":
            menu.append("curve")
        menu += ["energy", "rooms", "advanced", "virtual", "baseline", "restore"]
        coordinator = self._coordinator()
        if coordinator is not None and coordinator.pre_restore:
            menu.append("undo_restore")
        menu += ["remove", "finish"]
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_general(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Outdoor temperature."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._clean(user_input, [CONF_OUTDOOR, CONF_OUTDOOR_DAMPED])
            errors = self._check_statistics([CONF_OUTDOOR, CONF_OUTDOOR_DAMPED])
            if not errors:
                return await self.async_step_init()
        return self.async_show_form(
            step_id="general",
            data_schema=self._schema_general(),
            errors=errors,
            description_placeholders={"hints": ""},
        )

    async def async_step_circuit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Heating circuit."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._clean(
                user_input,
                CIRCUIT_KEYS,
            )
            errors = self._check_statistics([CONF_FLOW_TARGET, CONF_FLOW_ACTUAL, CONF_RETURN])
            if circuit_taken(self.hass, self.config_entry, self._data.get(CONF_FLOW_TARGET, "")):
                errors[CONF_FLOW_TARGET] = "already_used"
            if not errors:
                if self._data[CONF_CURVE_MODEL] != "none":
                    return await self.async_step_curve()
                # Without a curve type there are no fields to clear these later.
                self._data[CONF_CURVE_PARAMS] = {}
                self._data[CONF_CURVE_ENTITIES] = {}
                return await self.async_step_init()
        return self.async_show_form(
            step_id="circuit",
            data_schema=self._schema_circuit(),
            errors=errors,
            description_placeholders={"hints": ""},
        )

    async def async_step_curve(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Heating curve parameters."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._store_curve(user_input)
            if not errors:
                return await self.async_step_init()
        return self.async_show_form(
            step_id="curve", data_schema=self._schema_curve(), errors=errors
        )

    async def async_step_energy(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Energy meters."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._clean(user_input, ENERGY_KEYS)
            errors = self._check_energy()
            if not errors:
                return await self.async_step_init()
        return self.async_show_form(
            step_id="energy",
            data_schema=self._schema_energy(),
            errors=errors,
            description_placeholders={"hints": ""},
        )

    async def async_step_rooms(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Room sensors."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._check_rooms(user_input[CONF_ROOMS])
            if not errors:
                self._start_rooms(user_input[CONF_ROOMS])
                return await self.async_step_room()
        return self.async_show_form(
            step_id="rooms",
            data_schema=self._schema_rooms(user_input[CONF_ROOMS] if user_input else None),
            errors=errors,
            description_placeholders={"sensor": self._bad_room},
        )

    async def async_step_room(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Per room settings."""
        if user_input is not None:
            self._store_room(self._room_queue.pop(0), user_input)
        if not self._room_queue:
            return await self.async_step_init()
        entity_id = self._room_queue[0]
        return self.async_show_form(
            step_id="room",
            data_schema=self._schema_room(entity_id),
            description_placeholders={"room": self._room_name(entity_id)},
        )

    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Analysis window and filters."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._data.update({k: v for k, v in user_input.items() if k != CONF_DATA_FROM})
            self._clean(user_input, [CONF_DATA_FROM])
            if self._data[CONF_NIGHT_START] == self._data[CONF_NIGHT_END]:
                errors[CONF_NIGHT_END] = "same_night"
            errors.update(self._check_data_from())
            if not errors:
                return await self.async_step_init()
        schema = vol.Schema(
            {
                _opt(CONF_DATA_FROM, self._data.get(CONF_DATA_FROM)): selector.DateTimeSelector(),
                vol.Required(
                    CONF_LOOKBACK_DAYS,
                    default=self._data.get(CONF_LOOKBACK_DAYS, DEFAULT_LOOKBACK_DAYS),
                ): _number(14, 365, 1),
                vol.Required(
                    CONF_NIGHT_START, default=self._data.get(CONF_NIGHT_START, 23)
                ): _number(0, 23, 1),
                vol.Required(CONF_NIGHT_END, default=self._data.get(CONF_NIGHT_END, 6)): _number(
                    0, 23, 1
                ),
                vol.Required(
                    CONF_MAX_VALID_ROOM, default=self._data.get(CONF_MAX_VALID_ROOM, 24.0)
                ): _number(20, 30, 0.5, UnitOfTemperature.CELSIUS),
                vol.Required(
                    CONF_ADVICE, default=self._data.get(CONF_ADVICE, True)
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="advanced", data_schema=schema, errors=errors)

    async def async_step_virtual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Virtual room sensor; writing needs explicit risk acceptance."""
        errors, self._virtual_errors = self._virtual_errors, {}
        shown = self._data if user_input is None else user_input
        if user_input is not None:
            errors = {}
            write = user_input.get(CONF_VIRTUAL_WRITE, False)
            if write and not user_input.get(CONF_VIRTUAL_ACCEPT):
                errors[CONF_VIRTUAL_ACCEPT] = "accept_required"
            elif write and not user_input.get(CONF_VIRTUAL_TARGET):
                errors[CONF_VIRTUAL_TARGET] = "target_required"
            elif problem := virtual_error(
                self.hass,
                self.config_entry,
                user_input.get(CONF_VIRTUAL_ROOMS, []),
                list(self._data.get(CONF_ROOMS, {})),
                write,
                user_input.get(CONF_VIRTUAL_TARGET),
                user_input.get(CONF_VIRTUAL_STOP_VALUE),
            ):
                errors[problem[0]] = problem[1]
            else:
                self._clean(
                    user_input, [CONF_VIRTUAL_ROOMS, CONF_VIRTUAL_TARGET, CONF_VIRTUAL_STOP_VALUE]
                )
                self._data[CONF_VIRTUAL_WRITE] = write
                self._data[CONF_VIRTUAL_ACCEPT] = bool(user_input.get(CONF_VIRTUAL_ACCEPT))
                return await self.async_step_init()
        analysed_rooms = selector.EntitySelector(
            selector.EntitySelectorConfig(
                include_entities=list(self._data.get(CONF_ROOMS, {})), multiple=True
            )
        )
        schema = vol.Schema(
            {
                _opt(CONF_VIRTUAL_ROOMS, shown.get(CONF_VIRTUAL_ROOMS)): analysed_rooms,
                vol.Required(
                    CONF_VIRTUAL_WRITE, default=shown.get(CONF_VIRTUAL_WRITE, False)
                ): selector.BooleanSelector(),
                _opt(CONF_VIRTUAL_TARGET, shown.get(CONF_VIRTUAL_TARGET)): WRITE_TARGET,
                _opt(CONF_VIRTUAL_STOP_VALUE, shown.get(CONF_VIRTUAL_STOP_VALUE)): _number(
                    *STOP_RANGE, "any"
                ),
                vol.Required(
                    CONF_VIRTUAL_ACCEPT, default=shown.get(CONF_VIRTUAL_ACCEPT, False)
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="virtual", data_schema=schema, errors=errors)

    def _coordinator(self) -> Any:
        """Coordinator of the loaded entry (None if not loaded)."""
        return getattr(self.config_entry, "runtime_data", None)

    async def async_step_baseline(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the saved baseline; renew it only with confirmation."""
        coordinator = self._coordinator()
        if coordinator is None:
            return self.async_abort(reason="not_loaded")
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("renew") and not user_input.get("confirm"):
                errors["confirm"] = "confirm_required"
            else:
                if user_input.get("renew"):
                    await coordinator.async_update_baseline(force=True)
                return await self.async_step_init()
        base = coordinator.baseline or {}
        lines = [f"- {k}: {v}" for k, v in sorted(base.get("curve_params", {}).items())]
        lines += [
            f"- {eid}: {item['state']}" for eid, item in sorted(base.get("entities", {}).items())
        ]
        return self.async_show_form(
            step_id="baseline",
            data_schema=vol.Schema(
                {
                    vol.Required("renew", default=False): selector.BooleanSelector(),
                    vol.Required("confirm", default=False): selector.BooleanSelector(),
                }
            ),
            errors=errors,
            description_placeholders={
                "ts": base.get("ts", "-"),
                "values": "\n".join(lines) or "-",
            },
        )

    async def async_step_restore(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Write the original settings back - only after explicit confirmation."""
        return await self._restore_step("restore", "baseline", user_input)

    async def async_step_undo_restore(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Undo the last restore - only after explicit confirmation."""
        return await self._restore_step("undo_restore", "pre_restore", user_input)

    def _reasons(self, problems: dict[str, str]) -> str:
        """List of entities that are not restored, with the reason in words."""
        texts = SKIP_REASONS["de" if self.hass.config.language == "de" else "en"]
        return "\n".join(f"- {k}: {texts.get(v, v)}" for k, v in problems.items()) or "-"

    async def _restore_step(
        self, step_id: str, source: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Preview, then write exactly the previewed values after confirmation."""
        coordinator = self._coordinator()
        saved = None if coordinator is None else getattr(coordinator, source)
        if not saved:
            return self.async_abort(reason="no_baseline")
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get("confirm"):
                errors["confirm"] = "confirm_required"
            else:
                done, skipped, failed = await coordinator.async_restore(
                    self._restore_plan, undo=source == "pre_restore"
                )
                curve = set(coordinator.conf.get(CONF_CURVE_ENTITIES, {}).values())
                observing = any(a.entity_id in curve for a in done)
                self._restore_result = (
                    "\n".join(f"- {a.entity_id}: {a.current} -> {a.baseline}" for a in done) or "-",
                    self._reasons({**skipped, **failed}),
                    OBSERVING["de" if self.hass.config.language == "de" else "en"]
                    if observing
                    else "",
                )
                return await self.async_step_restore_result()
        actions, skipped = coordinator.plan_restore(source)
        self._restore_plan = actions
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(
                {vol.Required("confirm", default=False): selector.BooleanSelector()}
            ),
            errors=errors,
            description_placeholders={
                "ts": saved.get("ts", "-"),
                "changes": "\n".join(
                    f"- {a.entity_id}: {a.current} -> {a.baseline}" for a in actions
                )
                or "-",
                "skipped": self._reasons(skipped),
            },
        )

    async def async_step_restore_result(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Report what was written and what not."""
        if user_input is not None:
            if self._removing:
                return await self.async_step_remove_done()
            return await self.async_step_init()
        done, problems, observing = self._restore_result
        return self.async_show_form(
            step_id="restore_result",
            data_schema=vol.Schema({}),
            description_placeholders={
                "done": done,
                "problems": problems,
                "observing": observing,
            },
        )

    async def async_step_remove(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Guided removal: restore the original settings or keep the current ones."""
        if user_input is not None:
            self._removing = True
            coordinator = self._coordinator()
            # Automatic mode off first (writes the stop value if configured).
            if (
                coordinator is not None
                and coordinator.virtual is not None
                and not await coordinator.virtual.async_set_write(False)
            ):
                self._stop_failed = True
            self._data[CONF_VIRTUAL_WRITE] = False
            if user_input["choice"] == "restore" and coordinator and coordinator.baseline:
                return await self.async_step_restore()
            return await self.async_step_remove_done()
        return self.async_show_form(
            step_id="remove",
            data_schema=vol.Schema(
                {
                    vol.Required("choice", default="keep"): _select(
                        ["restore", "keep"], "remove_choice"
                    )
                }
            ),
        )

    async def async_step_remove_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Last step: explain how to delete; saving keeps automatic mode off."""
        if user_input is not None:
            return self.async_create_entry(data=self._data)
        lang = "de" if self.hass.config.language == "de" else "en"
        coordinator = self._coordinator()
        manager = None if coordinator is None else coordinator.virtual
        note = ""
        if self._stop_failed:
            note = STOP_FAILED[lang]
        elif manager is not None and (kept := manager.kept_value()):
            note = STOP_KEPT[lang].format(**kept)
        return self.async_show_form(
            step_id="remove_done",
            data_schema=vol.Schema({}),
            description_placeholders={"stop": note},
        )

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Save everything."""
        problem = virtual_error(
            self.hass,
            self.config_entry,
            self._data.get(CONF_VIRTUAL_ROOMS, []),
            list(self._data.get(CONF_ROOMS, {})),
            bool(self._data.get(CONF_VIRTUAL_WRITE)),
            None,
            None,
        )
        if problem:
            # A room used by the virtual sensor was removed meanwhile.
            self._virtual_errors = {problem[0]: problem[1]}
            return await self.async_step_virtual()
        return self.async_create_entry(data=self._data)
