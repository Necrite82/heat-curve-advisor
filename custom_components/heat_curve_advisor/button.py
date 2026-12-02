"""Buttons: report a curve change, recalculate now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeatCurveConfigEntry, HeatCurveCoordinator
from .entity import HeatCurveEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatCurveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up buttons."""
    coordinator = entry.runtime_data
    async_add_entities([CurveChangedButton(coordinator), RecalculateButton(coordinator)])


class CurveChangedButton(HeatCurveEntity, ButtonEntity):
    """Button "I changed the heating curve": starts a new observation period."""

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "curve_changed")

    async def async_press(self) -> None:
        """Record the change."""
        await self.coordinator.async_mark_changed("button")


class RecalculateButton(HeatCurveEntity, ButtonEntity):
    """Run the analysis now."""

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "recalculate")

    async def async_press(self) -> None:
        """Refresh."""
        await self.coordinator.async_request_refresh()
