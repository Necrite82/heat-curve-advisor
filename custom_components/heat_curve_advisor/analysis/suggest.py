"""Rule-based entity suggestions for the setup (no AI, local only).

Manufacturer profiles give exact name patterns; generic keyword rules
cover everything else. The user always confirms the result.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

TEMP_UNITS = {"°C", "°F", "K"}
ENERGY_UNITS = {"kWh", "Wh", "MWh"}
SUN_UNITS = {"W", "kW", "W/m²"}
FUEL_UNITS = {"m³", "ft³", "CCF", "MCF", "L", "gal", "kg", "lb"}


@dataclass(frozen=True)
class EntityInfo:
    """What the suggestion engine knows about an entity."""

    entity_id: str
    name: str
    device_class: str | None
    unit: str | None
    state_class: str | None
    area: str | None = None
    value: float | None = None  # current state in °C (for room suggestions)
    entity_category: str | None = None


@dataclass(frozen=True)
class Rule:
    pattern: str
    score: int


# field -> (kind, rules). kind decides which entities are eligible.
PROFILE_RULES: dict[str, tuple[str, list[Rule]]] = {
    "outdoor": (
        "temp",
        [
            Rule(r"boiler_outdoortemp", 90),  # EMS-ESP
            Rule(r"outside_temp|outdoor_temp|aussentemp|outdoortemp", 60),
            Rule(r"outdoor|outside|aussen|außen", 40),
        ],
    ),
    "outdoor_damped": (
        "temp",
        [
            Rule(r"dampedoutdoortemp", 95),  # EMS-ESP
            Rule(r"damped|gedampft|gedaempft|gedämpft", 60),
        ],
    ),
    "flow_target": (
        "temp",
        [
            Rule(r"hc1_targetflowtemp", 95),  # EMS-ESP
            Rule(r"selflowtemp", 60),
            Rule(r"(flow|vorlauf).*(target|soll|set)|(target|soll|set).*(flow|vorlauf)", 50),
        ],
    ),
    "flow_actual": (
        "temp",
        [
            Rule(r"boiler_curflowtemp", 95),  # EMS-ESP
            Rule(r"main_outlet_temp", 80),  # HeishaMon
            Rule(r"(flow|vorlauf).*(actual|ist|current)|curflow", 50),
            Rule(r"flow_temp|vorlauf", 25),
        ],
    ),
    "return_temp": (
        "temp",
        [
            Rule(r"boiler_rettemp", 95),  # EMS-ESP
            Rule(r"main_inlet_temp", 80),  # HeishaMon
            Rule(r"return|rucklauf|ruecklauf|rücklauf|rettemp", 50),
        ],
    ),
    "heat_heating": (
        "energy",
        [
            Rule(r"nrgsuppheating", 95),  # EMS-ESP
            Rule(r"(heat|warme|waerme|wärme).*(heating|heizen)", 50),
            Rule(r"heat_produced|heat_energy", 30),
        ],
    ),
    "elec_heating": (
        "energy",
        [
            Rule(r"nrgconscompheating", 95),  # EMS-ESP
            Rule(r"(consum|strom|power|elec).*(heating|heizen)", 50),
        ],
    ),
    "heat_dhw": (
        "energy",
        [
            Rule(r"dhw_nrgsupp", 95),  # EMS-ESP
            Rule(r"(heat|warme|wärme).*(dhw|warmwasser|hot_water)", 50),
        ],
    ),
    "elec_dhw": (
        "energy",
        [
            Rule(r"dhw_nrgconscomp", 95),  # EMS-ESP
            Rule(r"(consum|strom|elec).*(dhw|warmwasser|hot_water)", 50),
        ],
    ),
    "compressor": (
        "binary",
        [
            Rule(r"boiler_hpcompon", 95),  # EMS-ESP
            Rule(r"compressor|verdichter|kompressor", 60),
        ],
    ),
    "fuel": (
        "fuel",
        [
            Rule(r"gas.*(verbrauch|consum|meter|zahler|zähler)|(verbrauch|consum).*gas", 70),
            Rule(r"heizol|heizöl|(?<![a-z])oil|pellet", 60),
            Rule(r"gas|_gas|gas_", 40),
        ],
    ),
    "source_temp": (
        "temp",
        [
            Rule(r"boiler_hpbrinein", 95),  # EMS-ESP
            Rule(r"brine|sole.*(ein|in)|source_temp|quelle", 60),
        ],
    ),
    "sun": (
        "sun",
        [
            Rule(r"irradiance|strahlung|globalstrahlung|solar_rad", 70),
            Rule(r"(pv|solar|photovoltai).*(power|leistung)|(power|leistung).*(pv|solar)", 60),
        ],
    ),
}

# Words that rule a field out although a rule fits ("heat pump energy
# consumption heating" is electricity, a water meter is no fuel meter).
NOT_FIELD = {
    # limits of the flow temperature are no target
    "flow_target": re.compile(r"(?<![a-z])(min|max)|minim|maxim|(min|max)(imum)?(?![a-z])"),
    "heat_heating": re.compile(r"consum|strom|elec|verbrauch|dhw|warmwasser|hot_?\s?water"),
    "elec_heating": re.compile(r"dhw|warmwasser|hot_?\s?water"),
    "heat_dhw": re.compile(r"consum|strom|elec|verbrauch"),
    "fuel": re.compile(r"water|wasser|toilet|dhw"),
    "compressor": re.compile(
        r"fridge|refriger|freez|kühl|kuhl|gefrier|fault|alarm|error|fehler|störung|stoerung"
    ),
}

NOT_A_ROOM = re.compile(
    r"outdoor|outside|aussen|außen|flow|vorlauf|return|rucklauf|rücklauf|boiler|"
    r"supply|discharge|leaving_water|hot_?\s?water|hot_?\s?gas|heat_?\s?pump|brine|heißgas|"
    r"dhw|warmwasser|heatpump|waermepumpe|wärmepumpe|thermostat_|cpu|battery|"
    r"akku|fridge|kuhl|kühl|freezer|weather|wetter|forecast|dewpoint|taupunkt|"
    # appliances and heat sources
    r"probe|food|oven|backofen|herd|grill|kaminofen|stove|sauna|pool|"
    # derived values (rate of change, trends) instead of temperatures
    r"change|anderung|änderung|aenderung|_rate|rate_|trend|derivative|"
    # device-internal temperatures
    r"device_temp|devicetemp|internal|intern_|chip|(?<![a-z])(main|mother)?board|esp32|esphome_|shelly|router|_nas|nas_|"
    r"inverter|wechselrichter|(?<![a-z])ups(?![a-z])|printer|drucker",
    re.IGNORECASE,
)
CALIBRATED = re.compile(r"kalibriert|calibrated|offset", re.IGNORECASE)
# A room this cold during the heating season is most likely not heated.
UNHEATED_BELOW = 16.0
HOTTER_THAN_ROOM = 30.0


def _eligible(kind: str, e: EntityInfo) -> bool:
    if kind == "binary":
        return e.entity_id.startswith("binary_sensor.")
    if e.entity_id.startswith("binary_sensor."):
        return False
    if kind == "fuel":
        return e.unit in FUEL_UNITS or e.device_class in ("gas", "volume", "weight")
    if kind == "sun":
        # measured values only, no forecasts
        return (e.unit in SUN_UNITS or e.device_class in ("power", "irradiance")) and not re.search(
            r"forecast|prognose|open_meteo|solcast|next_hour|tomorrow|morgen", e.entity_id
        )
    if kind == "temp":
        return e.unit in TEMP_UNITS or e.device_class == "temperature"
    if kind == "energy":
        return e.unit in ENERGY_UNITS or e.device_class == "energy"
    return True


def suggest(entities: list[EntityInfo]) -> dict[str, list[tuple[str, int]]]:
    """Return up to four (entity_id, score) candidates per field, best first."""
    out: dict[str, list[tuple[str, int]]] = {}
    for field, (kind, rules) in PROFILE_RULES.items():
        scored: list[tuple[str, int]] = []
        for e in entities:
            if not _eligible(kind, e):
                continue
            text = f"{e.entity_id} {e.name}".lower()
            if field in NOT_FIELD and NOT_FIELD[field].search(text):
                continue
            best = 0
            for rule in rules:
                # ID and name on their own: together, "heat_meter" + "Heating"
                # would look like a match.
                if any(re.search(rule.pattern, t) for t in (e.entity_id.lower(), e.name.lower())):
                    best = max(best, rule.score)
            if best and e.state_class:
                best += 5  # long-term statistics available
            if best:
                scored.append((e.entity_id, best))
        scored.sort(key=lambda x: (-x[1], x[0]))
        out[field] = scored[:4]
    return out


def is_clear(candidates: list[tuple[str, int]], margin: int = 20) -> bool:
    """True if the best candidate is clearly better than the next one."""
    if not candidates:
        return False
    if len(candidates) == 1:
        return candidates[0][1] >= 50
    return candidates[0][1] - candidates[1][1] >= margin


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def suggest_rooms(entities: list[EntityInfo]) -> list[str]:
    """Temperature sensors that look like heated-room sensors (one per room).

    Skips heat sources, derived values, device temperatures, diagnostic
    entities and rooms below 16 °C (unheated). A calibrated sensor without
    an area is matched to the area whose id appears in its entity id and
    then preferred over the raw sensor of that area.
    """
    candidates = [
        e
        for e in entities
        if _eligible("temp", e)
        and e.entity_category is None
        and not NOT_A_ROOM.search(f"{e.entity_id} {e.name}")
        and not (e.value is not None and not UNHEATED_BELOW <= e.value <= HOTTER_THAN_ROOM)
    ]
    areas = {e.area for e in candidates if e.area}
    per_room: dict[str, EntityInfo] = {}
    for e in candidates:
        room = e.area
        if room is None and CALIBRATED.search(e.entity_id):
            ident = _norm(e.entity_id.split(".", 1)[-1])
            matches = [a for a in areas if _norm(a) and _norm(a) in ident]
            room = max(matches, key=len) if matches else e.entity_id
        if room is None:
            continue
        current = per_room.get(room)
        if current is None or (
            CALIBRATED.search(e.entity_id) and not CALIBRATED.search(current.entity_id)
        ):
            per_room[room] = e
    return sorted(e.entity_id for e in per_room.values())
