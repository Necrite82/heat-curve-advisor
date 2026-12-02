"""Virtual room sensor: robust median of selected rooms."""

from __future__ import annotations

from statistics import median


def virtual_room_temperature(
    values: list[float | None],
    max_valid: float = 24.0,
    min_valid: float = 10.0,
    max_above_median: float = 2.0,
    min_count: int = 2,
) -> float | None:
    """Median of plausible room temperatures, or None.

    Values outside [min_valid, max_valid] are dropped (sensor errors, wood
    stove, sun). Values more than `max_above_median` K above the median of
    the rest are dropped as well.
    """
    vals = [v for v in values if v is not None and min_valid <= v <= max_valid]
    if len(vals) < min_count:
        return None
    m = median(vals)
    vals = [v for v in vals if v - m <= max_above_median]
    if len(vals) < min_count:
        return None
    return round(median(vals), 2)


def clamp_for_writing(value: float, low: float = 15.0, high: float = 26.0) -> float:
    """Safety limits before a value is ever written to a heating controller."""
    return min(high, max(low, value))
