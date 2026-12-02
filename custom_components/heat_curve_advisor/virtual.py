"""Virtual room sensor: computes the value and, only if enabled, writes it."""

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
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.rooms = rooms
        self.max_valid = max_valid
        self.target = target
        self.value: float | None = None
        self.updated: datetime | None = None
        self.write_enabled = False
        self.last_written: float | None = None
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
        """Stop all listeners."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        self._recompute()

    @callback
    def _recompute(self) -> None:
        values: list[float | None] = []
        for entity_id in self.rooms:
            state = self.hass.states.get(entity_id)
            try:
                values.append(
                    to_celsius(
                        float(state.state),  # type: ignore[union-attr]
                        state.attributes.get(ATTR_UNIT_OF_MEASUREMENT),  # type: ignore[union-attr]
                    )
                )
            except (AttributeError, TypeError, ValueError):
                values.append(None)
        value = virtual_room_temperature(values, max_valid=self.max_valid)
        if value is not None:
            self.updated = dt_util.utcnow()
        self.value = value
        for cb in self._listeners:
            cb()

    async def _async_write(self, _now: datetime | None = None) -> None:
        """Write the value to the heating controller – only if enabled."""
        if not self.write_enabled or not self.target:
            return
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
            return
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        value = clamp_for_writing(self.value)
        target_state = self.hass.states.get(self.target)
        unit = target_state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) if target_state else None
        if unit == UnitOfTemperature.FAHRENHEIT:
            value = round(value * 9 / 5 + 32, 1)
        if self.last_written is not None and abs(self.last_written - value) < 0.05:
            return
        domain = self.target.split(".", 1)[0]
        await self.hass.services.async_call(
            domain,
            "set_value",
            {ATTR_ENTITY_ID: self.target, "value": value},
            blocking=True,
        )
        self.last_written = value
        _LOGGER.debug("Wrote virtual room temperature %s to %s", value, self.target)
