"""Tell real heating curve changes from temporary overrides.

Automations (e.g. "use PV surplus to heat the house") often raise a curve
parameter for a few hours. Such short periods are not a new curve: they must
neither start an observation period nor be used for the curve/room analysis.
A value only counts as a change once it has stayed for `min_stable` (12 h).
Unavailable states are ignored (the previous value continues).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

MIN_STABLE = timedelta(hours=12)


def _hours(start: datetime, end: datetime) -> set[float]:
    out: set[float] = set()
    t = start.replace(minute=0, second=0, microsecond=0)
    while t < end:
        out.add(t.timestamp())
        t += timedelta(hours=1)
    return out


def analyse_param_history(
    changes: Iterable[tuple[datetime, float | None]],
    start: datetime,
    end: datetime,
    min_stable: timedelta = MIN_STABLE,
) -> tuple[list[datetime], set[float]]:
    """Return (times of lasting changes, hour timestamps of temporary values)."""
    points = sorted((t, round(v, 3)) for t, v in changes if v is not None)
    runs: list[list] = []  # [start, end, value]
    for t, v in points:
        t = max(t, start)
        if runs and runs[-1][2] == v:
            continue
        if runs:
            runs[-1][1] = t
        runs.append([t, end, v])
    stable_changes: list[datetime] = []
    temporary: set[float] = set()
    previous: float | None = None
    for run_start, run_end, value in runs:
        if run_end - run_start >= min_stable:
            if previous is not None and value != previous:
                stable_changes.append(run_start)
            previous = value
        elif previous is not None:
            # Short deviation from the lasting value (or a value that has not
            # lasted long enough yet): keep it out of the analysis.
            temporary |= _hours(run_start, run_end)
    return stable_changes, temporary
