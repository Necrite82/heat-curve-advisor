"""Buttons: report a curve change, recalculate now."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HeatCurveConfigEntry, HeatCurveCoordinator
from .entity import HeatCurveEntity

# One press at a time.
PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatCurveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up buttons."""
    coordinator = entry.runtime_data
    async_add_entities([CurveChangedButton(coordinator), RecalculateButton(coordinator)])


class AdvisorButton(HeatCurveEntity, ButtonEntity):
    """A button that also works while the last analysis failed."""

    @property
    def available(self) -> bool:
        """Always."""
        return True


class CurveChangedButton(AdvisorButton):
    """Button "I changed the heating curve": starts a new observation period."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "curve_changed")

    async def async_press(self) -> None:
        """Record the change."""
        await self.coordinator.async_mark_changed("button")


class RecalculateButton(AdvisorButton):
    """Run the analysis now."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "recalculate")

    async def async_press(self) -> None:
        """Refresh."""
        await self.coordinator.async_request_refresh()
