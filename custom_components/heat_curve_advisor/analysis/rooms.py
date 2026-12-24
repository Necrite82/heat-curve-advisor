"""Room analysis at night: how rooms react to outdoor temperature."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
from statistics import median

from .data import MIN_HEATING_FLOW, HourRecord, room_exclusion_reason
from .regression import robust_linear_fit

# Room behaviour is not extrapolated further than this beyond the data (K).
MAX_EXTRAPOLATION = 5.0
# Night hours a room needs to judge its mean deviation (about 4 nights).
MIN_LEVEL_HOURS = 24
# Nights after a sunny day count only this much: rooms still carry the
# day's solar gains and look warmer than the heating makes them.
SUN_WEIGHT = 0.3
# A room may be this much warmer than its target before its values are taken
# for a wood stove, the sun or a wrong sensor (K).
ROOM_MARGIN = 3.0
# Below this (°C) it is no heated room but a sensor fault.
MIN_VALID_ROOM = 5.0
# Values this far (K) from the median of the room's nights are not counted.
MAX_OFF_MEDIAN = 4.0
# With metered heat: less than this per day (kWh) means the heating is off, even
# if the controller goes on calculating a flow target in summer.
MIN_DAY_HEAT = 2.0
# Above this outdoor temperature nights say nothing about the heating curve.
MAX_OUTDOOR = 15.0
# Heating counts as on if it ran for this share of the last 24 hours (a night
# set-back that switches the pump off must not exclude the whole night).
HEATING_SHARE = 0.25
# A day is sunny if its solar sum reaches this share of a clear day
# (90th percentile of the days in the data, so the unit does not matter).
SUNNY_SHARE = 0.5
# A clear day is looked for within this many days: in December it brings far
# less sun than in June.
SUN_WINDOW = timedelta(days=30)


@dataclass(frozen=True)
class RoomConfig:
    """User settings for one room."""

    room_id: str
    name: str
    target: float = 21.0
    weight: float = 1.0
    extra_heat: bool = False  # e.g. wood stove: never the only reference


@dataclass(frozen=True)
class RoomResult:
    """Night behaviour of one room."""

    config: RoomConfig
    n: int
    mean: float
    slope: float | None  # K room per K outdoor; None if range too small
    intercept: float | None
    quality: str
    x_min: float = 0.0  # outdoor range covered by the data
    x_max: float = 0.0
    sun_hours: int = 0  # night hours down-weighted after sunny days

    def predict(self, t_out: float) -> float:
        """Expected night temperature at an outdoor temperature."""
        if self.slope is None or self.intercept is None:
            return self.mean
        return self.intercept + self.slope * t_out

    def error(self, t_out: float) -> float:
        """Expected deviation from the target (negative = too cold)."""
        return self.predict(t_out) - self.config.target

    def measured_error(self, t_out: float) -> float:
        """The same, but never beyond the outdoor range this room was measured in."""
        return self.error(min(max(t_out, self.x_min), self.x_max))

    def cold_point(self, t_out: float = -10.0) -> float:
        """Coldest outdoor temperature that may be judged from the data.

        Never more than MAX_EXTRAPOLATION K below the coldest measured night.
        Without a slope only the measured range itself can be judged.
        """
        if self.slope is None:
            return round((self.x_min + self.x_max) / 2, 1)
        return max(t_out, self.x_min - MAX_EXTRAPOLATION)


MIN_SUN_HOURS = 5


def is_night(hour: int, start: int, end: int) -> bool:
    """True if `hour` is inside [start, end) wrapping over midnight."""
    if start <= end:
        return start <= hour < end
    return hour >= start or hour < end


def sunny_days(hours: list[HourRecord]) -> set[date]:
    """Days with high solar yield, from an optional PV / irradiance sensor."""
    sums: dict[date, list[float]] = {}
    for rec in hours:
        if rec.sun is not None:
            sums.setdefault(rec.local_date, []).append(max(0.0, rec.sun))
    # A PV sensor often reports only while the sun is up (8 h in winter).
    totals = {d: sum(v) for d, v in sums.items() if len(v) >= MIN_SUN_HOURS}
    if len(totals) < 5:
        return set()
    out: set[date] = set()
    for day, total in totals.items():
        near = sorted(v for d, v in totals.items() if abs(d - day) <= SUN_WINDOW)
        clear = near[min(len(near) - 1, int(len(near) * 0.9))]
        if len(near) >= 5 and clear > 0 and total >= SUNNY_SHARE * clear:
            out.add(day)
    return out


def unheated_hours(hours: list[HourRecord]) -> set[datetime]:
    """Hours in which the heating was off for most of the last day (summer mode)."""
    wanted = [
        (h.start, float(h.flow_target >= MIN_HEATING_FLOW))
        for h in hours
        if h.flow_target is not None
    ]
    heat = [(h.start, h.heat_heating) for h in hours if h.heat_heating is not None]
    return _off(wanted, HEATING_SHARE) | _off(heat, MIN_DAY_HEAT / 24)


def _off(values: list[tuple[datetime, float]], least: float) -> set[datetime]:
    """Hours whose mean over the last day is below `least`."""
    known = sorted(values)
    out: set[datetime] = set()
    first, total = 0, 0.0
    for i, (start, value) in enumerate(known):
        total += value
        while known[first][0] <= start - timedelta(hours=24):
            total -= known[first][1]
            first += 1
        if total < least * (i - first + 1) - 1e-9:
            out.add(start)
    return out


def _after_sunny_day(rec: HourRecord, night_end: int, sunny: set[date]) -> bool:
    """The night hour belongs to the night following a sunny day."""
    day = rec.local_date - timedelta(days=1) if rec.local_hour < night_end else rec.local_date
    return day in sunny


def analyse_rooms(
    hours: list[HourRecord],
    rooms: list[RoomConfig],
    night_start: int = 23,
    night_end: int = 6,
    max_valid: float = 24.0,
) -> list[RoomResult]:
    """Fit each room's night temperature against outdoor temperature.

    Nights after sunny days are down-weighted (needs a sun sensor); nights
    without heating are left out.
    """
    sunny = sunny_days(hours)
    unheated = unheated_hours(hours)
    results: list[RoomResult] = []
    for room in rooms:
        limit = max(max_valid, room.target + ROOM_MARGIN)
        xs: list[float] = []
        ys: list[float] = []
        ws: list[float] = []
        for rec in hours:
            if not is_night(rec.local_hour, night_start, night_end):
                continue
            if room_exclusion_reason(rec) or rec.start in unheated or rec.outdoor > MAX_OUTDOOR:  # type: ignore[operator]
                continue
            value = rec.rooms.get(room.room_id)
            if value is None or not math.isfinite(value) or not MIN_VALID_ROOM <= value <= limit:
                continue
            xs.append(rec.outdoor)  # type: ignore[arg-type]
            ys.append(value)
            ws.append(SUN_WEIGHT if _after_sunny_day(rec, night_end, sunny) else 1.0)
        if ys:
            middle = median(ys)
            near = [i for i, y in enumerate(ys) if abs(y - middle) <= MAX_OFF_MEDIAN]
            xs, ys, ws = ([values[i] for i in near] for values in (xs, ys, ws))
        if len(xs) < 12:
            continue
        mean = sum(y * w for y, w in zip(ys, ws, strict=False)) / sum(ws)
        span = max(xs) - min(xs)
        fit = robust_linear_fit(xs, ys, ws) if span >= 3 and len(xs) >= 24 else None
        if fit is not None and fit.r2 >= 0.2 and span >= 5 and fit.n >= 48:
            quality = "good"
        elif fit is not None:
            quality = "fair"
        elif len(xs) >= MIN_LEVEL_HOURS:
            # Enough nights, but all at similar outdoor temperatures: the
            # mean deviation is known (parallel shift), the slope is not.
            quality = "level"
        else:
            quality = "poor"
        results.append(
            RoomResult(
                config=room,
                n=len(xs),
                mean=mean,
                slope=fit.slope if fit else None,
                intercept=fit.intercept if fit else None,
                quality=quality,
                x_min=min(xs),
                x_max=max(xs),
                sun_hours=sum(1 for w in ws if w < 1.0),
            )
        )
    return results


def bottleneck(results: list[RoomResult], t_out: float = -10.0) -> RoomResult | None:
    """Room with the largest expected shortfall when it gets cold.

    Judged at the coldest outdoor temperature the data allows (see
    `cold_point`), the same for all rooms. Rooms with extra heat (wood
    stove ...) or weight 0 are not considered.
    """
    candidates = [r for r in results if not r.config.extra_heat and r.config.weight > 0]
    if not candidates:
        return None
    t = max(r.cold_point(t_out) for r in candidates)
    return min(candidates, key=lambda r: r.error(t))
