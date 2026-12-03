"""Tests for the baseline snapshot and restore plan."""

import pytest

from analysis.baseline import (
    capture,
    convert_temperature,
    merge_missing,
    plan_restore,
    still_as_previewed,
)

NUM = {"min": 20, "max": 90, "step": 1, "unit_of_measurement": "°C"}
SEL = {"options": ["auto", "heat", "off"]}


def test_capture_skips_unusable_and_other_domains():
    snap = capture(
        {
            "number.design": ("55", NUM),
            "number.offset": ("unavailable", NUM),
            "select.mode": ("auto", SEL),
            "sensor.flow": ("45", {}),
            "switch.heating": ("on", {}),
        }
    )
    assert set(snap) == {"number.design", "select.mode"}
    assert snap["number.design"]["max"] == 90
    assert snap["number.design"]["unit_of_measurement"] == "°C"
    assert snap["select.mode"]["options"] == ["auto", "heat", "off"]


def test_merge_never_overwrites():
    base = {"number.design": {"state": "55"}}
    snap = {"number.design": {"state": "60"}, "number.offset": {"state": "1"}}
    merged = merge_missing(base, snap)
    assert merged["number.design"]["state"] == "55"
    assert merged["number.offset"]["state"] == "1"


def test_plan_restore():
    c = {"unit_of_measurement": "°C"}
    base = {
        "number.design": {"state": "55", **c},
        "number.offset": {"state": "1", **c},
        "number.maxflow": {"state": "60", **c},
        "select.mode": {"state": "auto"},
        "select.gone": {"state": "x"},
        "number.limit": {"state": "95", **c},
    }
    current = {
        "number.design": ("58.0", NUM),
        "number.offset": ("1.0", NUM),
        "number.maxflow": ("unavailable", NUM),
        "select.mode": ("heat", SEL),
        "number.limit": ("80", NUM),
    }
    actions, skipped = plan_restore(base, current)
    by_id = {a.entity_id: a for a in actions}
    assert by_id["number.design"].data == {"value": 55.0}
    assert by_id["select.mode"].service == "select_option"
    assert "number.offset" not in by_id  # unchanged (1 == 1.0)
    assert skipped == {
        "number.maxflow": "unavailable",
        "select.gone": "missing",
        "number.limit": "out_of_range",
    }


def test_restore_converts_temperature_units():
    """A value saved in °C must never be written as °F (review finding)."""
    base = {"number.design": {"state": "55", "unit_of_measurement": "°C"}}
    current = {"number.design": ("120", {"min": 80, "max": 200, "unit_of_measurement": "°F"})}
    actions, skipped = plan_restore(base, current)
    assert skipped == {}
    assert actions[0].data["value"] == pytest.approx(131.0)


def test_restore_skips_unknown_unit_change():
    base = {"number.power": {"state": "3", "unit_of_measurement": "kW"}}
    current = {"number.power": ("2000", {"unit_of_measurement": "W"})}
    actions, skipped = plan_restore(base, current)
    assert actions == []
    assert skipped == {"number.power": "unit_changed"}


def test_convert_temperature():
    assert convert_temperature(100, "°C", "°F") == pytest.approx(212)
    assert convert_temperature(273.15, "K", "°C") == pytest.approx(0)


def test_restore_only_what_was_previewed():
    """A value that changed after the preview is not written (review finding)."""
    base = {"number.design": {"state": "55", "unit_of_measurement": "°C"}}
    preview_state = {"number.design": ("58", NUM)}
    actions, _ = plan_restore(base, preview_state)
    keep, skipped = still_as_previewed(actions, {"number.design": ("60", NUM)})
    assert keep == []
    assert skipped == {"number.design": "changed_since_preview"}
    keep, skipped = still_as_previewed(actions, {"number.design": ("58.0", NUM)})
    assert len(keep) == 1 and skipped == {}
