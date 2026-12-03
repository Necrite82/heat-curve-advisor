"""Heat Curve Advisor – analyses and advises, does not control by default."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import (
    CONF_MAX_VALID_ROOM,
    CONF_VIRTUAL_ACCEPT,
    CONF_VIRTUAL_ROOMS,
    CONF_VIRTUAL_STOP_VALUE,
    CONF_VIRTUAL_TARGET,
    CONF_VIRTUAL_WRITE,
)
from .coordinator import HeatCurveConfigEntry, HeatCurveCoordinator
from .virtual import VirtualRoomManager

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: HeatCurveConfigEntry) -> bool:
    """Set up from a config entry."""
    coordinator = HeatCurveCoordinator(hass, entry)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()

    conf = coordinator.conf
    coordinator.virtual = None
    if conf.get(CONF_VIRTUAL_ROOMS):
        write = bool(conf.get(CONF_VIRTUAL_WRITE) and conf.get(CONF_VIRTUAL_ACCEPT))
        manager = VirtualRoomManager(
            hass,
            entry.entry_id,
            conf[CONF_VIRTUAL_ROOMS],
            float(conf.get(CONF_MAX_VALID_ROOM, 24.0)),
            conf.get(CONF_VIRTUAL_TARGET) if write else None,
            conf.get(CONF_VIRTUAL_STOP_VALUE),
        )
        coordinator.virtual = manager
        manager.async_start()
        entry.async_on_unload(manager.async_stop)

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: HeatCurveConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: HeatCurveConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
