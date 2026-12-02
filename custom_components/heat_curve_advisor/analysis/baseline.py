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


def _same(a: str, b: str) -> bool:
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
        if _same(str(state), target):
            continue
        if domain in ("number", "input_number"):
            try:
                value = float(target)
            except ValueError:
                skipped[entity_id] = "invalid"
                continue
            low, high = attrs.get("min"), attrs.get("max")
            if (low is not None and value < low) or (high is not None and value > high):
                skipped[entity_id] = "out_of_range"
                continue
            actions.append(
                RestoreAction(entity_id, domain, "set_value", {"value": value}, str(state), target)
            )
        else:
            if target not in attrs.get("options", []):
                skipped[entity_id] = "option_missing"
                continue
            actions.append(
                RestoreAction(
                    entity_id, domain, "select_option", {"option": target}, str(state), target
                )
            )
    return actions, skipped
