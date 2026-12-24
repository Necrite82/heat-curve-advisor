"""Base entity."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HeatCurveConfigEntry, HeatCurveCoordinator


@callback
def remove_unused(
    hass: HomeAssistant, entry: HeatCurveConfigEntry, domain: str, used: set[str | None]
) -> None:
    """Remove entities the current settings no longer provide."""
    registry = er.async_get(hass)
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        if item.domain == domain and item.unique_id not in used:
            registry.async_remove(item.entity_id)


class HeatCurveEntity(CoordinatorEntity[HeatCurveCoordinator]):
    """Common device info; entity names come from translations."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: HeatCurveCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
            manufacturer="Heat Curve Advisor",
        )
