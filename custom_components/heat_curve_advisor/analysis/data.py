"""Input data structures and filtering of hourly data."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from statistics import median

# A flag (e.g. DHW active, defrost) counts as "active" in an hour if its
# hourly mean (0..1) is above this value.
FLAG_THRESHOLD = 0.05
# DHW heat above this per hour means the hour was (partly) used for DHW.
DHW_HEAT_THRESHOLD_KWH = 0.05
# Flow target below this is treated as "heating off".
MIN_HEATING_FLOW = 20.0


@dataclass
class HourRecord:
    """Hourly aggregated values (means for temperatures, deltas for energy)."""

    start: datetime
    local_hour: int
    local_date: date
    t_out: float | None = None
    t_out_damped: float | None = None
    flow_target: float | None = None
    flow_actual: float | None = None
    return_temp: float | None = None
    heat_heating: float | None = None
    elec_heating: float | None = None
    heat_dhw: float | None = None
    elec_dhw: float | None = None
    sun: float | None = None  # hourly mean of a PV / irradiance sensor (any unit)
    fuel: float | None = None  # fuel used in the hour, converted to kWh
    source_temp: float | None = None  # brine / source temperature (ground heat pumps)
    rooms: dict[str, float] = field(default_factory=dict)
    # Hourly mean (0..1) of binary/status entities, e.g. {"dhw": 0.2}.
    flags: dict[str, float] = field(default_factory=dict)

    @property
    def outdoor(self) -> float | None:
        """Damped outdoor temperature if available, else the raw one."""
        return self.t_out_damped if self.t_out_damped is not None else self.t_out


# Outdoor values outside this range, or this far from the median of their day,
# are sensor faults. One of them would tilt every fitted line.
OUTDOOR_RANGE = (-50.0, 55.0)
MAX_OFF_MEDIAN = 25.0


def drop_outdoor_faults(hours: list[HourRecord]) -> None:
    """Clear impossible outdoor temperatures (in place)."""
    for name in ("t_out", "t_out_damped"):
        by_day: dict[date, list[HourRecord]] = {}
        for rec in hours:
            value = getattr(rec, name)
            if value is None:
                continue
            if not OUTDOOR_RANGE[0] <= value <= OUTDOOR_RANGE[1]:  # also NaN
                setattr(rec, name, None)
                continue
            by_day.setdefault(rec.local_date, []).append(rec)
        for recs in by_day.values():
            middle = median(getattr(r, name) for r in recs)
            for rec in recs:
                if abs(getattr(rec, name) - middle) > MAX_OFF_MEDIAN:
                    setattr(rec, name, None)


def exclusion_reason(rec: HourRecord) -> str | None:
    """Return why an hour must not be used for curve/room analysis."""
    if rec.outdoor is None:
        return "no_outdoor"
    for name, value in rec.flags.items():
        if value is not None and value > FLAG_THRESHOLD:
            return name
    if rec.heat_dhw is not None and rec.heat_dhw > DHW_HEAT_THRESHOLD_KWH:
        return "dhw"
    return None


# Flags that change the room temperature itself (a raised curve by an
# automation); everything else (hot water, defrost, ...) only disturbs the
# flow temperature for a short time.
ROOM_FLAGS = ("temporary_override",)


def room_exclusion_reason(rec: HourRecord) -> str | None:
    """Return why an hour must not be used for the room analysis.

    Rooms react slowly: an hour of hot water or defrost hardly changes the
    room temperature, so only hours without outdoor temperature or with a
    temporarily raised curve are left out.
    """
    if rec.outdoor is None:
        return "no_outdoor"
    for name in ROOM_FLAGS:
        value = rec.flags.get(name)
        if value is not None and value > FLAG_THRESHOLD:
            return name
    return None


@dataclass
class DayRecord:
    """Daily aggregate used for the building model."""

    day: date
    t_out: float
    hours: int
    heat_heating: float | None
    elec_heating: float | None
    heat_dhw: float | None
    elec_dhw: float | None
    fuel: float | None = None
    source_temp: float | None = None  # daily mean (ground heat pumps)
    # Number of hours the energy sums cover (23-25 on DST days).
    energy_hours: int = 24


# Energy sums need a complete day: one missing meter hour already makes a
# day look like one with less heat demand (the building model would
# underestimate the heat load). 23 allows the short DST day.
MIN_ENERGY_HOURS = 23


def _sum(values: list[float | None]) -> float | None:
    """Daily energy sum, or None unless every hour of the day has a value."""
    if len(values) < MIN_ENERGY_HOURS or any(v is None for v in values):
        return None
    return sum(v for v in values if v is not None)


def _mean(values: list[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if len(vals) >= 12 else None


def aggregate_days(hours: list[HourRecord], min_hours: int = 20) -> list[DayRecord]:
    """Group hours by local date. Days with fewer than `min_hours` are dropped.

    Temperatures need `min_hours`; energy sums need every hour of the day.
    """
    by_day: dict[date, list[HourRecord]] = {}
    for rec in hours:
        by_day.setdefault(rec.local_date, []).append(rec)
    days: list[DayRecord] = []
    for day, recs in sorted(by_day.items()):
        temps = [r.t_out for r in recs if r.t_out is not None]
        if len(temps) < min_hours:
            continue
        days.append(
            DayRecord(
                day=day,
                t_out=sum(temps) / len(temps),
                hours=len(temps),
                heat_heating=_sum([r.heat_heating for r in recs]),
                elec_heating=_sum([r.elec_heating for r in recs]),
                heat_dhw=_sum([r.heat_dhw for r in recs]),
                elec_dhw=_sum([r.elec_dhw for r in recs]),
                fuel=_sum([r.fuel for r in recs]),
                source_temp=_mean([r.source_temp for r in recs]),
                energy_hours=len(recs),
            )
        )
    return days
