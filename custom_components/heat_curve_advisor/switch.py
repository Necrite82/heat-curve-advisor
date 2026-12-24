"""Switch to stop/start writing the virtual room temperature immediately.

Exists only if writing was enabled (with risk acceptance) in the options.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .coordinator import HeatCurveConfigEntry, HeatCurveCoordinator
from .entity import HeatCurveEntity, remove_unused

# Writes go to one heating controller: one at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatCurveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch only when writing is configured."""
    coordinator = entry.runtime_data
    switches = []
    if coordinator.virtual is not None and coordinator.virtual.target:
        switches.append(VirtualWriteSwitch(coordinator))
    remove_unused(hass, entry, "switch", {s.unique_id for s in switches})
    async_add_entities(switches)


class VirtualWriteSwitch(HeatCurveEntity, SwitchEntity, RestoreEntity):
    """Write virtual room temperature to the heating controller."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "virtual_write")
        self._manager = coordinator.virtual

    async def async_added_to_hass(self) -> None:
        """Restore the position; on right after the user enabled it."""
        await super().async_added_to_hass()
        self.async_on_remove(self._manager.add_listener(self._handle_manager))
        last = await self.async_get_last_state()
        await self._manager.async_restore_enabled(None if last is None else last.state)

    @callback
    def _handle_manager(self) -> None:
        """Also stopped from elsewhere (settings page, guided removal)."""
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """The switch must always work, also when the analysis has a problem."""
        return True

    @property
    def is_on(self) -> bool:
        """Writing active."""
        return self._manager.write_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start writing."""
        ok = await self._manager.async_set_write(True)
        self.async_write_ha_state()
        self._raise_if_failed(ok)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop writing immediately (writes the stop value if configured)."""
        ok = await self._manager.async_set_write(False)
        self.async_write_ha_state()
        self._raise_if_failed(ok)

    def _raise_if_failed(self, ok: bool) -> None:
        """A failed write is shown to the user (and kept as a repair issue)."""
        if not ok:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="write_failed",
                translation_placeholders={"entity": str(self._manager.target)},
            )
