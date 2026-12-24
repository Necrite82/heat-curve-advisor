"""Virtual room sensor: computes the value and, only if enabled, writes it.

Safety rules for writing (opt-in only):
- values are clamped to 15-26 °C and to the range and step of the target,
- each room sensor counts only while its last report (also an unchanged
  value) is younger than VIRTUAL_STALE_AFTER; this is checked per sensor
  before the median, so too few fresh rooms give no value and writing stops,
- a failed write raises a repair issue instead of failing silently; a target
  that is missing or unavailable counts as failed (Home Assistant skips such
  entities without an error),
- when writing stops (switch off, stale data, unload, Home Assistant stopping)
  an optional "stop value" is written, e.g. to switch the controller's remote
  sensor off, so the controller does not keep regulating on a frozen value,
- "our value is at the controller" is stored before the first write and only
  cleared after the stop value was written: a stop that failed or was missed
  (controller offline, crash, restart) is repeated until it succeeds; after a
  change of the target the old one is still released, without blocking the new,
- without a stop value the controller keeps our last value after a stop; this is
  remembered, so a stop value configured later is still written,
- if the controller shows another value than the one written (e.g. after its
  own restart), the value is sent again,
- a call that does not return within WRITE_TIMEOUT counts as failed, so it
  cannot block the stop value,
- once Home Assistant is stopping, nothing but the stop value is written.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
import math
from typing import Any

from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    UnitOfTemperature,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HassJob,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .analysis.virtual_sensor import clamp_for_writing, virtual_room_temperature
from .const import DOMAIN, STORAGE_VERSION, VIRTUAL_STALE_AFTER, VIRTUAL_WRITE_INTERVAL
from .coordinator import to_celsius

_LOGGER = logging.getLogger(__name__)

# Seconds a write to the controller may take. Home Assistant gives shutdown
# jobs 20 s in all: a running write and the stop value must both fit in.
WRITE_TIMEOUT = 8

# A target without registry entry may appear late after a restart (YAML, MQTT):
# only after this time it counts as gone.
GONE_AFTER = timedelta(days=7)

# A controller may show a written value late or limited: a different value that
# appears later than this was set by somebody else.
REACTION = timedelta(minutes=2)


def virtual_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Storage of the write state (switch position, value at the controller)."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.virtual", atomic_writes=True)


def _number(state: State | None) -> float | None:
    """Finite number shown by an entity."""
    try:
        value = float(state.state)  # type: ignore[union-attr]
    except (AttributeError, TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _holds(state: Any, value: float) -> bool:
    """The controller shows the written value (within its step size)."""
    try:
        shown = float(state.state)
        step = float(state.attributes.get("step") or 0.1)
        value = float(value)  # stored as text by early test versions
    except (AttributeError, TypeError, ValueError):
        return False
    return abs(shown - value) <= max(step, 0.1) / 2 + 0.01


def changed_since(state: State | None, held: dict[str, Any]) -> bool:
    """The target no longer shows the value kept since writing stopped."""
    ours = [v for v in (held.get("kept"), held.get("shown")) if v is not None]
    if not ours or _number(state) is None:
        return False  # unavailable: decided once it is back
    return not any(_holds(state, value) for value in ours)


def kept_info(hass: HomeAssistant, held: dict[str, Any]) -> dict[str, Any] | None:
    """Target and value if it still shows what was kept without a stop value."""
    state = hass.states.get(held["target"])
    if "kept" not in held or changed_since(state, held):
        return None
    shown = _number(state)
    return {"target": held["target"], "value": held["kept"] if shown is None else shown}


class VirtualRoomManager:
    """Keeps the virtual room temperature current."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        rooms: list[str],
        max_valid: float,
        target: str | None,
        stop_value: float | None = None,
        stored: dict[str, Any] | None = None,
        configured: str | None = None,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.rooms = rooms
        self.max_valid = max_valid
        self.target = target  # None while writing is not enabled in the settings
        self.configured = configured or target  # the target chosen in the settings
        self.stop_value = stop_value
        self.value: float | None = None
        self.updated: datetime | None = None  # last report of a plausible room
        self.write_enabled = False
        self.last_written: float | None = None
        self._written_at: datetime | None = None
        self._store = virtual_store(hass, entry_id)
        self._has_store = stored is not None
        stored = stored or {}
        # Position of the switch; None: newly configured or never stored.
        self.enabled_stored: bool | None = stored.get("enabled")
        # {"target", "registry_id", "stop_value"} while the controller holds a
        # value of ours; "kept" is that value once writing stopped without a
        # stop value (nothing more to do unless one is configured later), and
        # "shown" what the controller displayed then (rounded, limited or late).
        self.active: dict[str, Any] | None = stored.get("active")
        # The same for earlier targets that could not be released yet.
        self.owed: list[dict[str, Any]] = stored.get("owed", [])
        self._lock = asyncio.Lock()
        self._failing: set[bool] = set()  # reported failures (True: old target)
        # Targets with a call that did not return in time: it may still arrive.
        self._late: set[str] = set()
        self._stopping = False  # Home Assistant is shutting down
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []

    @property
    def held(self) -> list[dict[str, Any]]:
        """Entities holding a value of ours."""
        return [h for h in (self.active, *self.owed) if h]

    @callback
    def add_listener(self, cb: Callable[[], None]) -> CALLBACK_TYPE:
        """Call `cb` whenever value or write state change; returns the unsubscribe."""
        self._listeners.append(cb)

        @callback
        def remove() -> None:
            if cb in self._listeners:
                self._listeners.remove(cb)

        return remove

    @callback
    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    async def _async_save(self) -> None:
        self._has_store = True
        try:
            await self._store.async_save(
                {"enabled": self.enabled_stored, "active": self.active, "owed": self.owed}
            )
        except HomeAssistantError as err:
            _LOGGER.error("Could not store the write state of the virtual sensor: %s", err)

    async def async_start(self) -> None:
        """Start tracking room sensors and the timer (write, retry a missed stop)."""
        if not self.target and self.enabled_stored is not None:
            # Writing is no longer configured: a later opt-in starts afresh.
            self.enabled_stored = None
            await self._async_save()
        if not self.target:
            ir.async_delete_issue(self.hass, DOMAIN, f"virtual_stale_{self.entry_id}")
        # The stored switch position counts, also if the switch entity itself is
        # disabled in Home Assistant.
        self.write_enabled = bool(self.target and self.enabled_stored)
        if self.rooms:
            self._unsubs.append(
                async_track_state_change_event(self.hass, self.rooms, self._on_change)
            )
        # The timer also lets rooms age out when they stop reporting.
        self._unsubs.append(
            async_track_time_interval(self.hass, self._async_tick, VIRTUAL_WRITE_INTERVAL)
        )
        # Before Home Assistant stops: do not leave the controller on a frozen value.
        self._unsubs.append(self.hass.async_add_shutdown_job(HassJob(self._async_ha_stop)))
        self._recompute()

    async def async_restore_enabled(self, last_state: str | None) -> None:
        """Set the switch position after a start.

        The stored position wins. Installations from before 0.9 have none: then
        only a clear "on" (or no earlier switch at all) enables writing.
        """
        if self.enabled_stored is None:
            fresh_opt_in = self._has_store or last_state is None
            if not fresh_opt_in and last_state != STATE_OFF and self.target and not self.active:
                # Before 0.9 nothing was stored and no stop value was written
                # when Home Assistant stopped: a value of ours may be active
                # (also if the last known position is only "unavailable").
                self.active = self._new_active()
            self.enabled_stored = fresh_opt_in or last_state == STATE_ON
            await self._async_save()
        self.write_enabled = bool(self.enabled_stored)

    async def _async_tick(self, _now: datetime | None = None) -> None:
        self._recompute()
        async with self._lock:
            await self._async_sync()

    async def _async_ha_stop(self) -> None:
        """Home Assistant stops: write the stop value and nothing after it.

        The timer may still fire during the shutdown.
        """
        self._stopping = True
        async with self._lock:
            await self._async_stop()

    def _new_active(self) -> dict[str, Any]:
        entity = er.async_get(self.hass).async_get(self.target) if self.target else None
        return {
            "target": self.target,
            "registry_id": entity.id if entity else None,
            "stop_value": self.stop_value,
        }

    def _follow(self, held: dict[str, Any] | None) -> dict[str, Any] | None:
        """The entity holding a value of ours after it was renamed; None if gone."""
        if held is None:
            return None
        registry = er.async_get(self.hass)
        target, reg_id = held["target"], held.get("registry_id")
        if "missing" in held and self.hass.states.get(target) is not None:
            return {k: v for k, v in held.items() if k != "missing"}
        if reg_id and (entity := registry.async_get(reg_id)):
            return held if entity.entity_id == target else {**held, "target": entity.entity_id}
        if (
            self.hass.is_running
            and target != self.target
            and self.hass.states.get(target) is None
            and registry.async_get(target) is None
        ):
            # Neither loaded nor registered and no longer configured.
            if not reg_id:
                now = dt_util.utcnow()
                since = dt_util.parse_datetime(str(held.get("missing")))
                if since is None:
                    return {**held, "missing": now.isoformat()}
                if now - since < GONE_AFTER:
                    return held  # it may still be loaded
            _LOGGER.warning("%s no longer exists; its stop value cannot be written", target)
            return None
        return held

    def _follow_targets(self) -> bool:
        """Update all held entities; True if something changed."""
        before = (self.active, self.owed)
        self.active = self._follow(self.active)
        if self.active is None:
            self.last_written = None
        self.owed = [held for item in self.owed if (held := self._follow(item))]
        return before != (self.active, self.owed)

    def _stop_value_of(self, held: dict[str, Any]) -> float | None:
        """Stop value: the current setting for the chosen target, else the one stored."""
        value = self.stop_value if held["target"] == self.configured else held["stop_value"]
        return None if value is None else float(value)

    def _issue_id(self, old: bool = False) -> str:
        return f"virtual_{'release' if old else 'write'}_failed_{self.entry_id}"

    async def async_shutdown(self) -> dict[str, Any]:
        """Stop listening; if the controller holds our value, write the stop value.

        Returns what happened, so removal can report it truthfully. The stored
        switch position is kept (this also runs on every reload).
        """
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self.write_enabled = False
        # Read under the lock: a write may still be on its way.
        async with self._lock:
            self._follow_targets()
            last_written = self.last_written
            # A value kept since an earlier stop is no news.
            held = [h for h in self.held if "kept" not in h or self._stop_value_of(h) is not None]
            ok = await self._async_stop() if held else True
            # Report the one that could not be released, if any.
            left = [h for h in self.held if "kept" not in h]
            active = next(iter((left if not ok else None) or held), None)
            stop_value = self._stop_value_of(active) if active else None
            target = active["target"] if active else self.target
            state = self.hass.states.get(target) if target else None
            result: dict[str, Any] = {
                "active": active is not None,
                "target": target,
                # unknown after a restart: what the controller shows
                "last_written": last_written
                if last_written is not None or state is None
                else state.state,
                "stop_value": stop_value,
                "stop_written": stop_value if ok else None,
                "kept": self.kept_value(),
            }
        return result

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        self._recompute()

    @callback
    def _recompute(self) -> None:
        # Freshness is checked per sensor *before* the median: a stale room
        # must not count, and a fresh but implausible value (e.g. 30 °C next
        # to the stove) must not keep stale rooms alive.
        values: list[float | None] = []
        oldest: datetime | None = None
        now = dt_util.utcnow()
        for entity_id in self.rooms:
            state = self.hass.states.get(entity_id)
            if state is None:
                values.append(None)
                continue
            # last_reported also moves when a sensor reports an unchanged value
            reported = getattr(state, "last_reported", None) or state.last_updated
            if now - reported > VIRTUAL_STALE_AFTER:
                values.append(None)
                continue
            try:
                value = to_celsius(
                    float(state.state), state.attributes.get(ATTR_UNIT_OF_MEASUREMENT)
                )
            except (TypeError, ValueError, HomeAssistantError):
                values.append(None)  # no number or no temperature unit
                continue
            values.append(value)
            if oldest is None or reported < oldest:
                oldest = reported
        value = virtual_room_temperature(values, max_valid=self.max_valid)
        self.value = value
        # Only fresh rooms went into the value; it is as old as the oldest of them.
        self.updated = oldest if value is not None else None
        self._notify()

    async def async_set_write(self, enabled: bool) -> bool:
        """Switch writing on/off; switching off writes the stop value.

        Returns False if a write to the controller failed.
        """
        # Set before waiting for the lock: a write in progress is followed by
        # the stop, and no further write starts.
        self.write_enabled = enabled
        self.enabled_stored = enabled
        if enabled:
            self._recompute()
        async with self._lock:
            await self._async_save()
            ok = await self._async_sync()
        if not enabled:
            ir.async_delete_issue(self.hass, DOMAIN, f"virtual_stale_{self.entry_id}")
        self._notify()
        return ok

    async def _async_sync(self) -> bool:
        """Bring the controller to the wanted state (lock held). False: a write failed."""
        if self._stopping:
            return await self._async_stop()
        if self._follow_targets():
            await self._async_save()
        if not self.write_enabled or not self.target:
            return await self._async_stop()
        if self.active is not None and self.active["target"] != self.target:
            # Another target was chosen. The old one is released first, but an
            # unreachable one must not keep the new one from being written.
            self.owed.append(self.active)
            self.active = None
            self.last_written = None
            await self._async_save()
        await self._async_release_owed()
        if self._stopping or not self.write_enabled:  # meanwhile
            return await self._async_stop()
        issue_id = f"virtual_stale_{self.entry_id}"
        if self.value is None:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                config_entry_id=self.entry_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="virtual_stale",
            )
            return await self._async_stop()
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        return await self._async_write(clamp_for_writing(self.value))

    def _target_value(self, state: State, celsius: float) -> float | None:
        """Value in the target's unit, range and step; None if it cannot take one."""
        attrs = state.attributes
        fahrenheit = attrs.get(ATTR_UNIT_OF_MEASUREMENT) == UnitOfTemperature.FAHRENHEIT

        def convert(value: float) -> float:
            return value * 9 / 5 + 32 if fahrenheit else value

        def number(key: str, default: float) -> float:
            try:
                return float(attrs.get(key, default))
            except (TypeError, ValueError):
                return default

        low, high = number("min", -1e6), number("max", 1e6)
        step = max(number("step", 0.1), 0.1)
        if step > convert(1.0) - convert(0.0) + 0.01:
            return None  # too coarse: 22.4 would be written as 20 or 25
        value = round(round(convert(celsius) / step) * step, 2)
        value = min(high, max(low, value))
        # A range far away from room temperatures: this is no room sensor.
        if not convert(14.0) <= value <= convert(27.0):
            return None
        return value

    async def _async_write(self, celsius: float) -> bool:
        """Write the room temperature (°C) unless the controller already has it."""
        target: str = self.target  # type: ignore[assignment]
        state = self.hass.states.get(target)
        if state is None or state.state == STATE_UNAVAILABLE:
            # Nothing is sent, so nothing new is owed either.
            self._report_failure(target, celsius, STATE_UNAVAILABLE)
            return False
        value = self._target_value(state, celsius)
        if value is None:
            if self.active is not None:
                await self._async_stop()
            low, high = state.attributes.get("min"), state.attributes.get("max")
            step = state.attributes.get("step")
            self._report_failure(
                target, celsius, f"{celsius} °C does not fit {low} to {high}, step {step}"
            )
            return False
        if (
            self.last_written is not None
            and abs(self.last_written - value) < 0.05
            and _holds(state, value)
        ):
            self._clear_failure()  # e.g. it was unavailable for a moment
            return True
        if self.active is None:
            # Stored first: after a crash right after the write the stop value
            # is still owed.
            self.active = self._new_active()
            self.owed = [h for h in self.owed if h["target"] != target]
            await self._async_save()
        elif self.active["stop_value"] != self.stop_value or "kept" in self.active:
            self.active = {
                **{k: v for k, v in self.active.items() if k not in ("kept", "shown")},
                "stop_value": self.stop_value,
            }
            await self._async_save()
        if not await self._async_call(target, value):
            return False
        self.last_written = value
        self._written_at = dt_util.utcnow()
        _LOGGER.debug("Wrote virtual room temperature %s to %s", value, target)
        return True

    async def _async_stop(self) -> bool:
        """Release the controller (lock held); True if nothing is owed any more."""
        if self._follow_targets():
            await self._async_save()
        ok = True
        if self.active is None:
            self._clear_failure()
        elif (stop_value := self._stop_value_of(self.active)) is None:
            if "kept" not in self.active:
                state = self.hass.states.get(self.active["target"])
                shown = _number(state)
                kept = shown if self.last_written is None else self.last_written
                self.active = {**self.active, "kept": kept, "shown": shown}
                if self._set_by_hand(state):
                    self.active = None  # nothing of ours is left
                self.last_written = None
                await self._async_save()
            self._clear_failure()
        elif changed_since(self.hass.states.get(self.active["target"]), self.active):
            # Somebody else has set another value since: nothing of ours is left.
            self.active = None
            await self._async_save()
            self._clear_failure()
        else:
            target = self.active["target"]
            late = target in self._late
            ok = await self._async_call(target, stop_value)
            if ok:  # otherwise still owed: the timer tries again
                _LOGGER.info("Wrote stop value %s to %s", stop_value, target)
                self.last_written = None
                if late:
                    # An earlier call may still arrive after it: once more later.
                    self._late.discard(target)
                else:
                    self.active = None
                    await self._async_save()
        released = await self._async_release_owed()
        return ok and released

    def _set_by_hand(self, state: State | None) -> bool:
        """Another value appeared well after our last write."""
        return (
            state is not None
            and _number(state) is not None
            and self.last_written is not None
            and self._written_at is not None
            and not _holds(state, self.last_written)
            and state.last_changed > self._written_at + REACTION
        )

    def kept_value(self) -> dict[str, Any] | None:
        """Target that still shows our last value because no stop value is set."""
        return next((info for h in self.held if (info := kept_info(self.hass, h))), None)

    async def _async_release_owed(self) -> bool:
        """Write the stop value to earlier targets (lock held)."""
        left = []
        for held in self.owed:
            stop_value = self._stop_value_of(held)
            if stop_value is not None and not await self._async_call(
                held["target"], stop_value, old=True
            ):
                left.append(held)
        if left != self.owed:
            self.owed = left
            await self._async_save()
        if not left:
            self._clear_failure(old=True)
        # One that is gone altogether is reported, but no fault of this call.
        return all("missing" in held for held in left)

    @callback
    def _clear_failure(self, old: bool = False) -> None:
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id(old))
        self._failing.discard(old)

    @callback
    def _report_failure(self, target: str, value: float, error: str, old: bool = False) -> None:
        """Repair issue plus one log entry."""
        if old not in self._failing:
            _LOGGER.info("Writing %s to %s failed: %s", value, target, error)
        self._failing.add(old)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_id(old),
            config_entry_id=self.entry_id,
            is_fixable=False,
            severity=ir.IssueSeverity.ERROR,
            translation_key="virtual_release_failed" if old else "virtual_write_failed",
            translation_placeholders={"entity": target, "error": error},
        )

    async def _async_call(self, target: str, value: float, old: bool = False) -> bool:
        """Write one value; a failure raises a repair issue and is logged once."""
        error: str | None = None
        state = self.hass.states.get(target)
        if state is None or state.state == STATE_UNAVAILABLE:
            error = STATE_UNAVAILABLE
        else:
            try:
                async with asyncio.timeout(WRITE_TIMEOUT):
                    await self.hass.services.async_call(
                        target.split(".", 1)[0],
                        "set_value",
                        {ATTR_ENTITY_ID: target, "value": value},
                        blocking=True,
                    )
            except TimeoutError:
                error = f"no answer within {WRITE_TIMEOUT} s"
                self._late.add(target)
            except Exception as err:  # any failure must become visible to the user
                error = str(err)
        if error is not None:
            self._report_failure(target, value, error, old)
            return False
        if old in self._failing:
            _LOGGER.info("Writing to %s works again", target)
        self._clear_failure(old)
        return True
