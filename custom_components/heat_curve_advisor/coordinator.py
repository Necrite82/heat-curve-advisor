"""Data update coordinator: reads recorder statistics and runs the analysis."""

from __future__ import annotations

from datetime import datetime, timedelta
import itertools
import logging
from typing import Any

from homeassistant.components.recorder import get_instance, history
from homeassistant.components.recorder.statistics import (
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .analysis.curves import build_model
from .analysis.data import HourRecord
from .analysis.engine import AnalysisConfig, AnalysisResult, run_analysis
from .analysis.rooms import RoomConfig
from .const import (
    CONF_CURVE_ENTITIES,
    CONF_CURVE_MODEL,
    CONF_CURVE_PARAMS,
    CONF_ELEC_DHW,
    CONF_ELEC_HEATING,
    CONF_EMITTER,
    CONF_FLAG_ENTITIES,
    CONF_FLOW_ACTUAL,
    CONF_FLOW_TARGET,
    CONF_HEAT_DHW,
    CONF_HEAT_HEATING,
    CONF_LOOKBACK_DAYS,
    CONF_MAX_FLOW,
    CONF_MAX_VALID_ROOM,
    CONF_NIGHT_END,
    CONF_NIGHT_START,
    CONF_OUTDOOR,
    CONF_OUTDOOR_DAMPED,
    CONF_RETURN,
    CONF_ROOM_EXTRA_HEAT,
    CONF_ROOM_TARGET,
    CONF_ROOM_WEIGHT,
    CONF_ROOMS,
    DEFAULT_LOOKBACK_DAYS,
    DOMAIN,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

TEMP_FIELDS = {
    CONF_OUTDOOR: "t_out",
    CONF_OUTDOOR_DAMPED: "t_out_damped",
    CONF_FLOW_TARGET: "flow_target",
    CONF_FLOW_ACTUAL: "flow_actual",
    CONF_RETURN: "return_temp",
}
ENERGY_FIELDS = {
    CONF_HEAT_HEATING: "heat_heating",
    CONF_ELEC_HEATING: "elec_heating",
    CONF_HEAT_DHW: "heat_dhw",
    CONF_ELEC_DHW: "elec_dhw",
}

type HeatCurveConfigEntry = ConfigEntry["HeatCurveCoordinator"]


def _ts(value: Any) -> float:
    """Statistic row start as unix timestamp (float or datetime)."""
    return value.timestamp() if isinstance(value, datetime) else float(value)


def on_fractions(states: list[Any], start: datetime, end: datetime) -> dict[float, float]:
    """Share of each hour in which a binary entity was "on"."""
    out: dict[float, float] = {}
    if not states:
        return out
    timeline = [(s.last_changed, s.state == STATE_ON) for s in states]
    timeline.append((end, False))
    for (t0, on), (t1, _) in itertools.pairwise(timeline):
        if not on:
            continue
        t0 = max(t0, start)
        while t0 < t1:
            hour = t0.replace(minute=0, second=0, microsecond=0)
            nxt = min(hour + timedelta(hours=1), t1)
            key = hour.timestamp()
            out[key] = out.get(key, 0.0) + (nxt - t0).total_seconds() / 3600
            t0 = nxt
    return out


class HeatCurveCoordinator(DataUpdateCoordinator[AnalysisResult]):
    """Fetch hourly statistics and analyse them once per hour."""

    config_entry: HeatCurveConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HeatCurveConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.changes: list[dict[str, Any]] = []
        self._last_params: dict[str, float] | None = None
        self.current_params: dict[str, float] = {}
        # VirtualRoomManager, set in __init__.py if configured.
        self.virtual: Any = None

    @property
    def conf(self) -> dict[str, Any]:
        """Effective configuration (options override data)."""
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def last_change(self) -> datetime | None:
        """Time of the most recent heating curve change."""
        if not self.changes:
            return None
        return dt_util.parse_datetime(self.changes[-1]["ts"])

    async def async_load(self) -> None:
        """Load the change log."""
        stored = await self._store.async_load() or {}
        self.changes = stored.get("changes", [])
        self._last_params = stored.get("params")

    async def _async_save(self) -> None:
        await self._store.async_save({"changes": self.changes[-50:], "params": self._last_params})

    async def async_mark_changed(self, source: str = "button") -> None:
        """Record that the user changed the heating curve now."""
        self.changes.append(
            {"ts": dt_util.utcnow().isoformat(), "source": source, "params": self.current_params}
        )
        await self._async_save()
        await self.async_request_refresh()

    def _read_params(self) -> dict[str, float]:
        """Current curve parameters: entity value if configured, else config."""
        conf = self.conf
        params = dict(conf.get(CONF_CURVE_PARAMS, {}))
        for key, entity_id in conf.get(CONF_CURVE_ENTITIES, {}).items():
            state = self.hass.states.get(entity_id)
            try:
                params[key] = float(state.state)  # type: ignore[union-attr]
            except (AttributeError, TypeError, ValueError):
                continue
        return params

    async def _detect_param_change(self) -> None:
        params = self._read_params()
        self.current_params = params
        if self._last_params is not None and params != self._last_params:
            self.changes.append(
                {"ts": dt_util.utcnow().isoformat(), "source": "entity", "params": params}
            )
        if params != self._last_params:
            self._last_params = params
            await self._async_save()

    def _check_statistics(self, ids: set[str], available: set[str]) -> None:
        """Repair issue for every configured sensor without statistics."""
        for entity_id in ids:
            issue_id = f"no_statistics_{self.config_entry.entry_id}_{entity_id}"
            if entity_id in available:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            else:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="no_statistics",
                    translation_placeholders={"entity": entity_id},
                )

    async def _async_update_data(self) -> AnalysisResult:
        conf = self.conf
        await self._detect_param_change()

        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        start = end - timedelta(days=int(conf.get(CONF_LOOKBACK_DAYS, DEFAULT_LOOKBACK_DAYS)))
        rooms_conf: dict[str, dict[str, Any]] = conf.get(CONF_ROOMS, {})
        temp_ids = {conf[k]: f for k, f in TEMP_FIELDS.items() if conf.get(k)}
        energy_ids = {conf[k]: f for k, f in ENERGY_FIELDS.items() if conf.get(k)}
        all_ids = set(temp_ids) | set(energy_ids) | set(rooms_conf)
        flag_ids: list[str] = conf.get(CONF_FLAG_ENTITIES, [])

        recorder = get_instance(self.hass)
        stats = await recorder.async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            end,
            all_ids,
            "hour",
            {"temperature": UnitOfTemperature.CELSIUS, "energy": "kWh"},
            {"mean", "change"},
        )
        known = await recorder.async_add_executor_job(list_statistic_ids, self.hass, all_ids)
        self._check_statistics(all_ids, {k["statistic_id"] for k in known})

        flags: dict[str, dict[float, float]] = {}
        if flag_ids:
            hist = await recorder.async_add_executor_job(
                lambda: history.get_significant_states(
                    self.hass,
                    start,
                    end,
                    flag_ids,
                    significant_changes_only=False,
                    no_attributes=True,
                )
            )
            for entity_id, states in hist.items():
                flags[entity_id] = on_fractions(states, start, end)

        hours = self._build_hours(stats, temp_ids, energy_ids, rooms_conf, flags)
        model = build_model(conf.get(CONF_CURVE_MODEL), self.current_params)
        cfg = AnalysisConfig(
            rooms=[
                RoomConfig(
                    room_id=eid,
                    name=r.get("name", eid),
                    target=float(r.get(CONF_ROOM_TARGET, 21.0)),
                    weight=float(r.get(CONF_ROOM_WEIGHT, 1.0)),
                    extra_heat=bool(r.get(CONF_ROOM_EXTRA_HEAT, False)),
                )
                for eid, r in rooms_conf.items()
            ],
            emitter=conf.get(CONF_EMITTER, "radiators"),
            max_flow=conf.get(CONF_MAX_FLOW),
            model=model,
            night_start=int(conf.get(CONF_NIGHT_START, 23)),
            night_end=int(conf.get(CONF_NIGHT_END, 6)),
            max_valid_room=float(conf.get(CONF_MAX_VALID_ROOM, 24.0)),
        )
        return await self.hass.async_add_executor_job(
            run_analysis, hours, cfg, dt_util.utcnow(), self.last_change
        )

    def _build_hours(
        self,
        stats: dict[str, list[dict[str, Any]]],
        temp_ids: dict[str, str],
        energy_ids: dict[str, str],
        rooms: dict[str, Any],
        flags: dict[str, dict[float, float]],
    ) -> list[HourRecord]:
        by_hour: dict[float, HourRecord] = {}

        def record(ts: float) -> HourRecord:
            if ts not in by_hour:
                local = dt_util.as_local(dt_util.utc_from_timestamp(ts))
                by_hour[ts] = HourRecord(
                    start=dt_util.utc_from_timestamp(ts),
                    local_hour=local.hour,
                    local_date=local.date(),
                )
            return by_hour[ts]

        for entity_id, rows in stats.items():
            for row in rows:
                ts = _ts(row["start"])
                if entity_id in temp_ids and row.get("mean") is not None:
                    setattr(record(ts), temp_ids[entity_id], float(row["mean"]))
                if entity_id in energy_ids and row.get("change") is not None:
                    # Meter resets show up as negative changes: ignore them.
                    change = float(row["change"])
                    if change >= 0:
                        setattr(record(ts), energy_ids[entity_id], change)
                if entity_id in rooms and row.get("mean") is not None:
                    record(ts).rooms[entity_id] = float(row["mean"])
        for entity_id, fractions in flags.items():
            for ts, frac in fractions.items():
                if ts in by_hour:
                    by_hour[ts].flags[entity_id] = frac
        return [by_hour[k] for k in sorted(by_hour)]


def to_celsius(value: float, unit: str | None) -> float:
    """Convert a temperature to °C (statistics are requested in °C anyway)."""
    if unit in (None, UnitOfTemperature.CELSIUS):
        return value
    return TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS)
