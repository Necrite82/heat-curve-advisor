"""Running costs of the heat source, stored hour by hour.

Each finished hour gets its energy, the price valid in that hour and the share
that was paid (grid share; PV and battery count as free). The result is kept
in the integration's storage and written as a long-term statistic, so a later
price or supplier change never rewrites the past.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.recorder import get_instance, history
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    statistics_during_period,
)
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .analysis.costs import (
    HOUR,
    CostHour,
    average,
    cost_hours,
    floor_hour,
    grid_share,
    hourly_prices,
    price_at,
)
from .analysis.data import HourRecord
from .analysis.sources import FUEL_SOURCES, HEAT_PUMPS
from .const import (
    CONF_FIXED_COSTS,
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


async def energy_dashboard_prices(hass: HomeAssistant) -> dict[str, Any]:
    """Price and meters from the Energy dashboard (grid import, solar, battery).

    Returns {"entity": id|None, "number": float|None, "import": [...],
    "export": [...], "solar": [...], "battery_out": [...], "battery_in": [...]}.
    """
    out: dict[str, Any] = {
        "entity": None,
        "number": None,
        "import": [],
        "export": [],
        "solar": [],
        "battery_out": [],
        "battery_in": [],
    }
    try:
        from homeassistant.components.energy.data import (
            async_get_manager,
        )

        manager = await async_get_manager(hass)
    except Exception:  # energy not set up: no defaults
        return out
    data = manager.data or {}
    for src in data.get("energy_sources", []):
        kind = src.get("type")
        if kind == "grid":
            # current format: one import/export pair; legacy: flow_from/flow_to lists
            flows_from = src.get("flow_from") or [src]
            flows_to = src.get("flow_to") or [src]
            for f in flows_from:
                if f.get("stat_energy_from"):
                    out["import"].append(f["stat_energy_from"])
                if out["entity"] is None and out["number"] is None:
                    out["entity"] = f.get("entity_energy_price")
                    out["number"] = f.get("number_energy_price")
            for f in flows_to:
                if f.get("stat_energy_to"):
                    out["export"].append(f["stat_energy_to"])
        elif kind == "solar" and src.get("stat_energy_from"):
            out["solar"].append(src["stat_energy_from"])
        elif kind == "battery":
            if src.get("stat_energy_from"):
                out["battery_out"].append(src["stat_energy_from"])
            if src.get("stat_energy_to"):
                out["battery_in"].append(src["stat_energy_to"])
    return out


class CostTracker:
    """Keeps the hourly costs of one config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str, title: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.title = title
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.costs"
        )
        self.hours: dict[str, list[float]] = {}  # iso hour -> [kwh, price, share]
        self.price_log: list[list[Any]] = []  # [[iso valid_from, price], ...]
        self.costs_from: str | None = None
        self.last_sum = 0.0
        self.last_share: float | None = None
        self.price_now: float | None = None
        self.source: str = "none"  # energy | entity | fixed | none
        self.price_entity: str | None = None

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
        self.last_sum = float(data.get("last_sum", 0.0))

    async def _async_save(self) -> None:
        keep = sorted(self.hours)[-KEEP_HOURS:]
        self.hours = {k: self.hours[k] for k in keep}
        await self._store.async_save(
            {
                "hours": self.hours,
                "price_log": self.price_log[-100:],
                "costs_from": self.costs_from,
                "last_sum": self.last_sum,
            }
        )

    async def async_remove(self) -> None:
        """Delete the stored costs (on removal of the entry)."""
        await self._store.async_remove()

    # --- price ------------------------------------------------------------

    async def _resolve_price(self, conf: dict[str, Any]) -> tuple[str | None, float | None]:
        """(price entity, fixed price) of the chosen price source."""
        choice = conf.get(CONF_PRICE_SOURCE, "energy")
        self.source = choice
        if choice == "entity":
            return conf.get(CONF_PRICE_ENTITY), None
        if choice == "fixed":
            value = conf.get(CONF_PRICE_FIXED)
            return None, float(value) if value is not None else None
        if choice == "energy":
            prefs = await energy_dashboard_prices(self.hass)
            return prefs["entity"], prefs["number"]
        return None, None

    def _log_fixed(self, value: float, now: datetime) -> None:
        """Remember a fixed price from now on (the past keeps its price)."""
        if self.price_log and abs(float(self.price_log[-1][1]) - value) < 1e-9:
            return
        if not self.price_log:
            # first price: valid for today already (today's hours get costs)
            start = dt_util.start_of_local_day(dt_util.as_local(now))
            valid_from = dt_util.as_utc(start)
        else:
            valid_from = floor_hour(now)
        self.price_log.append([valid_from.isoformat(), value])

    async def _entity_prices(self, entity_id: str, start: datetime, end: datetime):
        hist = await get_instance(self.hass).async_add_executor_job(
            lambda: history.get_significant_states(
                self.hass,
                start,
                end,
                [entity_id],
                significant_changes_only=False,
                no_attributes=True,
                include_start_time_state=True,
            )
        )
        timeline: list[tuple[datetime, float | None]] = []
        for st in hist.get(entity_id, []):
            if st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                timeline.append((st.last_changed, None))
                continue
            try:
                timeline.append((st.last_changed, float(st.state)))
            except ValueError:
                timeline.append((st.last_changed, None))
        return hourly_prices(timeline, start, end)

    # --- grid share -------------------------------------------------------

    async def _shares(self, start: datetime, end: datetime) -> dict[datetime, float]:
        prefs = await energy_dashboard_prices(self.hass)
        ids = {k: prefs[k] for k in ("import", "export", "solar", "battery_out", "battery_in")}
        all_ids = {i for v in ids.values() for i in v}
        if not prefs["import"]:
            return {}
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            end,
            all_ids,
            "hour",
            {"energy": "kWh"},
            {"change"},
        )
        per: dict[str, dict[datetime, float]] = {k: {} for k in ids}
        for key, id_list in ids.items():
            for sid in id_list:
                for row in stats.get(sid, []):
                    ts = row["start"]
                    hour = ts if isinstance(ts, datetime) else dt_util.utc_from_timestamp(ts)
                    value = max(0.0, float(row.get("change") or 0.0))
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
        """Paid energy of the heat source in one hour (kWh, or fuel units)."""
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
        self, hours: list[HourRecord], conf: dict[str, Any], end: datetime, fuel_factor: float
    ) -> None:
        """Add the finished hours that have no costs yet."""
        source = conf.get(CONF_HEAT_SOURCE, "air_hp")
        now = dt_util.utcnow()
        entity, fixed = await self._resolve_price(conf)
        self.price_entity = entity
        if fixed is not None:
            self._log_fixed(fixed, now)
        self.price_now = self._current_price(entity, fixed)
        if entity is None and fixed is None:
            return
        if self.costs_from is None:
            start_today = dt_util.as_utc(dt_util.start_of_local_day(dt_util.as_local(now)))
            self.costs_from = start_today.isoformat()
        start = dt_util.parse_datetime(self.costs_from) or end
        done = [dt_util.parse_datetime(k) for k in self.hours]
        last = max((d for d in done if d), default=None)
        if last is not None:
            start = max(start, last + HOUR)
        start = max(start, end - MAX_CATCH_UP)
        if start >= end:
            await self._update_share(end)
            return
        energy = {
            rec.start: kwh
            for rec in hours
            if start <= rec.start < end
            and (kwh := self._energy(rec, source, fuel_factor)) is not None
        }
        if entity:
            prices = await self._entity_prices(entity, start, end)
        else:
            log = [(dt_util.parse_datetime(f), float(p)) for f, p in self.price_log]
            prices = {
                h: p for h in energy if (p := price_at([x for x in log if x[0]], h)) is not None
            }
        shares = (
            await self._shares(start, end)
            if source in HEAT_PUMPS and conf.get(CONF_PV_SHARE, True)
            else {}
        )
        new = cost_hours(energy, prices, shares)
        if shares:
            self.last_share = shares[max(shares)]
        if not new:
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

    def _current_price(self, entity: str | None, fixed: float | None) -> float | None:
        if entity:
            state = self.hass.states.get(entity)
            try:
                return float(state.state) if state else None
            except ValueError:
                return None
        return fixed

    def _write_statistics(self, rows: list[dict[str, Any]]) -> None:
        metadata = {
            "mean_type": StatisticMeanType.NONE,
            "has_sum": True,
            "name": f"{self.title} – Heizkosten",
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
        week = [i for i in items if i.start >= week_start]
        week_kwh = sum(i.kwh for i in week)
        week_cost = sum(i.cost for i in week)
        days = len({dt_util.as_local(i.start).date() for i in week}) or None
        fixed = conf.get(CONF_FIXED_COSTS)
        return {
            "configured": self.source != "none"
            and (self.price_now is not None or bool(self.hours)),
            "source": self.source,
            "price_entity": self.price_entity,
            "price_now": self.price_now,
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
