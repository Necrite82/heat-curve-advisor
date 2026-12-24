"""Data update coordinator: reads recorder statistics and runs the analysis."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import hashlib
import itertools
import logging
import math
from typing import Any

from homeassistant.components.recorder import get_instance, history
from homeassistant.components.recorder.statistics import (
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .analysis.advice import build_advice
from .analysis.baseline import (
    RestoreAction,
    capture,
    merge_missing,
    plan_restore,
    still_as_previewed,
)
from .analysis.costs import parse_price
from .analysis.curves import build_model, param_celsius
from .analysis.data import HourRecord
from .analysis.efficiency import count_starts
from .analysis.engine import AnalysisConfig, AnalysisResult, run_analysis
from .analysis.overrides import (
    analyse_param_history,
    lasting_value,
    merge_history,
    merge_points,
)
from .analysis.rooms import RoomConfig
from .analysis.sources import FUEL_SOURCES, HEAT_PUMPS, fuel_factor
from .const import (
    CONF_ADVICE,
    CONF_COMPRESSOR,
    CONF_CURVE_ENTITIES,
    CONF_CURVE_MODEL,
    CONF_CURVE_PARAMS,
    CONF_DATA_FROM,
    CONF_DESIGN_OUTDOOR,
    CONF_ELEC_DHW,
    CONF_ELEC_HEATING,
    CONF_EMITTER,
    CONF_FLAG_ENTITIES,
    CONF_FLOW_ACTUAL,
    CONF_FLOW_TARGET,
    CONF_FUEL,
    CONF_FUEL_EFFICIENCY,
    CONF_FUEL_FACTOR,
    CONF_HEAT_DHW,
    CONF_HEAT_HEATING,
    CONF_HEAT_SOURCE,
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
    CONF_SOURCE_TEMP,
    CONF_SUN,
    CONF_VIRTUAL_TARGET,
    CYCLING_DAYS,
    DEFAULT_LOOKBACK_DAYS,
    DOMAIN,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
)
from .costs import CostTracker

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


def short_hash(text: str) -> str:
    """Stable short id that does not reveal the entity id."""
    return hashlib.sha256(text.encode()).hexdigest()[:12]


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
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}", atomic_writes=True
        )
        # Hours with overrides and status flags, older than the state history.
        self._history_store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.history", atomic_writes=True
        )
        self._history: dict[str, dict[str, float]] = {}
        # Every target the virtual sensor ever had: measurements, no settings.
        self.virtual_targets: set[str] = set()
        self.changes: list[dict[str, Any]] = []
        self._last_params: dict[str, float] | None = None
        self.current_params: dict[str, float] = {}
        # Values the collected data belongs to (each lasted at least 12 h).
        self.lasting_params: dict[str, float] = {}
        # The same as shown by the entities (their unit), for the saved settings.
        self._lasting_raw: dict[str, float] = {}
        # Parameters whose entity has never delivered a number so far: only the
        # number typed into the form is known, and it may be wrong.
        self._unread: set[str] = set()
        self._analysing = asyncio.Lock()
        # VirtualRoomManager, set in __init__.py if configured.
        self.virtual: Any = None
        # Settings before installation; never overwritten automatically.
        self.baseline: dict[str, Any] | None = None
        # Settings right before the last restore (to undo a restore).
        self.pre_restore: dict[str, Any] | None = None
        self.costs = CostTracker(hass, entry.entry_id, entry.title)
        # Today's finished hours (kWh) and the heating energy per day (what-if).
        self.today_energy: dict[str, float | None] = {}
        self.heating_per_day: float | None = None

    @property
    def conf(self) -> dict[str, Any]:
        """Effective configuration.

        The options flow always saves the complete configuration, so once
        options exist they replace the setup data entirely (a field removed
        in the options must not come back from the setup data).
        """
        return dict(self.config_entry.options or self.config_entry.data)

    @property
    def data_from(self) -> datetime | None:
        """User-defined start of usable data (e.g. after an old set-back)."""
        value = self.conf.get(CONF_DATA_FROM)
        if not value:
            return None
        parsed = dt_util.parse_datetime(str(value))
        if parsed is None:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
        return dt_util.as_utc(parsed)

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
        self.baseline = stored.get("baseline")
        self.pre_restore = stored.get("pre_restore")
        self.virtual_targets = set(stored.get("virtual_targets", []))
        self._history = await self._history_store.async_load() or {}
        await self.costs.async_load()

    async def _async_save(self) -> None:
        try:
            await self._store.async_save(
                {
                    "changes": self.changes[-50:],
                    "params": self._last_params,
                    "baseline": self.baseline,
                    "pre_restore": self.pre_restore,
                    "virtual_targets": sorted(self.virtual_targets),
                }
            )
        except HomeAssistantError as err:  # e.g. disk full: keep analysing
            _LOGGER.error("Could not store the change log: %s", err)

    # --- baseline / emergency fallback ---------------------------------

    def settings_entities(self) -> set[str]:
        """Controller settings worth saving.

        The configured curve entities plus every number/select entity on the
        devices of the configured heating entities (e.g. the whole EMS-ESP
        thermostat and boiler). The virtual room sensor target is excluded:
        it is a measurement, not a setting.
        """
        conf = self.conf
        ids = set(conf.get(CONF_CURVE_ENTITIES, {}).values())
        sources = [conf.get(k) for k in TEMP_FIELDS if k != CONF_OUTDOOR] + list(ids)
        ent_reg = er.async_get(self.hass)
        devices = {
            e.device_id for eid in sources if eid and (e := ent_reg.async_get(eid)) and e.device_id
        }
        for device_id in devices:
            for e in er.async_entries_for_device(ent_reg, device_id):
                if e.domain in ("number", "select") and not e.disabled_by:
                    ids.add(e.entity_id)
        return ids - self._measurements()

    def _measurements(self) -> set[str]:
        """Targets of the virtual sensor: writing an old room value back would
        leave the controller on a frozen temperature."""
        ids = set(self.virtual_targets)
        if target := self.conf.get(CONF_VIRTUAL_TARGET):
            ids.add(target)
        if self.virtual is not None:
            ids.update(h["target"] for h in self.virtual.held)
        return ids

    def _states(self, ids: set[str]) -> dict[str, tuple[str | None, dict[str, Any]]]:
        out: dict[str, tuple[str | None, dict[str, Any]]] = {}
        for eid in ids:
            state = self.hass.states.get(eid)
            if state is not None:
                out[eid] = (state.state, dict(state.attributes))
        return out

    async def async_update_baseline(self, force: bool = False) -> None:
        """Take the baseline once; later only add values that were missing."""
        # Remember every target that really got a value of ours. Their saved
        # values stay in the backup (for looking up), a restore leaves them out.
        held = {h["target"] for h in self.virtual.held} if self.virtual else set()
        if held - self.virtual_targets:
            self.virtual_targets |= held
            await self._async_save()
        wanted = self.settings_entities()
        snapshot = capture(self._states(wanted))
        # Renewed on request: the values of this moment, as for the entities.
        current = self._read_params() if force else self.current_params
        params = {k: v for k, v in current.items() if k not in self._unread}
        if not force:
            # An automation may be boosting right now: the original settings are
            # the values that applied before.
            params.update((k, v) for k, v in self.lasting_params.items() if k in params)
            for entity_id, value in self._lasting_raw.items():
                if entity_id in snapshot:
                    snapshot[entity_id]["state"] = str(value)
        if self.baseline is None or force:
            before = (self.baseline or {}).get("entities", {})
            self.baseline = {
                "ts": dt_util.utcnow().isoformat(),
                "curve_params": params,
                # Not reachable right now: the value saved before is kept.
                "entities": {k: v for k, v in before.items() if k in wanted} | snapshot,
            }
            await self._async_save()
            return
        merged = merge_missing(self.baseline.get("entities", {}), snapshot)
        params = {**params, **self.baseline.get("curve_params", {})}
        if merged != self.baseline.get("entities") or params != self.baseline.get("curve_params"):
            self.baseline["entities"] = merged
            self.baseline["curve_params"] = params
            await self._async_save()

    def plan_restore(self, source: str = "baseline") -> tuple[list[RestoreAction], dict[str, str]]:
        """What a restore would change (nothing is written here).

        source "baseline": back to the original settings;
        source "pre_restore": undo the last restore.
        """
        saved = self.baseline if source == "baseline" else self.pre_restore
        skip = self._measurements()
        everything = (saved or {}).get("entities", {})
        entities = {k: v for k, v in everything.items() if k not in skip}
        actions, skipped = plan_restore(entities, self._states(set(entities)))
        skipped |= dict.fromkeys(set(everything) & skip, "virtual_target")
        return actions, dict(sorted(skipped.items()))

    async def async_restore(
        self, actions: list[RestoreAction], undo: bool = False
    ) -> tuple[list[RestoreAction], dict[str, str], dict[str, str]]:
        """Write exactly the previewed actions. Only after explicit confirmation.

        An entity whose value changed since the preview is skipped. `undo`:
        these actions bring back the values from before the last restore.
        """
        ids = {a.entity_id for a in actions}
        actions, skipped = still_as_previewed(actions, self._states(ids))
        if not actions:
            return [], skipped, {}
        # Save the values right before writing, so the restore can be undone. A
        # second try after a partial failure adds to the values saved before.
        now = dt_util.utcnow()
        before = self.pre_restore or {}
        # Not part of this undo, e.g. not reachable: still to be undone later.
        waiting: set[str] = set()
        if undo:
            planned, blocked = self.plan_restore("pre_restore")
            waiting = {k for k, reason in blocked.items() if reason != "virtual_target"}
            waiting |= {a.entity_id for a in planned} - ids
        saved_at = dt_util.parse_datetime(str(before.get("ts") or ""))
        recent = saved_at is not None and now - saved_at < timedelta(hours=1)
        self.pre_restore = {
            "ts": now.isoformat(),
            "entities": {
                **(before.get("entities", {}) if recent else {}),
                **capture(self._states({a.entity_id for a in actions})),
            },
        }
        await self._async_save()
        done: list[RestoreAction] = []
        failed: dict[str, str] = {}
        for action in actions:
            try:
                await self.hass.services.async_call(
                    action.domain,
                    action.service,
                    {"entity_id": action.entity_id, **action.data},
                    blocking=True,
                )
                done.append(action)
            except Exception as err:  # report every failure to the user, never abort
                failed[action.entity_id] = str(err)
        old = before.get("entities", {})
        still = {*failed, *skipped, *waiting}
        if undo and done and still:
            # Not finished: only what is still to be undone, so that trying
            # again does not bring the restored values back.
            self.pre_restore = {
                **before,
                "entities": {k: v for k, v in old.items() if k in still},
            }
            await self._async_save()
        elif failed and before:
            # Not written: what an undo should bring back is still the old
            # entry - if it belongs to this restore and not to one long ago.
            if not done:
                self.pre_restore = before
            elif recent:
                self.pre_restore["entities"].update({k: old[k] for k in failed if k in old})
            await self._async_save()
        curve = set(self.conf.get(CONF_CURVE_ENTITIES, {}).values())
        if curve & {a.entity_id for a in done}:
            await self.async_mark_changed("restore")
        elif done:
            await self.async_request_refresh()
        return done, skipped, failed

    def typed_params(self, params: dict[str, float]) -> dict[str, float]:
        """Those curve parameters that have no entity."""
        entities = self.conf.get(CONF_CURVE_ENTITIES, {})
        return {k: v for k, v in params.items() if k not in entities}

    async def async_applied(self, expected: dict[str, float]) -> bool:
        """The user has set the recommended values on the controller.

        Parameters without an entity were typed into the setup; they take over
        the new values, otherwise the next advice would start from old ones.
        Returns False if the recommendation is no longer the one shown.
        """
        rec = self.data.recommendation if self.data else None
        if rec is None or rec.params_new != expected:
            return False
        typed = self.typed_params(rec.params_new)
        if not typed:
            await self.async_mark_changed("button")
            return True
        self.current_params = {**self.current_params, **typed}
        self._last_params = dict(self.current_params)
        self.changes.append(
            {
                "ts": dt_util.utcnow().isoformat(),
                "source": "button",
                "params": self.current_params,
            }
        )
        await self._async_save()
        conf = self.conf
        conf[CONF_CURVE_PARAMS] = {**conf.get(CONF_CURVE_PARAMS, {}), **typed}
        # The update listener reloads the entry.
        self.hass.config_entries.async_update_entry(self.config_entry, options=conf)
        return True

    async def async_mark_changed(self, source: str = "button") -> None:
        """Record that the user changed the heating curve now."""
        self.changes.append(
            {"ts": dt_util.utcnow().isoformat(), "source": source, "params": self.current_params}
        )
        await self._async_save()
        await self.async_request_refresh()

    def _read_params(self) -> dict[str, float]:
        """Current curve parameters.

        Entity value if configured; while an entity is unavailable (e.g. MQTT
        restart) the last known value is kept, never the setup value.
        """
        conf = self.conf
        params = dict(conf.get(CONF_CURVE_PARAMS, {}))
        known = self._last_params or {}
        self._unread = set()
        for key, entity_id in conf.get(CONF_CURVE_ENTITIES, {}).items():
            state = self.hass.states.get(entity_id)
            try:
                value = param_celsius(
                    key,
                    float(state.state),  # type: ignore[union-attr]
                    state.attributes.get(ATTR_UNIT_OF_MEASUREMENT),  # type: ignore[union-attr]
                )
            except (AttributeError, TypeError, ValueError):
                value = math.nan
            if math.isfinite(value):
                params[key] = value
            elif key in known:
                params[key] = known[key]
            else:
                self._unread.add(key)
        return params

    def _add_change(self, ts: datetime, source: str) -> bool:
        """Log a lasting curve change unless one is already logged near ts."""
        for change in self.changes:
            logged = dt_util.parse_datetime(change["ts"])
            if logged is not None and abs((logged - ts).total_seconds()) < 3600:
                return False
        self.changes.append({"ts": ts.isoformat(), "source": source, "params": self.current_params})
        self.changes.sort(key=lambda c: c["ts"])
        return True

    async def _detect_param_change(
        self, start: datetime, end: datetime
    ) -> tuple[set[float], dict[str, dict[str, float]]]:
        """Detect lasting curve changes.

        Returns the hours with temporary overrides and the value changes to be
        remembered.

        Entity parameters are judged from their history: a new value counts
        as a change only after it lasted 12 h, shorter deviations (e.g. an
        automation using PV surplus) are excluded from the analysis instead.
        Parameters typed into the setup change only via the options.
        """
        params = self._read_params()
        self.current_params = params
        dirty = False
        self.lasting_params = dict(params)
        self._lasting_raw = {}
        keys = {eid: key for key, eid in self.conf.get(CONF_CURVE_ENTITIES, {}).items()}
        entity_ids = list(keys)
        temporary: set[float] = set()
        points: dict[str, dict[str, float]] = {}
        if entity_ids:
            hist = await get_instance(self.hass).async_add_executor_job(
                lambda: history.get_significant_states(
                    self.hass,
                    start,
                    end,
                    entity_ids,
                    significant_changes_only=False,
                    no_attributes=True,
                )
            )
            for entity_id in entity_ids:
                state = self.hass.states.get(entity_id)
                series = []
                for st in [*hist.get(entity_id, []), *([state] if state else [])]:
                    value = parse_price(st.state)
                    if value is None or (series and st.last_changed <= series[-1][0]):
                        continue
                    series.append((st.last_changed, value))
                key = f"value:{entity_id}"
                series, points[key] = merge_points(self._history.get(key, {}), series, start)
                lasting = lasting_value(series, start, end)
                if lasting is not None:
                    # Also while it is unavailable: then its last value may be a boost.
                    if state is not None:
                        unit = state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
                    else:
                        entry = er.async_get(self.hass).async_get(entity_id)
                        unit = entry.unit_of_measurement if entry else None
                    self._lasting_raw[entity_id] = lasting
                    key = keys[entity_id]
                    self.lasting_params[key] = param_celsius(key, lasting, unit)
                changes, temp = analyse_param_history(series, start, end)
                temporary |= temp
                for ts in changes:
                    dirty |= self._add_change(ts, "entity")
        fixed_keys = set(params) - set(self.conf.get(CONF_CURVE_ENTITIES, {}))
        old = self._last_params or {}
        # A parameter not known before (curve type chosen later) is no change.
        if any(k in old and old[k] != params[k] for k in fixed_keys):
            dirty |= self._add_change(dt_util.utcnow(), "options")
        read = {k: v for k, v in params.items() if k not in self._unread}
        if read != self._last_params:
            self._last_params = read
            dirty = True
        if dirty:
            await self._async_save()
        return temporary, points

    def _check_statistics(self, ids: set[str], available: set[str]) -> None:
        """Repair issue for every configured sensor without statistics."""
        prefix = f"no_statistics_{self.config_entry.entry_id}_"
        missing = {f"{prefix}{short_hash(eid)}": eid for eid in ids - available}
        self._delete_other_issues(prefix, set(missing))
        for issue_id, entity_id in missing.items():
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                config_entry_id=self.config_entry.entry_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="no_statistics",
                translation_placeholders={"entity": entity_id},
            )

    def _check_entities(self) -> None:
        """Repair issue for configured entities that no longer exist.

        Without it a renamed curve entity would silently keep its last value.
        """
        if not self.hass.is_running:
            return  # others may still be loading
        conf = self.conf
        registry = er.async_get(self.hass)
        ids = {*conf.get(CONF_CURVE_ENTITIES, {}).values(), *conf.get(CONF_FLAG_ENTITIES, [])}
        if conf.get(CONF_COMPRESSOR):
            ids.add(conf[CONF_COMPRESSOR])
        prefix = f"entity_missing_{self.config_entry.entry_id}_"
        missing = {
            f"{prefix}{short_hash(eid)}": eid
            for eid in ids
            if self.hass.states.get(eid) is None
            and ((entry := registry.async_get(eid)) is None or entry.disabled_by)
        }
        self._delete_other_issues(prefix, set(missing))
        for issue_id, entity_id in missing.items():
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                config_entry_id=self.config_entry.entry_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="entity_missing",
                translation_placeholders={"entity": entity_id},
            )

    async def async_wait_idle(self) -> None:
        """Wait until a running analysis has finished (when unloading)."""
        try:
            async with asyncio.timeout(20), self._analysing:
                pass
        except TimeoutError:
            _LOGGER.warning("The analysis is still running while the entry is unloaded")

    def _delete_other_issues(self, prefix: str, wanted: set[str]) -> None:
        """Remove issues that no longer apply, also of replaced sensors."""
        for issue_id in [
            i_id
            for (domain, i_id) in ir.async_get(self.hass).issues
            if domain == DOMAIN and i_id.startswith(prefix) and i_id not in wanted
        ]:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    async def _async_update_data(self) -> AnalysisResult:
        async with self._analysing:
            return await self._async_analyse()

    async def _async_analyse(self) -> AnalysisResult:
        conf = self.conf
        end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        start = end - timedelta(days=int(conf.get(CONF_LOOKBACK_DAYS, DEFAULT_LOOKBACK_DAYS)))
        found, points = await self._detect_param_change(start, dt_util.utcnow())
        # A change is told from an override after 12 h; then the past is final.
        settled = end - timedelta(days=2)
        history_new: dict[str, dict[str, float]] = points
        temporary, history_new["temporary"] = merge_history(
            self._history.get("temporary", {}), dict.fromkeys(found, 1.0), start, settled
        )
        await self.async_update_baseline()
        self._check_entities()
        rooms_conf: dict[str, dict[str, Any]] = conf.get(CONF_ROOMS, {})
        # One sensor may serve several fields (e.g. target = actual flow).
        temp_ids: dict[str, list[str]] = {}
        energy_ids: dict[str, list[str]] = {}
        for ids, fields in (
            (temp_ids, {**TEMP_FIELDS, CONF_SUN: "sun", CONF_SOURCE_TEMP: "source_temp"}),
            (energy_ids, {**ENERGY_FIELDS, CONF_FUEL: "fuel"}),
        ):
            for conf_key, attr in fields.items():
                if conf.get(conf_key):
                    ids.setdefault(conf[conf_key], []).append(attr)
        fuel_id: str | None = conf.get(CONF_FUEL)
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
            for entity_id in flag_ids:
                states = list(hist.get(entity_id, []))
                # The recorder forgets a state that has not changed for days.
                state = self.hass.states.get(entity_id)
                if state and (not states or state.last_changed > states[-1].last_changed):
                    states.append(state)
                flags[entity_id] = on_fractions(states, start, end)
        for entity_id in flag_ids:
            flags[entity_id], history_new[entity_id] = merge_history(
                self._history.get(entity_id, {}), flags.get(entity_id, {}), start, end
            )
        if history_new != self._history:
            self._history = history_new
            try:
                await self._history_store.async_save(history_new)
            except HomeAssistantError as err:
                _LOGGER.error("Could not store the override history: %s", err)

        hours = self._build_hours(stats, temp_ids, energy_ids, rooms_conf, flags)
        # Unit in which the recorder returned the fuel (also without a state).
        fuel_unit = next(
            (k.get("display_unit_of_measurement") for k in known if k["statistic_id"] == fuel_id),
            None,
        )
        factor = fuel_factor(fuel_unit, conf.get(CONF_FUEL_FACTOR)) if fuel_id else 1.0
        for rec in hours:
            if rec.fuel is not None:
                rec.fuel *= factor
        for rec in hours:
            if rec.start.timestamp() in temporary:
                rec.flags["temporary_override"] = 1.0
        # No parameter advice from a number that was only typed into the form.
        model = (
            None if self._unread else build_model(conf.get(CONF_CURVE_MODEL), self.lasting_params)
        )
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
            heat_source=conf.get(CONF_HEAT_SOURCE, "air_hp"),
            fuel_efficiency=conf.get(CONF_FUEL_EFFICIENCY),
            pending_change=any(
                abs(self.current_params.get(k, v) - v) > 0.01
                for k, v in self.lasting_params.items()
            ),
        )
        result = await self.hass.async_add_executor_job(
            run_analysis, hours, cfg, dt_util.utcnow(), self.last_change, self.data_from
        )
        self._energy_today(hours, conf.get(CONF_HEAT_SOURCE, "air_hp"), factor)
        try:
            await self.costs.async_update(hours, conf, end, factor, fuel_unit)
        except Exception:  # costs must never break the analysis
            _LOGGER.exception("Updating the costs failed")
        if conf.get(CONF_COMPRESSOR) and result.efficiency is not None:
            cycling = await self._cycling(conf[CONF_COMPRESSOR], end)
            if cycling is not None:
                result.efficiency.starts_per_day, result.efficiency.runtime_minutes = cycling
        t_design = float(conf.get(CONF_DESIGN_OUTDOOR, -10.0))
        self._sync_advice(build_advice(result, t_design) if conf.get(CONF_ADVICE, True) else [])
        return result

    def _energy_today(self, hours: list[HourRecord], source: str, factor: float) -> None:
        """kWh of today's finished hours (heating / hot water) and heating per day."""
        today = dt_util.as_local(dt_util.utcnow()).date()
        heat_pump = source in HEAT_PUMPS

        def part(rec: HourRecord, dhw: bool) -> float | None:
            if heat_pump:
                return rec.elec_dhw if dhw else rec.elec_heating
            if source in FUEL_SOURCES:
                return None if dhw else (rec.fuel / factor if rec.fuel is not None else None)
            return rec.heat_dhw if dhw else rec.heat_heating

        todays = [r for r in hours if r.local_date == today]
        heat = [v for r in todays if (v := part(r, False)) is not None]
        dhw = [v for r in todays if (v := part(r, True)) is not None]
        self.today_energy = {
            "heating": round(sum(heat), 2) if heat else None,
            "dhw": round(sum(dhw), 2) if dhw else None,
        }
        week_start = dt_util.utcnow() - timedelta(days=7)
        week = [r for r in hours if r.start >= week_start]
        vals = [v for r in week if (v := part(r, False)) is not None]
        # by hours: a rolling week touches 8 calendar days
        self.heating_per_day = round(sum(vals) / len(vals) * 24, 2) if len(vals) >= 24 else None

    async def _cycling(self, entity_id: str, end: datetime) -> tuple[float, int | None] | None:
        """Compressor starts per day and mean runtime over the last days."""
        start = end - timedelta(days=CYCLING_DAYS)
        hist = await get_instance(self.hass).async_add_executor_job(
            lambda: history.get_significant_states(
                self.hass,
                start,
                end,
                [entity_id],
                significant_changes_only=False,
                no_attributes=True,
            )
        )
        timeline: list[tuple[datetime, bool | None]] = []
        for st in hist.get(entity_id, []):
            if st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                timeline.append((st.last_changed, None))
            else:
                timeline.append((st.last_changed, st.state == STATE_ON))
        return count_starts(timeline, start, end)

    def _sync_advice(self, advice: list[Any]) -> None:
        """Advice as repair issues; issues that no longer apply are removed.

        Each issue can be ignored in the Repairs dashboard; all of them can
        be switched off in the settings.
        """
        prefix = f"advice_{self.config_entry.entry_id}_"
        # Issue ids end up in Home Assistant's analytics: no entity ids in them.
        wanted = {
            f"{prefix}{a.key}" + (f"_{short_hash(a.ident)}" if a.ident else ""): a for a in advice
        }
        self._delete_other_issues(prefix, set(wanted))
        for issue_id, item in wanted.items():
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                config_entry_id=self.config_entry.entry_id,
                is_fixable=False,
                is_persistent=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=f"advice_{item.key}",
                translation_placeholders={"title": self.config_entry.title, **item.placeholders},
            )

    def _build_hours(
        self,
        stats: dict[str, list[dict[str, Any]]],
        temp_ids: dict[str, list[str]],
        energy_ids: dict[str, list[str]],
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
                mean, change = row.get("mean"), row.get("change")
                for attr in temp_ids.get(entity_id, ()):
                    if mean is not None:
                        setattr(record(ts), attr, float(mean))
                    elif attr == "sun" and change is not None:
                        # a PV energy meter instead of a power sensor
                        record(ts).sun = max(0.0, float(change))
                # Meter resets show up as negative changes: ignore them.
                if change is not None and float(change) >= 0:
                    for attr in energy_ids.get(entity_id, ()):
                        setattr(record(ts), attr, float(change))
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
