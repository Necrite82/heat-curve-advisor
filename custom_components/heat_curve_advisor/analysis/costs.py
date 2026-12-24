"""Energy costs: price per hour, grid share (PV/battery free) and hourly costs.

Costs are computed per hour with the price valid in that hour and then kept
(the integration stores them), so a later price or supplier change never
rewrites the past.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
import itertools
import math
import re
from typing import Any
import unicodedata

HOUR = timedelta(hours=1)


def floor_hour(ts: datetime) -> datetime:
    """Start of the hour of `ts`."""
    return ts.replace(minute=0, second=0, microsecond=0)


def hourly_prices(
    timeline: list[tuple[datetime, float | None]],
    start: datetime,
    end: datetime,
    previous: float | None = None,
) -> dict[datetime, float]:
    """Time-weighted mean price of each full hour in [start, end).

    `timeline` holds (time, price) changes in order; None means unknown.
    An hour without any known price gets the last known one (`previous`: the
    price before `start`), so an outage of the price sensor loses no hours.
    Only hours before the first known price are left out.
    """
    out: dict[datetime, float] = {}
    events = [*timeline, (end, None)]
    hour = floor_hour(start)
    while hour < end:
        nxt = hour + HOUR
        total = weight = 0.0
        for (t0, price), (t1, _) in itertools.pairwise(events):
            if price is None:
                continue
            a, b = max(t0, hour), min(t1, nxt)
            if b > a:
                secs = (b - a).total_seconds()
                total += price * secs
                weight += secs
                previous_in_hour = price
        if weight > 0:
            out[hour] = total / weight
            previous = previous_in_hour
        elif previous is not None:
            out[hour] = previous
        hour = nxt
    return out


# Subunits of common currencies: 100 of them are one unit.
_CENTS = {"c", "p", "€c", "$c", "c€", "c$", "pence", "öre", "øre", "ore", "gr", "rp", "snt"}
# Written out or national signs; besides these, ISO codes and symbols are money.
_MONEY = {"euro", "euros", "dollar", "dollars", "kr", "kč", "zł", "ft", "lei", "fr", "sfr", "din"}
_ENERGY = {
    "wh": 1000.0,
    "kwh": 1.0,
    "mwh": 0.001,
    "mj": 3.6,
    "gj": 0.0036,
    "therm": 1 / 29.3071,
    "mcal": 1 / 1.163,
    "gcal": 1 / 1163,
}
# Amounts of fuel: (kind, size in m³ or kg)
_AMOUNTS = {
    "m³": ("volume", 1.0),
    "m3": ("volume", 1.0),
    "smc": ("volume", 1.0),
    "sm³": ("volume", 1.0),
    "l": ("volume", 0.001),
    "100l": ("volume", 0.1),
    "100 l": ("volume", 0.1),
    "ft³": ("volume", 0.0283168),
    "ccf": ("volume", 2.83168),
    "mcf": ("volume", 28.3168),
    "gal": ("volume", 0.00378541),
    "kg": ("mass", 1.0),
    "g": ("mass", 0.001),
    "t": ("mass", 1000.0),
    "lb": ("mass", 0.453592),
}


def _money_factor(text: str) -> float | None:
    """1 for a currency, 0.01 for its cents, None if it is no money."""
    money = text.strip().rstrip(".").replace(" ", "").replace("-", "")
    # also "EURct", "ct€", "cts", "US¢"
    if money in _CENTS or "¢" in money or re.search(r"^ct|cts?$|cents?", money):
        return 0.01
    if money in _MONEY or (re.fullmatch(r"[a-z]{3}", money) and money not in _ENERGY):
        return 1.0
    return 1.0 if any(unicodedata.category(char) == "Sc" for char in money) else None


def price_unit(unit: str | None) -> tuple[float, str | None] | None:
    """(factor to currency per kWh, m³ or kg, kind of amount) of a price unit.

    "EUR/kWh" -> (1, "energy"), "ct/kWh" -> (0.01, "energy"),
    "EUR/m³" -> (1, "volume"), "EUR/t" -> (0.001, "mass"). Without a "/"
    (e.g. a number helper) the value is taken as it is: (1, None). Returns None
    if the unit is no price per amount.
    """
    text = str(unit or "").strip().lower()
    if not text:
        return 1.0, None
    money, slash, amount = re.sub(r"\s(per|pro)\s", "/", text).partition("/")
    amount = amount.strip()
    factor = _money_factor(money)
    if factor is None:
        return None
    if not slash:
        return factor, None
    if amount in _ENERGY:
        return factor * _ENERGY[amount], "energy"
    if amount in _AMOUNTS:
        kind, size = _AMOUNTS[amount]
        return factor / size, kind
    return None


def price_for_meter(unit: str | None, meter_unit: str | None) -> tuple[float, bool] | None:
    """(factor to currency per kWh or per meter unit, is it per kWh?) or None.

    A price per litre fits a meter in m³ (converted), but not one in kg or kWh.
    A price without an amount is taken per unit of the meter.
    """
    found = price_unit(unit)
    if found is None:
        return None
    factor, kind = found
    if kind is None or kind == "energy":
        return factor, kind == "energy"
    if meter_unit is None:
        return factor, False  # meter not known yet: nothing to book either
    meter_kind, size = _AMOUNTS.get(meter_unit.strip().lower(), (None, 0.0))
    return (factor * size, False) if meter_kind == kind else None


def parse_price(state: object) -> float | None:
    """A finite number, else None ("nan" would spoil the sum for good)."""
    try:
        value = float(state)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def blend_prices(
    tariffs: list[tuple[dict[datetime, float], dict[datetime, float]]],
) -> dict[datetime, float]:
    """Price per hour with several import meters (e.g. day and night tariff).

    Each tariff is (prices, imported energy) per hour; weighted by import. In
    hours without any import the tariffs count equally.
    """
    out: dict[datetime, float] = {}
    for hour in sorted({h for prices, _ in tariffs for h in prices}):
        known = [(p[hour], imp.get(hour, 0.0)) for p, imp in tariffs if hour in p]
        total = sum(w for _, w in known)
        if total > 0:
            out[hour] = sum(p * w for p, w in known) / total
        else:
            out[hour] = sum(p for p, _ in known) / len(known)
    return out


# Source types before storage version 2 of the Energy dashboard (HA < 2027.1).
_LEGACY_TYPES = {
    "grid": ("electricity", "meter"),
    "solar": ("electricity", "production"),
    "battery": ("electricity", "storage"),
    "gas": ("gas", "meter"),
    "heat": ("heat", "meter"),
}


def energy_sources(data: dict[str, Any], resource: str) -> list[tuple[str, dict[str, Any]]]:
    """(kind, source) of one resource in the Energy dashboard preferences.

    Kinds: meter, production (solar), storage (battery). Reads the format of
    Home Assistant 2027.1 ("sources" with resource and type) and the one
    before ("energy_sources" with types like grid, solar, battery, gas).
    """
    if "sources" in data:
        found = [((src.get("resource"), src.get("type")), src) for src in data["sources"]]
    else:
        found = [(_LEGACY_TYPES.get(s.get("type")), s) for s in data.get("energy_sources", [])]
    return [(str(key[1]), src) for key, src in found if key is not None and key[0] == resource]


def energy_meters(data: dict[str, Any], resource: str = "electricity") -> dict[str, Any]:
    """Tariffs and meters of one resource from the Energy preferences.

    "tariffs": [{"meter", "entity", "number"}] of the import meters that have
    a price; "import"/"export"/"solar"/"battery_out"/"battery_in": meters.
    """
    out: dict[str, Any] = {
        k: [] for k in ("tariffs", "import", "export", "solar", "battery_out", "battery_in")
    }

    def add(key: str, src: dict[str, Any], *fields: str) -> None:
        out[key] += [src[f] for f in fields if src.get(f) and src[f] not in out[key]]

    for kind, src in energy_sources(data, resource):
        if kind == "meter":
            # one import/export pair; old format: flow_from/flow_to lists
            for flow in src.get("flow_from") or [src]:
                add("import", flow, "stat_energy_from")
                entity, number = flow.get("entity_energy_price"), flow.get("number_energy_price")
                if entity or number is not None:
                    out["tariffs"].append(
                        {"meter": flow.get("stat_energy_from"), "entity": entity, "number": number}
                    )
            for flow in src.get("flow_to") or [src]:
                add("export", flow, "stat_energy_to")
        elif kind == "production":
            add("solar", src, "stat_energy_from")
        elif kind == "storage":
            # measured in total or, since 2026.12, per direction
            if src.get("stat_energy_from") or src.get("stat_energy_to"):
                add("battery_out", src, "stat_energy_from")
                add("battery_in", src, "stat_energy_to")
            else:
                add("battery_out", src, "stat_energy_to_home", "stat_energy_to_grid")
                add("battery_in", src, "stat_energy_from_grid", "stat_energy_from_solar")
    return out


def price_at(log: list[tuple[datetime, float]], ts: datetime) -> float | None:
    """Fixed price valid at `ts` from a log of (valid_from, price), oldest first."""
    value = None
    for valid_from, price in log:
        if valid_from <= ts:
            value = price
        else:
            break
    return value


def grid_share(
    imported: float | None,
    solar: float | None = None,
    exported: float | None = None,
    battery_out: float | None = None,
    battery_in: float | None = None,
) -> float | None:
    """Share of the house consumption in an hour that came from the grid (0..1).

    House consumption = import + solar - export + battery out - battery in.
    PV and battery energy count as free. None if the import is unknown.
    """
    if imported is None:
        return None
    house = imported + (solar or 0.0) - (exported or 0.0) + (battery_out or 0.0)
    house -= battery_in or 0.0
    if house <= 0:
        return 1.0 if imported > 0 else 0.0
    return max(0.0, min(1.0, imported / house))


@dataclass(frozen=True)
class CostHour:
    """Energy and cost of one hour (what is stored and never recomputed)."""

    start: datetime
    kwh: float  # energy of the heat source in this hour (kWh or fuel units)
    price: float  # price per unit in this hour
    share: float  # share paid (grid share for electricity, 1 for fuel)

    @property
    def cost(self) -> float:
        """Cost of the hour."""
        return self.kwh * self.price * self.share


def cost_hours(
    energy: dict[datetime, float],
    prices: dict[datetime, float],
    shares: dict[datetime, float] | None = None,
) -> list[CostHour]:
    """Hours that have energy and a price; the share defaults to 1."""
    shares = shares or {}
    return [
        CostHour(start=h, kwh=kwh, price=prices[h], share=shares.get(h, 1.0))
        for h, kwh in sorted(energy.items())
        if h in prices
    ]


def average(values: Iterable[float]) -> float | None:
    """Mean of the values, None if empty."""
    vals = list(values)
    return sum(vals) / len(vals) if vals else None
