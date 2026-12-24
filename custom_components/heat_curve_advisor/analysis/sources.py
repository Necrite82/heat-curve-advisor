"""Heat source profiles: what differs between heat pumps, boilers and district heating.

All numbers here are common rules of thumb, not measurements. Wherever the
user's own data allows it, the analysis replaces them by measured values and
says so (`cost_source`, `estimated`).
"""

from __future__ import annotations

from dataclasses import dataclass

HEAT_SOURCES = ["air_hp", "ground_hp", "condensing", "boiler", "biomass", "district"]
HEAT_PUMPS = {"air_hp", "ground_hp"}
FUEL_SOURCES = {"condensing", "boiler", "biomass"}


@dataclass(frozen=True)
class SourceProfile:
    """Rules of thumb for one kind of heat source."""

    # Share of energy per K flow temperature (used until own data exists).
    cost_per_k: float
    # Seasonal efficiency when only the fuel is metered (heat = fuel * this).
    fuel_efficiency: float | None = None
    # Return temperature above which a condensing boiler hardly condenses;
    # for district heating: typical maximum return temperature (°C).
    return_limit: float | None = None


PROFILES: dict[str, SourceProfile] = {
    "air_hp": SourceProfile(cost_per_k=0.025),
    "ground_hp": SourceProfile(cost_per_k=0.02),
    # Condensing: lower flow/return mostly pays off via condensing.
    "condensing": SourceProfile(cost_per_k=0.01, fuel_efficiency=0.95, return_limit=55.0),
    "boiler": SourceProfile(cost_per_k=0.005, fuel_efficiency=0.85),
    "biomass": SourceProfile(cost_per_k=0.007, fuel_efficiency=0.85),
    # District heating: suppliers ask for a low return temperature.
    "district": SourceProfile(cost_per_k=0.005, return_limit=50.0),
}

# Usual flow/return spread while heating (K): (low, high). None = no limit.
_SPREAD = {
    "hp": {
        "radiators": (4.0, 8.0),
        "underfloor": (3.0, 6.0),
        "mixed": (3.0, 8.0),
        "fan_coils": (4.0, 8.0),
    },
    "fuel": {
        "radiators": (8.0, None),
        "underfloor": (5.0, None),
        "mixed": (5.0, None),
        "fan_coils": (8.0, None),
    },
    "district": {
        "radiators": (15.0, None),
        "underfloor": (8.0, None),
        "mixed": (8.0, None),
        "fan_coils": (15.0, None),
    },
}

# Default kWh per fuel unit (lower/upper heating values in between, rounded):
# gas 10 kWh/m³, oil 10 kWh/l, pellets 4.8 kWh/kg.
FUEL_FACTORS = {
    "m³": 10.0,
    "m3": 10.0,
    "ft³": 0.283,
    "CCF": 28.3,
    "MCF": 283.0,
    "L": 10.0,
    "l": 10.0,
    "gal": 37.9,
    "kg": 4.8,
    "g": 0.0048,
    "t": 4800.0,
    "lb": 2.18,
}
ENERGY_UNITS = set(
    ["Wh", "kWh", "MWh", "GWh", "TWh", "J", "kJ", "MJ", "GJ", "cal", "kcal", "Mcal", "Gcal"]
)


def profile(source: str | None) -> SourceProfile:
    """Profile of a heat source; unknown values fall back to an air heat pump."""
    return PROFILES.get(source or "air_hp", PROFILES["air_hp"])


def spread_band(source: str | None, emitter: str | None) -> tuple[float, float | None]:
    """Usual spread band for this heat source and emitter."""
    src = source or "air_hp"
    group = "hp" if src in HEAT_PUMPS else "district" if src == "district" else "fuel"
    return _SPREAD[group].get(emitter or "radiators", _SPREAD[group]["radiators"])


def fuel_factor(unit: str | None, own: float | None = None) -> float:
    """kWh per unit of a fuel meter; `own`: the value from the user's bill.

    Energy meters are read in kWh, whatever is entered.
    """
    if unit in ENERGY_UNITS:
        return 1.0
    return float(own or FUEL_FACTORS.get(unit or "", 1.0))
