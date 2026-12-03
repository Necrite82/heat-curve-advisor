"""Baseline ("factory state before installation") of controller settings.

Taken once after installation and never overwritten automatically, so a
user can return to the settings from before using the advisor.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Only settings that can be set back safely and unambiguously.
RESTORABLE_DOMAINS = ("number", "input_number", "select", "input_select")
UNUSABLE_STATES = ("unavailable", "unknown", "", None)
TEMP_UNITS = ("°C", "°F", "K")


def convert_temperature(value: float, from_unit: str, to_unit: str) -> float:
    """Convert between °C, °F and K."""
    celsius = {"°C": value, "°F": (value - 32) * 5 / 9, "K": value - 273.15}[from_unit]
    return {"°C": celsius, "°F": celsius * 9 / 5 + 32, "K": celsius + 273.15}[to_unit]


def _target_value(item: dict, attrs: dict) -> tuple[float | None, str | None]:
    """Saved numeric value expressed in the entity's current unit.

    Returns (value, None) or (None, reason) if it cannot be done safely.
    """
    try:
        value = float(item["state"])
    except (TypeError, ValueError):
        return None, "invalid"
    saved_unit = item.get("unit_of_measurement")
    current_unit = attrs.get("unit_of_measurement")
    if saved_unit == current_unit:
        return value, None
    if saved_unit in TEMP_UNITS and current_unit in TEMP_UNITS:
        return round(convert_temperature(value, saved_unit, current_unit), 2), None
    return None, "unit_changed"


@dataclass(frozen=True)
class RestoreAction:
    """One value to write back."""

    entity_id: str
    domain: str
    service: str
    data: dict[str, Any]
    current: str
    baseline: str


def capture(entities: dict[str, tuple[str | None, dict[str, Any]]]) -> dict[str, dict]:
    """Snapshot of usable entity states: {entity_id: {state, unit, options...}}."""
    out: dict[str, dict] = {}
    for entity_id, (state, attrs) in entities.items():
        domain = entity_id.split(".", 1)[0]
        if domain not in RESTORABLE_DOMAINS or state in UNUSABLE_STATES:
            continue
        item: dict[str, Any] = {"state": state}
        for key in ("unit_of_measurement", "min", "max", "step", "options"):
            if key in attrs:
                item[key] = attrs[key]
        out[entity_id] = item
    return out


def merge_missing(baseline: dict[str, dict], snapshot: dict[str, dict]) -> dict[str, dict]:
    """Add entities that were not available before; never overwrite values."""
    merged = dict(baseline)
    for entity_id, item in snapshot.items():
        merged.setdefault(entity_id, item)
    return merged


def same_value(a: str, b: str) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-6
    except ValueError:
        return a == b


def plan_restore(
    baseline: dict[str, dict],
    current: dict[str, tuple[str | None, dict[str, Any]]],
) -> tuple[list[RestoreAction], dict[str, str]]:
    """Actions needed to go back to the baseline, and skipped entities with reason."""
    actions: list[RestoreAction] = []
    skipped: dict[str, str] = {}
    for entity_id, item in sorted(baseline.items()):
        domain = entity_id.split(".", 1)[0]
        target = str(item["state"])
        if entity_id not in current:
            skipped[entity_id] = "missing"
            continue
        state, attrs = current[entity_id]
        if state in UNUSABLE_STATES:
            skipped[entity_id] = "unavailable"
            continue
        if domain in ("number", "input_number"):
            value, reason = _target_value(item, attrs)
            if value is None:
                skipped[entity_id] = reason or "invalid"
                continue
            if same_value(str(state), str(value)):
                continue
            low, high = attrs.get("min"), attrs.get("max")
            if (low is not None and value < low) or (high is not None and value > high):
                skipped[entity_id] = "out_of_range"
                continue
            actions.append(
                RestoreAction(
                    entity_id, domain, "set_value", {"value": value}, str(state), str(value)
                )
            )
        else:
            if same_value(str(state), target):
                continue
            if target not in attrs.get("options", []):
                skipped[entity_id] = "option_missing"
                continue
            actions.append(
                RestoreAction(
                    entity_id, domain, "select_option", {"option": target}, str(state), target
                )
            )
    return actions, skipped


def still_as_previewed(
    actions: list[RestoreAction],
    current: dict[str, tuple[str | None, dict[str, Any]]],
) -> tuple[list[RestoreAction], dict[str, str]]:
    """Keep only actions whose entity still has the value shown in the preview."""
    keep: list[RestoreAction] = []
    skipped: dict[str, str] = {}
    for action in actions:
        state = current.get(action.entity_id, (None, {}))[0]
        if state is None or not same_value(str(state), action.current):
            skipped[action.entity_id] = "changed_since_preview"
        else:
            keep.append(action)
    return keep, skipped
