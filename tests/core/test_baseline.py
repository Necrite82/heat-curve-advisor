"""Tests for the baseline snapshot and restore plan."""

from analysis.baseline import capture, merge_missing, plan_restore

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
    assert snap["select.mode"]["options"] == ["auto", "heat", "off"]


def test_merge_never_overwrites():
    base = {"number.design": {"state": "55"}}
    snap = {"number.design": {"state": "60"}, "number.offset": {"state": "1"}}
    merged = merge_missing(base, snap)
    assert merged["number.design"]["state"] == "55"
    assert merged["number.offset"]["state"] == "1"


def test_plan_restore():
    base = {
        "number.design": {"state": "55"},
        "number.offset": {"state": "1"},
        "number.maxflow": {"state": "60"},
        "select.mode": {"state": "auto"},
        "select.gone": {"state": "x"},
        "number.limit": {"state": "95"},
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
