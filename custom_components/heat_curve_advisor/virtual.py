"""Virtual room sensor: computes the value and, only if enabled, writes it.

Safety rules for writing (opt-in only):
- values are clamped to 15-26 °C,
- each room sensor counts only while its last report (also an unchanged
  value) is younger than VIRTUAL_STALE_AFTER; this is checked per sensor
  before the median, so too few fresh rooms give no value and writing stops,
- a failed write raises a repair issue instead of failing silently,
- when writing stops (switch off, stale data, unload) an optional "stop value"
  is written once, e.g. to switch the controller's remote sensor off, so the
  controller does not keep regulating on a frozen value.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import logging
from typing import Any

from homeassistant.const import ATTR_ENTITY_ID, ATTR_UNIT_OF_MEASUREMENT, UnitOfTemperature
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .analysis.virtual_sensor import clamp_for_writing, virtual_room_temperature
from .const import DOMAIN, VIRTUAL_STALE_AFTER, VIRTUAL_WRITE_INTERVAL
from .coordinator import to_celsius

_LOGGER = logging.getLogger(__name__)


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
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.rooms = rooms
        self.max_valid = max_valid
        self.target = target
        self.stop_value = stop_value
        self.value: float | None = None
        self.updated: datetime | None = None  # last report of a plausible room
        self.write_enabled = False
        self.last_written: float | None = None
        self.last_call_ok = True
        self._stopped = True  # stop value already written / nothing written yet
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []

    def add_listener(self, cb: Callable[[], None]) -> None:
        """Called whenever the value changes."""
        self._listeners.append(cb)

    @callback
    def async_start(self) -> None:
        """Start tracking room sensors and the write timer."""
        self._unsubs.append(async_track_state_change_event(self.hass, self.rooms, self._on_change))
        # The timer also lets rooms age out when they stop reporting.
        self._unsubs.append(
            async_track_time_interval(self.hass, self._async_tick, VIRTUAL_WRITE_INTERVAL)
        )
        self._recompute()

    async def _async_tick(self, _now: datetime | None = None) -> None:
        self._recompute()
        await self._async_write()

    async def async_shutdown(self) -> dict[str, Any]:
        """Stop listening; if writing was active, write the stop value (awaited).

        Returns what happened, so removal can report it truthfully.
        """
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        result: dict[str, Any] = {
            "active": bool(self.write_enabled and self.target),
            "target": self.target,
            "last_written": self.last_written,
            "stop_written": None,
        }
        if result["active"]:
            if await self._async_write_stop():
                result["stop_written"] = self.stop_value
            self.write_enabled = False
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
            except (TypeError, ValueError):
                values.append(None)
                continue
            values.append(value)
            if oldest is None or reported < oldest:
                oldest = reported
        value = virtual_room_temperature(values, max_valid=self.max_valid)
        self.value = value
        # Only fresh rooms went into the value; it is as old as the oldest of them.
        self.updated = oldest if value is not None else None
        for cb in self._listeners:
            cb()

    async def async_set_write(self, enabled: bool) -> bool:
        """Switch writing on/off; switching off writes the stop value.

        Returns False if a write to the controller failed.
        """
        self.write_enabled = enabled
        self.last_call_ok = True
        if enabled:
            await self._async_write()
        else:
            await self._async_write_stop()
        return self.last_call_ok

    async def _async_call(self, value: float) -> bool:
        """Write one value; on failure raise a repair issue."""
        issue_id = f"virtual_write_failed_{self.entry_id}"
        domain = self.target.split(".", 1)[0]  # type: ignore[union-attr]
        try:
            await self.hass.services.async_call(
                domain,
                "set_value",
                {ATTR_ENTITY_ID: self.target, "value": value},
                blocking=True,
            )
        except Exception as err:  # any failure must become visible to the user
            self.last_call_ok = False
            _LOGGER.warning("Writing %s to %s failed: %s", value, self.target, err)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="virtual_write_failed",
                translation_placeholders={"entity": str(self.target), "error": str(err)},
            )
            return False
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        return True

    async def _async_write_stop(self) -> bool:
        """Write the configured stop value once (if any); True if written now."""
        if self._stopped or not self.target or self.stop_value is None:
            self._stopped = True
            return False
        if await self._async_call(self.stop_value):
            self._stopped = True
            self.last_written = None
            _LOGGER.info("Wrote stop value %s to %s", self.stop_value, self.target)
            return True
        return False

    async def _async_write(self, _now: datetime | None = None) -> None:
        """Write the value to the heating controller – only if enabled."""
        if not self.write_enabled or not self.target:
            return
        self._recompute()
        issue_id = f"virtual_stale_{self.entry_id}"
        if (
            self.value is None
            or self.updated is None
            or dt_util.utcnow() - self.updated > VIRTUAL_STALE_AFTER
        ):
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="virtual_stale",
            )
            await self._async_write_stop()
            return
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        value = clamp_for_writing(self.value)
        target_state = self.hass.states.get(self.target)
        unit = target_state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if target_state else None
        if unit == UnitOfTemperature.FAHRENHEIT:
            value = round(value * 9 / 5 + 32, 1)
        if self.last_written is not None and abs(self.last_written - value) < 0.05:
            return
        if await self._async_call(value):
            self.last_written = value
            self._stopped = False
            _LOGGER.debug("Wrote virtual room temperature %s to %s", value, self.target)
