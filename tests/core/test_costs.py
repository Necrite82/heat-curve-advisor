"""Costs: price per hour, grid share, fixed price log."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from analysis.costs import (
    blend_prices,
    cost_hours,
    energy_meters,
    grid_share,
    hourly_prices,
    parse_price,
    price_at,
    price_unit,
)

T0 = datetime(2026, 12, 9, 0, 0, tzinfo=UTC)
H = timedelta(hours=1)


def test_hourly_prices_time_weighted():
    # 20.7 ct until 05:00, then 30.7 ct; a change at 05:30 within the hour
    timeline = [(T0 - H, 0.207), (T0 + 5.5 * H, 0.307)]
    prices = hourly_prices(timeline, T0, T0 + 7 * H)
    assert prices[T0] == pytest.approx(0.207)
    assert prices[T0 + 5 * H] == pytest.approx((0.207 + 0.307) / 2)
    assert prices[T0 + 6 * H] == pytest.approx(0.307)


def test_hours_before_the_first_price_are_skipped():
    prices = hourly_prices([(T0, None), (T0 + 2 * H, 0.3)], T0, T0 + 3 * H)
    assert T0 not in prices and T0 + H not in prices
    assert prices[T0 + 2 * H] == pytest.approx(0.3)


def test_grid_share_pv_and_battery_are_free():
    assert grid_share(1.0) == pytest.approx(1.0)
    # 1 kWh import, 2 kWh PV, 0.5 kWh export -> house 2.5 kWh, 40 % from the grid
    assert grid_share(1.0, 2.0, 0.5) == pytest.approx(0.4)
    assert grid_share(0.0, 3.0, 1.0) == pytest.approx(0.0)
    assert grid_share(None, 3.0) is None


def test_fixed_price_log_keeps_the_past():
    log = [(T0, 0.30), (T0 + 10 * H, 0.25)]  # supplier change at 10:00
    assert price_at(log, T0 + 9 * H) == pytest.approx(0.30)
    assert price_at(log, T0 + 10 * H) == pytest.approx(0.25)
    assert price_at(log, T0 - H) is None


def test_cost_hours():
    energy = {T0: 2.0, T0 + H: 1.0, T0 + 2 * H: 1.5}
    prices = {T0: 0.2, T0 + H: 0.3}  # third hour without price
    items = cost_hours(energy, prices, {T0: 0.5})
    assert [i.start for i in items] == [T0, T0 + H]
    assert items[0].cost == pytest.approx(2.0 * 0.2 * 0.5)
    assert items[1].cost == pytest.approx(0.3)


def test_price_gap_uses_the_last_known_price():
    # sensor unavailable from 02:00 to 04:00: those hours are not lost
    timeline = [(T0, 0.2), (T0 + 2 * H, None), (T0 + 4 * H, 0.3)]
    prices = hourly_prices(timeline, T0, T0 + 5 * H)
    assert [prices[T0 + i * H] for i in range(5)] == pytest.approx([0.2, 0.2, 0.2, 0.2, 0.3])
    # away the whole time: the price of the last booked hour
    assert hourly_prices([], T0, T0 + H, previous=0.25) == {T0: 0.25}
    assert hourly_prices([], T0, T0 + H) == {}


def test_price_units():
    assert price_unit("EUR/kWh") == (1.0, "energy")
    assert price_unit("ct/kWh") == (0.01, "energy")
    assert price_unit("EUR/MWh") == (0.001, "energy")
    assert price_unit("EUR/m³") == (1.0, "volume")
    assert price_unit(None) == (1.0, None)
    assert price_unit("EUR/month") is None
    assert parse_price("nan") is None
    assert parse_price("inf") is None
    assert parse_price("unavailable") is None
    assert parse_price("0.3") == 0.3


def test_two_tariffs_are_weighted_by_import():
    day, night = {T0: 0.4, T0 + H: 0.4}, {T0: 0.2, T0 + H: 0.2}
    prices = blend_prices([(day, {T0: 3.0}), (night, {T0: 1.0})])
    assert prices[T0] == pytest.approx(0.35)
    assert prices[T0 + H] == pytest.approx(0.3)  # no import: equal parts


NEW = {
    "sources": [
        {
            "resource": "electricity",
            "type": "meter",
            "stat_energy_from": "sensor.imp",
            "stat_energy_to": "sensor.exp",
            "entity_energy_price": "sensor.price",
            "number_energy_price": None,
        },
        {"resource": "gas", "type": "meter", "stat_energy_from": "sensor.gas"},
        {"resource": "electricity", "type": "production", "stat_energy_from": "sensor.pv"},
        {
            "resource": "electricity",
            "type": "storage",
            "stat_energy_from": "sensor.out",
            "stat_energy_to": "sensor.in",
        },
    ]
}


def test_energy_dashboard_format_of_2027_1():
    out = energy_meters(NEW)
    assert out["tariffs"] == [{"meter": "sensor.imp", "entity": "sensor.price", "number": None}]
    assert out["import"] == ["sensor.imp"] and out["export"] == ["sensor.exp"]
    assert out["solar"] == ["sensor.pv"]
    assert out["battery_out"] == ["sensor.out"] and out["battery_in"] == ["sensor.in"]
    assert energy_meters(NEW, "gas")["import"] == ["sensor.gas"]


def test_battery_per_direction():
    battery = {
        "type": "battery",
        "stat_energy_from_grid": "sensor.in_grid",
        "stat_energy_from_solar": "sensor.in_pv",
        "stat_energy_to_home": "sensor.out_home",
        "stat_energy_to_grid": "sensor.out_grid",
    }
    out = energy_meters({"energy_sources": [battery]})
    assert out["battery_out"] == ["sensor.out_home", "sensor.out_grid"]
    assert out["battery_in"] == ["sensor.in_grid", "sensor.in_pv"]
