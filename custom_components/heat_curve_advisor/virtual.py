"""Virtual room sensor: computes the value and, only if enabled, writes it.

Safety rules for writing (opt-in only):
- values are clamped to 15-26 °C,
- room sensors count as alive by their last report (also an unchanged value),
  writing stops when no plausible room reported for VIRTUAL_STALE_AFTER,
- a failed write raises a repair issue instead of failing silently,
- when writing stops (switch off, stale data, unload) an optional "stop value"
  is written once, e.g. to switch the controller's remote sensor off, so the
  controller does not keep regulating on a frozen value.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import logging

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
        if self.target:
            self._unsubs.append(
                async_track_time_interval(self.hass, self._async_write, VIRTUAL_WRITE_INTERVAL)
            )
        self._recompute()

    @callback
    def async_stop(self) -> None:
        """Stop all listeners; write the stop value if writing was active."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self.write_enabled and self.target:
            self.hass.async_create_task(self._async_write_stop())

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        self._recompute()

    @callback
    def _recompute(self) -> None:
        values: list[float | None] = []
        newest: datetime | None = None
        for entity_id in self.rooms:
            state = self.hass.states.get(entity_id)
            if state is None:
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
            # last_reported also moves when a sensor reports an unchanged value
            reported = getattr(state, "last_reported", None) or state.last_updated
            if newest is None or reported > newest:
                newest = reported
        value = virtual_room_temperature(values, max_valid=self.max_valid)
        self.value = value
        self.updated = newest if value is not None else None
        for cb in self._listeners:
            cb()

    async def async_set_write(self, enabled: bool) -> None:
        """Switch writing on/off; switching off writes the stop value."""
        self.write_enabled = enabled
        if enabled:
            await self._async_write()
        else:
            await self._async_write_stop()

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

    async def _async_write_stop(self) -> None:
        """Write the configured stop value once (if any)."""
        if self._stopped or not self.target or self.stop_value is None:
            self._stopped = True
            return
        if await self._async_call(self.stop_value):
            self._stopped = True
            self.last_written = None
            _LOGGER.info("Wrote stop value %s to %s", self.stop_value, self.target)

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
