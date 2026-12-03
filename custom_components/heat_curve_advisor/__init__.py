"""Heat Curve Advisor – analyses and advises, does not control by default."""

from __future__ import annotations

import json
import logging

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MAX_VALID_ROOM,
    CONF_VIRTUAL_ACCEPT,
    CONF_VIRTUAL_ROOMS,
    CONF_VIRTUAL_STOP_VALUE,
    CONF_VIRTUAL_TARGET,
    CONF_VIRTUAL_WRITE,
    DOMAIN,
    STORAGE_VERSION,
)
from .coordinator import HeatCurveConfigEntry, HeatCurveCoordinator
from .panel import async_remove_panel_if_unused, async_setup_panel
from .virtual import VirtualRoomManager

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]
_LOGGER = logging.getLogger(__name__)

PARAM_NAMES = {
    "de": {
        "design": "Auslegung",
        "footpoint": "Fußpunkt",
        "offset": "Anhebung",
        "t_design": "Auslegungs-Außentemperatur",
        "slope": "Neigung",
        "level": "Niveau",
        "curve": "Heizkurve",
        "room_set": "Raumsoll",
        "vl_cold": "Vorlauf kalt",
        "vl_warm": "Vorlauf warm",
        "t_cold": "Außentemp. kalt",
        "t_warm": "Außentemp. warm",
    },
    "en": {
        "design": "Design temperature",
        "footpoint": "Foot point",
        "offset": "Offset",
        "t_design": "Design outdoor temperature",
        "slope": "Slope",
        "level": "Level",
        "curve": "Curve",
        "room_set": "Room set",
        "vl_cold": "Flow cold",
        "vl_warm": "Flow warm",
        "t_cold": "Outdoor cold",
        "t_warm": "Outdoor warm",
    },
}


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
    await async_setup_panel(hass)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: HeatCurveConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: HeatCurveConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        # The entry still counts as loaded here; remove the panel afterwards.
        hass.loop.call_soon(async_remove_panel_if_unused, hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Safety net on deletion: never write to the heating, keep the original settings.

    The original settings are saved as a JSON file in the configuration folder
    and listed in a notification, then the integration's own storage is removed.
    """
    store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
    data = await store.async_load() or {}
    baseline = data.get("baseline")
    if baseline:
        stamp = dt_util.now().strftime("%Y-%m-%d_%H%M")
        name = f"heat_curve_advisor_backup_{stamp}.json"
        path = hass.config.path(name)
        content = json.dumps(
            {"title": entry.title, "saved": baseline.get("ts"), **baseline},
            indent=2,
            ensure_ascii=False,
        )

        def _write() -> None:
            with open(path, "w", encoding="utf-8") as file:
                file.write(content)

        try:
            await hass.async_add_executor_job(_write)
        except OSError as err:
            _LOGGER.warning("Could not save the original settings to %s: %s", path, err)
            name = None
        de = hass.config.language == "de"
        names = PARAM_NAMES["de" if de else "en"]
        curve = [
            f"- {names.get(k, k)}: {v}" for k, v in sorted(baseline.get("curve_params", {}).items())
        ]
        count = len(baseline.get("entities", {}))
        if de:
            head = (
                f"Der Heizkurven-Assistent „{entry.title}“ wurde entfernt. "
                "An deiner Heizung wurde dabei nichts geändert."
            )
            intro = "Deine Heizkurve vor der Installation:"
            tail = (
                f"Alle {count} gesicherten Einstellungen stehen in der Datei `{name}` "
                "im Konfigurationsordner. Bei Bedarf am Regler zurückstellen."
                if name
                else "Die Datei mit allen Einstellungen konnte nicht gespeichert werden."
            )
            title = "Heizkurven-Assistent entfernt"
        else:
            head = (
                f'Heat Curve Advisor "{entry.title}" was removed. '
                "Nothing was changed on your heating."
            )
            intro = "Your heating curve before installation:"
            tail = (
                f"All {count} saved settings are in the file `{name}` in the configuration "
                "folder. Set them back on your controller if needed."
                if name
                else "The file with all settings could not be saved."
            )
            title = "Heat Curve Advisor removed"
        message = chr(10).join([head, "", intro, *(curve or ["-"]), "", tail])
        persistent_notification.async_create(
            hass, message, title=title, notification_id=f"{DOMAIN}_removed_{entry.entry_id}"
        )
    await store.async_remove()
