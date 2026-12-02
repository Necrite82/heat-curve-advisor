"""Synthetic reference installation (no real data).

Parameters resemble a typical bungalow with radiators:
heat loss 0.25 kW/K, heating limit 18 °C, flow target 48.5 - 0.9 * T,
one room cooling 0.2 K per K outdoor at night, one stable room and one room
with a wood stove.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import math
import random

from analysis.data import HourRecord

START = datetime(2026, 11, 1, tzinfo=UTC)


def make_hours(
    days: int = 40,
    seed: int = 1,
    curve=lambda t: 48.5 - 0.9 * t,
    room_a=lambda t: 21.0 + 0.2 * t,
) -> list[HourRecord]:
    rnd = random.Random(seed)
    hours: list[HourRecord] = []
    for d in range(days):
        day_mean = 8.0 - 16.0 * (d / max(1, days - 1)) + rnd.uniform(-2, 2)
        for h in range(24):
            ts = START + timedelta(days=d, hours=h)
            t = day_mean + 3.0 * math.sin((h - 9) / 24 * 2 * math.pi)
            dhw = h in (0, 18)
            heat = max(0.0, 0.25 * (18.0 - day_mean)) * rnd.uniform(0.95, 1.05)
            stove = 25.5 if (h >= 19 or h < 2) and d % 3 == 0 else 22.0
            hours.append(
                HourRecord(
                    start=ts,
                    local_hour=h,
                    local_date=ts.date(),
                    t_out=t,
                    t_out_damped=day_mean,
                    flow_target=60.0 if dhw else curve(day_mean) + rnd.gauss(0, 0.3),
                    heat_heating=0.0 if dhw else heat * 24 / 22,
                    elec_heating=None,
                    heat_dhw=2.5 if dhw else 0.0,
                    rooms={
                        "a": room_a(day_mean) + rnd.gauss(0, 0.1),
                        "b": 21.0 + rnd.gauss(0, 0.1),
                        "c": 21.2 + rnd.gauss(0, 0.1),
                        "stove": stove,
                    },
                    flags={"dhw": 1.0 if dhw else 0.0},
                )
            )
    return hours
