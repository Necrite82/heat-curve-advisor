"""Running costs of the heat source, stored hour by hour.

Each finished hour gets its energy, the price valid in that hour and the share
that was paid (grid share; PV and battery count as free). The result is kept
in the integration's storage and written as a long-term statistic, so a later
price or supplier change never rewrites the past.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import math
from typing import Any

from homeassistant.components.recorder import get_instance, history
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .analysis.costs import (
    HOUR,
    CostHour,
    average,
    blend_prices,
    cost_hours,
    energy_meters,
    floor_hour,
    grid_share,
    hourly_prices,
    parse_price,
    price_at,
    price_for_meter,
)
from .analysis.data import HourRecord
from .analysis.sources import ENERGY_UNITS, FUEL_SOURCES, HEAT_PUMPS
from .const import (
    CONF_ELEC_DHW,
    CONF_ELEC_HEATING,
    CONF_FIXED_COSTS,
    CONF_FUEL,
    CONF_HEAT_DHW,
    CONF_HEAT_HEATING,
    CONF_HEAT_SOURCE,
    CONF_PRICE_ENTITY,
    CONF_PRICE_FIXED,
    CONF_PRICE_SOURCE,
    CONF_PV_SHARE,
    DOMAIN,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)

# Hours kept in storage (the long-term statistic keeps everything).
KEEP_HOURS = 24 * 40
# How far back missing hours are filled in at most (price history of HA).
MAX_CATCH_UP = timedelta(days=7)
# A missing price is bridged, and a missing grid meter hour awaited, for this long.
MAX_OUTAGE = timedelta(days=1)


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


# Resource of the Energy dashboard that a heat source is paid with. Oil,
# pellets and wood do not exist there.
RESOURCES = {
    "air_hp": "electricity",
    "ground_hp": "electricity",
    "condensing": "gas",
    "boiler": "gas",
    "district": "heat",
}


async def energy_dashboard(hass: HomeAssistant, heat_source: str = "air_hp") -> dict[str, Any]:
    """Tariffs and meters from the Energy dashboard (see `energy_meters`)."""
    try:
        from homeassistant.components.energy.data import async_get_manager

        manager = await async_get_manager(hass)
    except Exception:  # energy not set up: no defaults
        return energy_meters({})
    data = manager.data or {}
    if data and "sources" not in data and "energy_sources" not in data:
        _LOGGER.warning("Unknown format of the Energy dashboard settings: no prices are read")
    resource = RESOURCES.get(heat_source)
    return energy_meters(dict(data), resource) if resource else energy_meters({})


class CostTracker:
    """Keeps the hourly costs of one config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str, title: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.title = title
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.costs", atomic_writes=True
        )
        self.hours: dict[str, list[float]] = {}  # iso hour -> [kwh, price, share]
        self.price_log: list[list[Any]] = []  # [[iso valid_from, price], ...]
        self.costs_from: str | None = None
        self.last_sum = 0.0
        self.last_share: float | None = None
        self.price_now: float | None = None
        self.source: str = "none"  # energy | entity | fixed | none
        self.price_entity: str | None = None
        self.price_factor = 1.0  # price_entity's unit -> currency per kWh/unit
        # Last seen unit per price entity (missing while it is not loaded).
        self.price_units: dict[str, str | None] = {}
        # Per price entity: [last time it showed a price, that price, its unit].
        self.price_seen: dict[str, list[Any]] = {}
        self.fuel = False  # the paid energy comes from a fuel meter
        # When a fixed price stopped to be the chosen source (None: it still is).
        self.fixed_until: str | None = None
        self.meter_unit: str | None = "kWh"  # unit of the energy that is booked
        # Booked energy per meter unit (fuel priced per kWh but metered in m³ ...).
        self.energy_per_unit = 1.0
        # Since when energy is booked in the present unit (None: always).
        self.basis_since: str | None = None
        self._basis_known = False

    @property
    def statistic_id(self) -> str:
        """Long-term statistic with the cumulative costs."""
        return f"{DOMAIN}:costs_{self.entry_id.lower()}"

    async def async_load(self) -> None:
        """Load stored hours and the price log."""
        data = await self._store.async_load() or {}
        self.hours = data.get("hours", {})
        self.price_log = data.get("price_log", [])
        self.costs_from = data.get("costs_from")
        self.price_units = data.get("price_units", {})
        self.price_seen = data.get("price_seen", {})
        self.fixed_until = data.get("fixed_until")
        self.energy_per_unit = data.get("energy_per_unit", 1.0)
        # Stored since 0.9: without it, the hours are in the present unit.
        self._basis_known = "energy_per_unit" in data
        self.basis_since = data.get("basis_since")
        # Before 0.9 a price of "nan" could get in (stored as null): drop such hours.
        for key in [k for k, v in self.hours.items() if not all(map(_finite, v))]:
            del self.hours[key]
        self.last_sum = data.get("last_sum", 0.0)
        if not _finite(self.last_sum):
            self.last_sum = sum(i.cost for i in self._items())

    async def _async_save(self) -> None:
        keep = sorted(self.hours)[-KEEP_HOURS:]
        self.hours = {k: self.hours[k] for k in keep}
        try:
            await self._store.async_save(
                {
                    "hours": self.hours,
                    "price_log": self.price_log[-100:],
                    "costs_from": self.costs_from,
                    "last_sum": self.last_sum,
                    "price_units": self.price_units,
                    "price_seen": self.price_seen,
                    "fixed_until": self.fixed_until,
                    "energy_per_unit": self.energy_per_unit,
                    "basis_since": self.basis_since,
                }
            )
        except HomeAssistantError as err:  # kept in memory, saved with the next hour
            _LOGGER.error("Could not store the costs: %s", err)

    async def async_remove(self) -> None:
        """Delete the stored costs (on removal of the entry)."""
        await self._store.async_remove()

    # --- price ------------------------------------------------------------

    async def _resolve_tariffs(self, conf: dict[str, Any]) -> list[dict[str, Any]]:
        """Tariffs ({"meter", "entity", "number"}) of the chosen price source."""
        choice = conf.get(CONF_PRICE_SOURCE, "energy")
        self.source = choice
        if choice == "entity" and conf.get(CONF_PRICE_ENTITY):
            return [{"meter": None, "entity": conf[CONF_PRICE_ENTITY], "number": None}]
        if choice == "fixed" and conf.get(CONF_PRICE_FIXED) is not None:
            return [{"meter": None, "entity": None, "number": float(conf[CONF_PRICE_FIXED])}]
        if choice == "energy":
            source = conf.get(CONF_HEAT_SOURCE, "air_hp")
            meters = await energy_dashboard(self.hass, source)
            own = self._own_meters(conf)
            if own and own <= set(meters["import"]):
                # The heat source has its own supply meter: only its tariff counts.
                exact = [t for t in meters["tariffs"] if t["meter"] in own]
                return exact or meters["tariffs"]
            return meters["tariffs"]
        return []

    @staticmethod
    def _own_meters(conf: dict[str, Any]) -> set[str]:
        """Meters of the paid energy."""
        source = conf.get(CONF_HEAT_SOURCE, "air_hp")
        keys = (
            (CONF_ELEC_HEATING, CONF_ELEC_DHW)
            if source in HEAT_PUMPS
            else (CONF_FUEL,)
            if source in FUEL_SOURCES
            else (CONF_HEAT_HEATING, CONF_HEAT_DHW)
        )
        return {conf[k] for k in keys if conf.get(k)}

    def _tariff_unit(self, tariff: dict[str, Any]) -> tuple[float, bool] | None:
        """Factor and basis of a tariff; None: unknown or not usable for the meter."""
        if tariff["entity"]:
            return self._unit(tariff["entity"])
        if self.source != "energy" or not tariff["meter"]:
            return 1.0, False
        # A number in the Energy dashboard is per kWh of electricity and heat,
        # but per unit of the meter chosen there for gas.
        if not self.fuel:
            return 1.0, False
        meter = tariff["meter"]
        state = self.hass.states.get(meter)
        if state is not None and (unit := state.attributes.get("unit_of_measurement")):
            self.price_units[meter] = unit
        if not self.price_units.get(meter):
            return None  # not loaded yet: its unit decides about the amount
        return price_for_meter(f"EUR/{self.price_units[meter]}", self.meter_unit)

    def _missing_price(self, entities: list[str], now: datetime) -> bool:
        """A price entity has shown no price for a day (deleted, renamed, broken).

        Shorter outages are bridged with the last price. Later nothing is booked
        until the price is back; the hours are then added.
        """
        missing = None
        for entity_id in entities:
            state = self.hass.states.get(entity_id)
            price = parse_price(state.state) if state else None
            seen = self.price_seen.get(entity_id)
            if price is not None or seen is None:
                unit = state.attributes.get("unit_of_measurement") if state else None
                self.price_seen[entity_id] = [now.isoformat(), price, unit]
            elif now - (dt_util.parse_datetime(seen[0]) or now) > MAX_OUTAGE:
                missing = entity_id
        self.price_seen = {k: v for k, v in self.price_seen.items() if k in entities}
        issue_id = f"price_missing_{self.entry_id}"
        if missing is None:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return False
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            config_entry_id=self.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="price_missing",
            translation_placeholders={"entity": missing},
        )
        return True

    def _unit(self, entity_id: str) -> tuple[float, bool] | None:
        """Factor and basis of a price entity; None: unknown or no price per amount."""
        state = self.hass.states.get(entity_id)
        unit = state.attributes.get("unit_of_measurement") if state else None
        if state is not None and (unit is not None or state.state != STATE_UNAVAILABLE):
            self.price_units[entity_id] = unit
        elif entity_id not in self.price_units:
            return None  # not loaded yet: book later, with the right unit
        return price_for_meter(self.price_units[entity_id], self.meter_unit)

    def _report_units(self, tariffs: list[dict[str, Any]]) -> None:
        """Repair issue for a price whose unit cannot be used (no silent gap)."""
        issue_id = f"price_unit_{self.entry_id}"
        wrong: tuple[str, str] | None = None
        for tariff in tariffs:
            if self._tariff_unit(tariff) is not None:
                continue
            if tariff["entity"] in self.price_units:
                wrong = tariff["entity"], str(self.price_units[tariff["entity"]])
            elif not tariff["entity"] and (unit := self.price_units.get(tariff["meter"])):
                wrong = tariff["meter"], f"1/{unit}"
        if wrong is None:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            config_entry_id=self.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="price_unit",
            translation_placeholders={
                "entity": wrong[0],
                "unit": wrong[1],
                "meter": str(self.meter_unit),
            },
        )

    def _log_fixed(self, value: float, now: datetime) -> None:
        """Remember a fixed price from now on (the past keeps its price)."""
        since, self.fixed_until = self.fixed_until, None
        if self.price_log and abs(float(self.price_log[-1][1]) - value) < 1e-9:
            return
        if not self.price_log:
            # first price: valid for today already (today's hours get costs)
            start = dt_util.start_of_local_day(dt_util.as_local(now))
            valid_from = floor_hour(dt_util.as_utc(start))
        else:
            # Hours still open from a time with another source get the new
            # price, not the fixed one from before that time.
            valid_from = dt_util.parse_datetime(since or "") or floor_hour(now)
        self.price_log.append([valid_from.isoformat(), value])

    async def _entity_prices(
        self,
        entity_id: str,
        start: datetime,
        end: datetime,
        factor: float,
        previous: list[Any] | None = None,
        per_energy: bool = False,
    ) -> dict[datetime, float]:
        hist = await get_instance(self.hass).async_add_executor_job(
            lambda: history.get_significant_states(
                self.hass,
                start,
                end,
                [entity_id],
                significant_changes_only=False,
                include_start_time_state=True,
            )
        )
        unit_now = self.price_units.get(entity_id)

        def price_of(st: Any) -> float | None:
            price = parse_price(st.state)
            unit = st.attributes.get("unit_of_measurement")
            if price is None or unit is None or unit == unit_now:
                return None if price is None else price * factor
            # From before the unit changed (ct -> EUR): with its own factor.
            found = price_for_meter(unit, self.meter_unit)
            return price * found[0] if found and found[1] == per_energy else None

        timeline = [(st.last_changed, price_of(st)) for st in hist.get(entity_id, [])]
        # A price unchanged for longer than the state history has only the
        # current state left.
        state = self.hass.states.get(entity_id)
        live = parse_price(state.state) if state else None
        if state and live is not None and (not timeline or state.last_changed > timeline[-1][0]):
            timeline.append((state.last_changed, live * factor))
        # No price in the first hours: the last one seen of this same entity.
        # Not if its unit has changed since: the factor would not fit.
        same_unit = previous is not None and previous[2] == unit_now
        seen = previous[1] if previous and same_unit else None
        return hourly_prices(timeline, start, end, None if seen is None else seen * factor)

    async def _prices(
        self,
        tariffs: list[dict[str, Any]],
        start: datetime,
        end: datetime,
        seen: dict[str, list[Any]],
    ) -> dict[datetime, float]:
        """Price per hour: one tariff, or several weighted by their import."""
        per_tariff = []
        for tariff in tariffs:
            if tariff["entity"]:
                entity_id = tariff["entity"]
                factor, per_energy = self._unit(entity_id) or (1.0, False)
                prices = await self._entity_prices(
                    entity_id, start, end, factor, seen.get(entity_id), per_energy
                )
            else:
                log = [(dt_util.parse_datetime(f), float(p)) for f, p in self.price_log]
                prices = {}
                hour = start
                while hour < end:
                    price = (
                        price_at([x for x in log if x[0]], hour)
                        if len(tariffs) == 1
                        else tariff["number"]
                    )
                    if price is not None:
                        prices[hour] = price
                    hour += HOUR
            per_tariff.append((tariff["meter"], prices))
        if len(per_tariff) == 1:
            return per_tariff[0][1]
        imports = await self._changes({m for m, _ in per_tariff if m}, start, end)
        return blend_prices([(prices, imports.get(m, {})) for m, prices in per_tariff])

    async def _changes(
        self, ids: set[str], start: datetime, end: datetime
    ) -> dict[str, dict[datetime, float]]:
        """Hourly consumption of meters (kWh; a meter reset counts as 0)."""
        if not ids:
            return {}
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            end,
            ids,
            "hour",
            {"energy": "kWh"},
            {"change"},
        )
        out: dict[str, dict[datetime, float]] = {}
        for sid, rows in stats.items():
            for row in rows:
                ts = row["start"]
                hour = ts if isinstance(ts, datetime) else dt_util.utc_from_timestamp(ts)
                out.setdefault(sid, {})[hour] = max(0.0, float(row.get("change") or 0.0))
        return out

    # --- grid share -------------------------------------------------------

    async def _shares(self, start: datetime, end: datetime) -> dict[datetime, float] | None:
        """Grid share per hour; None without a grid meter in the Energy dashboard."""
        meters = await energy_dashboard(self.hass)
        if not meters["import"]:
            return None
        keys = ("import", "export", "solar", "battery_out", "battery_in")
        changes = await self._changes({m for k in keys for m in meters[k]}, start, end)
        per: dict[str, dict[datetime, float]] = {k: {} for k in keys}
        for key in keys:
            for meter in meters[key]:
                for hour, value in changes.get(meter, {}).items():
                    per[key][hour] = per[key].get(hour, 0.0) + value
        out: dict[datetime, float] = {}
        for hour, imported in per["import"].items():
            share = grid_share(
                imported,
                per["solar"].get(hour),
                per["export"].get(hour),
                per["battery_out"].get(hour),
                per["battery_in"].get(hour),
            )
            if share is not None:
                out[hour] = share
        return out

    # --- update -----------------------------------------------------------

    @staticmethod
    def _energy(rec: HourRecord, source: str, fuel_factor: float) -> float | None:
        """Paid energy of the heat source in one hour (kWh, or fuel units).

        `fuel_factor` 1 gives the kWh of the fuel (for prices per kWh).
        """
        if source in HEAT_PUMPS:
            vals = [v for v in (rec.elec_heating, rec.elec_dhw) if v is not None]
        elif source in FUEL_SOURCES:
            if rec.fuel is None:
                return None
            return rec.fuel / (fuel_factor or 1.0)
        else:  # district heating: heat is paid
            vals = [v for v in (rec.heat_heating, rec.heat_dhw) if v is not None]
        return sum(vals) if vals else None

    async def async_update(
        self,
        hours: list[HourRecord],
        conf: dict[str, Any],
        end: datetime,
        fuel_factor: float,
        meter_unit: str | None = None,
    ) -> None:
        """Add the finished hours that have no costs yet.

        `meter_unit` is the unit of the fuel meter (all others are in kWh).
        """
        source = conf.get(CONF_HEAT_SOURCE, "air_hp")
        now = dt_util.utcnow()
        tariffs = await self._resolve_tariffs(conf)
        entity = tariffs[0]["entity"] if len(tariffs) == 1 else None
        self.price_entity = entity
        use_share = source in HEAT_PUMPS and conf.get(CONF_PV_SHARE, True)
        if use_share and (own := self._own_meters(conf)):
            # Its own supply meter: all of it is bought, PV does not get there.
            use_share = not own <= set((await energy_dashboard(self.hass))["import"])
        if not use_share:
            self.last_share = None
        self.price_now = None
        self.fuel = source in FUEL_SOURCES
        self.meter_unit = "kWh"
        if source in FUEL_SOURCES and meter_unit not in ENERGY_UNITS:
            self.meter_unit = meter_unit
        fixed = len(tariffs) == 1 and tariffs[0]["number"] is not None
        if self.price_log and not fixed and self.fixed_until is None:
            self.fixed_until = floor_hour(now).isoformat()
            await self._async_save()  # the lines below may return without saving
        units = [self._tariff_unit(t) for t in tariffs]
        price_entities = [t["entity"] for t in tariffs if t["entity"]]
        self._report_units(tariffs)
        seen = dict(self.price_seen)
        if units and units[0] is not None:
            self.price_factor = units[0][0]  # also for the live price while waiting
        if self._missing_price(price_entities, now) or not tariffs:
            return
        if any(u is None for u in units):
            return  # a price entity is not loaded yet or is no price per kWh/unit
        per_energy = units[0][1]  # type: ignore[index]
        if self.meter_unit != "kWh":
            # Prices per kWh and per m³ cannot be mixed: those like the first one.
            same = [i for i, u in enumerate(units) if u[1] == per_energy]  # type: ignore[index]
            tariffs, units = [tariffs[i] for i in same], [units[i] for i in same]
        for tariff, unit in zip(tariffs, units, strict=True):
            if tariff["number"] is not None:
                tariff["number"] *= unit[0]  # type: ignore[index]
        if len(tariffs) == 1 and tariffs[0]["number"] is not None:
            self._log_fixed(tariffs[0]["number"], now)
        before = self.energy_per_unit
        self.energy_per_unit = fuel_factor if self.fuel and per_energy else 1.0
        known, self._basis_known = self._basis_known, True
        if known and (before == 1.0) != (self.energy_per_unit == 1.0):
            # Booked in kWh instead of m³ (or back) from now on.
            self.basis_since = floor_hour(now).isoformat()
        if self.energy_per_unit != 1.0:
            fuel_factor = 1.0  # price per kWh: use the energy content, not m³ or kg
        self.price_now = self._current_price(tariffs)
        if self.costs_from is None:
            start_today = dt_util.as_utc(dt_util.start_of_local_day(dt_util.as_local(now)))
            self.costs_from = start_today.isoformat()
        start = dt_util.parse_datetime(self.costs_from) or end
        done = [dt_util.parse_datetime(k) for k in self.hours]
        last = max((d for d in done if d), default=None)
        if last is not None:
            start = max(start, last + HOUR)
        # Full hours, as in the statistics (local midnight may be at half past).
        start = floor_hour(max(start, end - MAX_CATCH_UP))
        if start >= end:
            if use_share:
                await self._update_share(end)
            return
        energy = {
            rec.start: kwh
            for rec in hours
            if start <= rec.start < end
            and (kwh := self._energy(rec, source, fuel_factor)) is not None
        }
        prices = await self._prices(tariffs, start, end, seen)
        # A whole day: without any value in it the meter is dead, not just late.
        first_share = min(start, end - MAX_OUTAGE)
        shares = await self._shares(first_share, end) if use_share else None
        if shares:
            # The grid meter has no value yet for an hour: wait up to a day
            # instead of booking it as pure grid energy for good.
            waiting = [h for h in energy if h not in shares and end - h < MAX_OUTAGE]
            if waiting:
                first = min(waiting)
                energy = {h: kwh for h, kwh in energy.items() if h < first}
        new = cost_hours(energy, prices, shares)
        if shares:
            self.last_share = shares[max(shares)]
        if not new:
            await self._async_save()
            return
        rows = []
        for item in new:
            self.hours[item.start.isoformat()] = [item.kwh, item.price, item.share]
            self.last_sum += item.cost
            rows.append({"start": item.start, "sum": round(self.last_sum, 4), "state": item.cost})
        await self._async_save()
        self._write_statistics(rows)

    async def _update_share(self, end: datetime) -> None:
        shares = await self._shares(end - HOUR, end)
        if shares:
            self.last_share = shares[max(shares)]

    def _current_price(self, tariffs: list[dict[str, Any]]) -> float | None:
        """Price now; with several tariffs their mean (the live tariff is not known)."""
        prices = []
        for tariff in tariffs:
            if not tariff["entity"]:
                prices.append(tariff["number"])
                continue
            state = self.hass.states.get(tariff["entity"])
            price = parse_price(state.state) if state else None
            unit = self._unit(tariff["entity"])
            if price is not None and unit is not None:
                prices.append(price * unit[0])
        return average(prices)

    def _write_statistics(self, rows: list[dict[str, Any]]) -> None:
        metadata = {
            "mean_type": StatisticMeanType.NONE,
            "has_sum": True,
            "name": f"{self.title} – "
            + ("Heizkosten" if self.hass.config.language == "de" else "heating costs"),
            "source": DOMAIN,
            "statistic_id": self.statistic_id,
            "unit_class": None,
            "unit_of_measurement": self.hass.config.currency,
        }
        try:
            async_add_external_statistics(self.hass, metadata, rows)  # type: ignore[arg-type]
        except Exception as err:  # the stored hours stay; only the statistic is missing
            _LOGGER.warning("Could not write the cost statistic: %s", err)

    # --- read -------------------------------------------------------------

    def _items(self) -> list[CostHour]:
        out = []
        for key, (kwh, price, share) in self.hours.items():
            start = dt_util.parse_datetime(key)
            if start is not None:
                out.append(CostHour(start=start, kwh=kwh, price=price, share=share))
        return sorted(out, key=lambda x: x.start)

    def summary(self, conf: dict[str, Any]) -> dict[str, Any]:
        """Today, the last 7 days and the basis for the what-if costs."""
        items = self._items()
        today = dt_util.as_local(dt_util.utcnow()).date()
        todays = [i for i in items if dt_util.as_local(i.start).date() == today]
        week_start = dt_util.utcnow() - timedelta(days=7)
        if since := dt_util.parse_datetime(self.basis_since or ""):
            week_start = max(week_start, since)
        week = [i for i in items if i.start >= week_start]
        week_kwh = sum(i.kwh for i in week)
        week_cost = sum(i.cost for i in week)
        # by hours: a rolling week touches 8 calendar days
        days = len(week) / 24 if len(week) >= 24 else None
        fixed = conf.get(CONF_FIXED_COSTS)
        priced = self.source != "none" and self.price_now is not None
        metered = bool(self._own_meters(conf))
        return {
            "configured": (priced and metered) or (self.source != "none" and bool(self.hours)),
            # A price, but nothing to multiply it with: say so instead of 0.00.
            "no_meter": priced and not metered and not self.hours,
            "source": self.source,
            "price_entity": self.price_entity,
            "price_factor": self.price_factor,
            "price_now": self.price_now,
            "energy_per_unit": self.energy_per_unit,
            "share_last_hour": self.last_share,
            "currency": self.hass.config.currency,
            "today_kwh": round(sum(i.kwh for i in todays), 2),
            "today_cost": round(sum(i.cost for i in todays), 2),
            "today_until": (todays[-1].start + HOUR).isoformat() if todays else None,
            "fixed_month": float(fixed) if fixed else None,
            "eur_per_kwh_7d": round(week_cost / week_kwh, 4) if week_kwh else None,
            "kwh_per_day_7d": round(week_kwh / days, 2) if days else None,
            "avg_share_7d": average(i.share for i in week),
            "costs_from": self.costs_from,
            "statistic_id": self.statistic_id,
        }
