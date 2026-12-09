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

HOUR = timedelta(hours=1)


def floor_hour(ts: datetime) -> datetime:
    """Start of the hour of `ts`."""
    return ts.replace(minute=0, second=0, microsecond=0)


def hourly_prices(
    timeline: list[tuple[datetime, float | None]], start: datetime, end: datetime
) -> dict[datetime, float]:
    """Time-weighted mean price of each full hour in [start, end).

    `timeline` holds (time, price) changes in order; None means unknown.
    An hour without any known price is left out.
    """
    out: dict[datetime, float] = {}
    if not timeline:
        return out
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
        if weight > 0:
            out[hour] = total / weight
        hour = nxt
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
