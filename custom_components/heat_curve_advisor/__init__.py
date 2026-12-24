"""Heat Curve Advisor – analyses and advises, does not control by default."""

from __future__ import annotations

import json
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_FLOW_TARGET,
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
from .settings import circuit_taken
from .virtual import VirtualRoomManager, virtual_store

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]
# What the virtual room sensor did at the last unload (per entry).
SHUTDOWN_KEY = f"{DOMAIN}_shutdown"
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
    # The flow target identifies the circuit; it may have been changed since.
    circuit = (entry.options or entry.data).get(CONF_FLOW_TARGET)
    if circuit and circuit != entry.unique_id and not circuit_taken(hass, entry, circuit):
        hass.config_entries.async_update_entry(entry, unique_id=circuit)
    coordinator = HeatCurveCoordinator(hass, entry)
    await coordinator.async_load()
    # Only for a removal right after the unload; outdated from now on.
    hass.data.get(SHUTDOWN_KEY, {}).pop(entry.entry_id, None)

    # Before the first analysis: a stop value still owed must not wait for it.
    conf = coordinator.conf
    coordinator.virtual = None
    # Also without rooms: a stop value from before may still be owed.
    stored = await virtual_store(hass, entry.entry_id).async_load()
    active = (stored or {}).get("active")
    owed = (stored or {}).get("owed") or (
        # A value kept without a stop value matters only once there is one.
        active and ("kept" not in active or conf.get(CONF_VIRTUAL_STOP_VALUE) is not None)
    )
    if not conf.get(CONF_VIRTUAL_ROOMS) and not owed:
        # No virtual sensor (any more): a later opt-in starts afresh.
        for kind in ("stale", "write_failed", "release_failed"):
            ir.async_delete_issue(hass, DOMAIN, f"virtual_{kind}_{entry.entry_id}")
        if stored and stored.get("enabled") is not None:
            await virtual_store(hass, entry.entry_id).async_save({**stored, "enabled": None})
    else:
        write = bool(
            conf.get(CONF_VIRTUAL_ROOMS)
            and conf.get(CONF_VIRTUAL_WRITE)
            and conf.get(CONF_VIRTUAL_ACCEPT)
        )
        manager = VirtualRoomManager(
            hass,
            entry.entry_id,
            conf.get(CONF_VIRTUAL_ROOMS, []),
            float(conf.get(CONF_MAX_VALID_ROOM, 24.0)),
            conf.get(CONF_VIRTUAL_TARGET) if write else None,
            conf.get(CONF_VIRTUAL_STOP_VALUE),
            stored,
            conf.get(CONF_VIRTUAL_TARGET),
        )
        coordinator.virtual = manager
    try:
        if coordinator.virtual is not None:
            await coordinator.virtual.async_start()
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        await async_setup_panel(hass)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:  # also a cancelled setup must not leave it running
        if coordinator.virtual is not None:
            await coordinator.virtual.async_shutdown()
        raise

    # Costs are booked per finished hour: refresh shortly after each full hour.
    async def _hourly(_now: Any) -> None:
        await coordinator.async_request_refresh()

    entry.async_on_unload(async_track_time_change(hass, _hourly, minute=5, second=0))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: HeatCurveConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: HeatCurveConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        manager = getattr(entry.runtime_data, "virtual", None)
        if manager is not None:
            # Awaited, so a removal right after this knows what was written.
            info = await manager.async_shutdown()
            hass.data.setdefault(SHUTDOWN_KEY, {})[entry.entry_id] = info
            if entry.disabled_by and info["active"] and info["stop_written"] is None:
                # Repair issues of a disabled entry are hidden and nobody tries
                # again: tell it in a notification.
                de = hass.config.language == "de"
                persistent_notification.async_create(
                    hass,
                    _controller_text(info, de),
                    title="Heizkurven-Assistent deaktiviert"
                    if de
                    else "Heat Curve Advisor disabled",
                    notification_id=f"{DOMAIN}_disabled_{entry.entry_id}",
                )
        # A running analysis must not write its files after a deletion.
        await entry.runtime_data.async_wait_idle()
        # Not on a mere reload: Home Assistant would send users away from the page.
        if entry.disabled_by:
            async_remove_panel_if_unused(hass, entry)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Safety net on deletion: keep the original settings, report truthfully.

    Deleting writes nothing new. Only if automatic mode was still on, Home
    Assistant's unload before the deletion has written the configured stop
    value once (as on every stop); the notification says so. The original
    settings are saved as a JSON file in the configuration folder; the
    integration's own storage is only removed once that file exists.
    """
    async_remove_panel_if_unused(hass, entry)
    shutdown = hass.data.get(SHUTDOWN_KEY, {}).pop(entry.entry_id, None) or {}
    if not shutdown:
        # Not loaded before the deletion: a value of ours may still be active.
        stored = await virtual_store(hass, entry.entry_id).async_load() or {}
        active = stored.get("active")
        kept = None
        if active and "kept" in active:
            active, kept = None, {"target": active["target"], "value": active["kept"]}
        if active := active or next(iter(stored.get("owed", [])), None):
            state = hass.states.get(active["target"])
            shutdown = {**active, "active": True, "last_written": state.state if state else None}
        elif kept:
            shutdown = {"active": False, "kept": kept}
    await virtual_store(hass, entry.entry_id).async_remove()
    registry = ir.async_get(hass)
    for domain, issue_id in list(registry.issues):
        if domain == DOMAIN and entry.entry_id in issue_id:
            ir.async_delete_issue(hass, DOMAIN, issue_id)
    persistent_notification.async_dismiss(hass, f"{DOMAIN}_disabled_{entry.entry_id}")
    store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
    data = await store.async_load() or {}
    baseline = data.get("baseline")
    name: str | None = None
    if baseline:
        # Entry id + seconds: two removals never share a file name.
        stamp = dt_util.now().strftime("%Y-%m-%d_%H%M%S")
        name = f"heat_curve_advisor_backup_{stamp}_{entry.entry_id[:8]}.json"
        path = hass.config.path(name)
        content = json.dumps(
            {"title": entry.title, "saved": baseline.get("ts"), **baseline},
            indent=2,
            ensure_ascii=False,
        )

        def _write() -> None:
            with open(path, "x", encoding="utf-8") as file:
                file.write(content)

        try:
            await hass.async_add_executor_job(_write)
        except OSError as err:
            _LOGGER.warning("Could not save the original settings to %s: %s", path, err)
            name = None
    if baseline or shutdown.get("active") or shutdown.get("kept"):
        message, title = _removal_message(hass, entry, baseline, name, shutdown)
        persistent_notification.async_create(
            hass, message, title=title, notification_id=f"{DOMAIN}_removed_{entry.entry_id}"
        )
    if baseline and name is None:
        # Export failed: keep the internal copy (it is also in every HA backup).
        return
    await store.async_remove()
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.history").async_remove()
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}.costs").async_remove()


def _controller_text(shutdown: dict[str, Any], de: bool) -> str:
    """What happened to the value written by automatic mode."""
    target = shutdown.get("target")
    if not shutdown.get("active"):
        changed = (
            "An deiner Heizung wurde dabei nichts geändert."
            if de
            else "Nothing was changed on your heating."
        )
        if kept := shutdown.get("kept"):
            changed += (
                f" Achtung: In `{kept['target']}` steht noch die letzte virtuelle "
                f"Raumtemperatur ({kept['value']}) – bitte am Regler zurücksetzen."
                if de
                else f" Attention: `{kept['target']}` still holds the last virtual room "
                f"temperature ({kept['value']}) – please reset it on your controller."
            )
    elif shutdown.get("stop_written") is not None:
        changed = (
            f"Die Automatik war noch eingeschaltet. Deshalb wurde beim Entfernen einmalig "
            f"der eingestellte Wert beim Stoppen ({shutdown['stop_written']}) in `{target}` "
            "geschrieben. Sonst wurde nichts geändert."
            if de
            else "Automatic mode was still on, so the configured stop value "
            f"({shutdown['stop_written']}) was written once to `{target}`. "
            "Nothing else was changed."
        )
    elif shutdown.get("stop_value") is not None:
        changed = (
            f"Achtung: Der eingestellte Wert beim Stoppen ({shutdown['stop_value']}) konnte "
            f"nicht in `{target}` geschrieben werden. Dort gilt weiter der letzte Wert "
            f"({shutdown.get('last_written')}) – bitte am Regler prüfen. "
            "Sonst wurde nichts geändert."
            if de
            else f"Attention: the configured stop value ({shutdown['stop_value']}) could not be "
            f"written to `{target}`. The last value ({shutdown.get('last_written')}) is still "
            "active there – please check your controller. Nothing else was changed."
        )
    else:
        changed = (
            f"Die Automatik war noch eingeschaltet. `{target}` behält den zuletzt "
            f"geschriebenen Wert ({shutdown.get('last_written')}) – bitte am Regler prüfen. "
            "Sonst wurde nichts geändert."
            if de
            else f"Automatic mode was still on. `{target}` keeps the last written value "
            f"({shutdown.get('last_written')}) – please check your controller. "
            "Nothing else was changed."
        )
    return changed


def _removal_message(
    hass: HomeAssistant,
    entry: ConfigEntry,
    baseline: dict[str, Any] | None,
    name: str | None,
    shutdown: dict[str, Any],
) -> tuple[str, str]:
    """Text of the removal notification (German or English)."""
    de = hass.config.language == "de"
    names = PARAM_NAMES["de" if de else "en"]
    curve = [
        f"- {names.get(k, k)}: {v}"
        for k, v in sorted((baseline or {}).get("curve_params", {}).items())
    ]
    count = len((baseline or {}).get("entities", {}))
    changed = _controller_text(shutdown, de)
    if de:
        head = f"Der Heizkurven-Assistent „{entry.title}“ wurde entfernt. {changed}"
        intro = "Deine Heizkurve vor der Installation:"
        if name:
            tail = (
                f"Alle {count} gesicherten Einstellungen stehen in der Datei `{name}` "
                "im Konfigurationsordner. Bei Bedarf am Regler zurückstellen."
            )
        else:
            tail = (
                "Die Datei mit allen Einstellungen konnte nicht gespeichert werden. "
                "Die interne Sicherung bleibt erhalten und ist in jeder HA-Sicherung enthalten."
            )
        title = "Heizkurven-Assistent entfernt"
    else:
        head = f'Heat Curve Advisor "{entry.title}" was removed. {changed}'
        intro = "Your heating curve before installation:"
        if name:
            tail = (
                f"All {count} saved settings are in the file `{name}` in the configuration "
                "folder. Set them back on your controller if needed."
            )
        else:
            tail = (
                "The file with all settings could not be saved. The internal copy is kept "
                "and is part of every Home Assistant backup."
            )
        title = "Heat Curve Advisor removed"
    if not baseline:
        return head, title
    return chr(10).join([head, "", intro, *(curve or ["-"]), "", tail]), title
