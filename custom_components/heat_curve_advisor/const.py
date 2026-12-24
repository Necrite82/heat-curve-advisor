"""Constants for Heat Curve Advisor."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "heat_curve_advisor"

UPDATE_INTERVAL: Final = timedelta(hours=1)
VIRTUAL_WRITE_INTERVAL: Final = timedelta(minutes=5)
VIRTUAL_STALE_AFTER: Final = timedelta(hours=2)

# Config keys
CONF_OUTDOOR: Final = "outdoor"
CONF_OUTDOOR_DAMPED: Final = "outdoor_damped"
CONF_EMITTER: Final = "emitter"
CONF_FLOW_TARGET: Final = "flow_target"
CONF_FLOW_ACTUAL: Final = "flow_actual"
CONF_RETURN: Final = "return_temp"
CONF_MAX_FLOW: Final = "max_flow"
CONF_CURVE_MODEL: Final = "curve_model"
CONF_CURVE_PARAMS: Final = "curve_params"
CONF_CURVE_ENTITIES: Final = "curve_entities"
CONF_HEAT_HEATING: Final = "heat_heating"
CONF_ELEC_HEATING: Final = "elec_heating"
CONF_HEAT_DHW: Final = "heat_dhw"
CONF_ELEC_DHW: Final = "elec_dhw"
CONF_FLAG_ENTITIES: Final = "flag_entities"
CONF_ROOMS: Final = "rooms"
CONF_ROOM_TARGET: Final = "target"
CONF_ROOM_WEIGHT: Final = "weight"
CONF_ROOM_EXTRA_HEAT: Final = "extra_heat"
CONF_LOOKBACK_DAYS: Final = "lookback_days"
CONF_DATA_FROM: Final = "data_from"
CONF_NIGHT_START: Final = "night_start"
CONF_NIGHT_END: Final = "night_end"
CONF_MAX_VALID_ROOM: Final = "max_valid_room"
CONF_VIRTUAL_ROOMS: Final = "virtual_rooms"
CONF_VIRTUAL_WRITE: Final = "virtual_write"
CONF_VIRTUAL_TARGET: Final = "virtual_target"
CONF_VIRTUAL_ACCEPT: Final = "virtual_accept_risk"
CONF_VIRTUAL_STOP_VALUE: Final = "virtual_stop_value"
CONF_COMPRESSOR: Final = "compressor"  # on/off entity of the compressor (cycling)
CONF_SUN: Final = "sun"  # PV power / irradiance sensor (sunny days)
CONF_ADVICE: Final = "advice_repairs"  # show advice under Repairs (default on)
CONF_HEAT_SOURCE: Final = "heat_source"  # see analysis.sources.HEAT_SOURCES
CONF_DESIGN_OUTDOOR: Final = "design_outdoor"  # design outdoor temperature (°C)
CONF_FUEL: Final = "fuel"  # gas / oil / pellet meter (boilers)
CONF_FUEL_FACTOR: Final = "fuel_factor"  # kWh per unit; empty = by unit
CONF_FUEL_EFFICIENCY: Final = "fuel_efficiency"  # seasonal efficiency 0.5..1.1
CONF_SOURCE_TEMP: Final = "source_temp"  # brine temperature (ground heat pumps)
CONF_POWER: Final = "power"  # current electrical power of the heat source (W/kW)
CONF_PRICE_SOURCE: Final = "price_source"  # energy | entity | fixed | none
CONF_PRICE_ENTITY: Final = "price_entity"  # price per kWh (or per fuel unit)
CONF_PRICE_FIXED: Final = "price_fixed"  # fixed price per kWh (or per fuel unit)
CONF_FIXED_COSTS: Final = "fixed_costs"  # fixed costs per month (base fee, meter)
CONF_PV_SHARE: Final = "pv_share"  # PV/battery energy counts as free (default on)
PRICE_SOURCES: Final = ["energy", "entity", "fixed", "none"]

# Window for counting compressor starts.
CYCLING_DAYS: Final = 7

EMITTERS: Final = ["radiators", "underfloor", "mixed", "fan_coils"]
CURVE_MODELS: Final = ["buderus", "viessmann", "vaillant", "points", "none"]

# Parameters asked for per curve model: adjustable ones (with optional
# entity) and fixed reference values.
CURVE_FIELDS: Final[dict[str, tuple[list[str], list[str]]]] = {
    "buderus": (["design", "footpoint", "offset"], ["t_design"]),
    "viessmann": (["slope", "level"], ["room_set"]),
    "vaillant": (["curve", "room_set"], []),
    "points": (["vl_cold", "vl_warm"], ["t_cold", "t_warm"]),
    "none": ([], []),
}

DEFAULT_LOOKBACK_DAYS: Final = 60
DEFAULT_MAX_FLOW: Final = 55.0
DEFAULT_ROOM_TARGET: Final = 21.0

STORAGE_VERSION: Final = 1

# Limits shared by the setup dialogs and the settings page.
FIXED_RANGE: Final = (-40, 40)  # design temperatures of a curve that are no setting
MAX_PRICE: Final = 10000  # per meter unit, also for currencies with small units
MAX_FIXED_COSTS: Final = 1000000
STOP_RANGE: Final = (-150, 150)  # in the unit of the target (°C, °F or K offset)
