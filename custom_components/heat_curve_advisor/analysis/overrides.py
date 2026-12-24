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


def merge_history(
    stored: dict[str, float], fresh: dict[float, float], start: datetime, settled: datetime
) -> tuple[dict[float, float], dict[str, float]]:
    """Add hours known from earlier to those found now: (all, to be stored).

    Home Assistant keeps states for 10 days by default, but statistics for
    ever. Hours before `settled` cannot change any more and are remembered, so
    a boost or a hot water hour stays known for the whole analysis period.
    """
    merged = dict(fresh)
    for key, value in stored.items():
        ts = float(key)
        if ts >= start.timestamp():
            merged[ts] = max(value, merged.get(ts, 0.0))
    keep = {str(ts): round(v, 3) for ts, v in merged.items() if ts < settled.timestamp()}
    return merged, dict(sorted(keep.items()))


# Points remembered per parameter (a very busy automation must not grow it).
MAX_POINTS = 2000


def merge_points(
    stored: dict[str, float], fresh: list[tuple[datetime, float]], start: datetime
) -> tuple[list[tuple[datetime, float]], dict[str, float]]:
    """Value changes known from earlier plus those found now: (all, to be stored).

    A value that has not changed for 10 days is no longer in the state history,
    so the next change would show no "before" and go unnoticed.
    """
    first = fresh[0][0].timestamp() if fresh else float("inf")
    points = {float(ts): value for ts, value in stored.items() if float(ts) < first}
    points.update((ts.timestamp(), value) for ts, value in fresh)
    out: list[tuple[float, float]] = []
    for ts, value in sorted(points.items()):
        if ts <= start.timestamp():
            out = []  # only the value valid at the start matters
        if not out or out[-1][1] != value:
            out.append((ts, value))
    out = out[-MAX_POINTS:]
    return (
        [(datetime.fromtimestamp(ts, start.tzinfo), value) for ts, value in out],
        {str(ts): value for ts, value in out},
    )


def lasting_value(
    changes: Iterable[tuple[datetime, float | None]],
    start: datetime,
    end: datetime,
    min_stable: timedelta = MIN_STABLE,
) -> float | None:
    """The most recent value that lasted at least `min_stable` (None: no such value).

    Recommendations are based on it: the collected data belongs to this value,
    not to one that was set an hour ago.
    """
    last: float | None = None
    runs = _runs(changes, start, end)
    for i, (_, _, value) in enumerate(runs):
        if _stable(runs, i, min_stable):
            last = value
    return last


def _stable(runs: list[list], index: int, min_stable: timedelta) -> bool:
    """The value lasted long enough, or is the usual one around short boosts.

    With a boost in the morning and one in the evening the normal value never
    lasts 12 h in one piece, but it applies most of the time.
    """
    run_start, run_end, value = runs[index]
    if run_end - run_start >= min_stable:
        return True
    low, high = run_start - 3 * min_stable, run_end + 3 * min_stable
    same = total = timedelta()
    for start, end, other in runs:
        length = min(end, high) - max(start, low)
        if length > timedelta():
            total += length
            if other == value:
                same += length
    return same >= min_stable and same > total * 0.6


def _runs(
    changes: Iterable[tuple[datetime, float | None]], start: datetime, end: datetime
) -> list[list]:
    """Periods of one value: [start, end, value]."""
    points = sorted((t, round(v, 3)) for t, v in changes if v is not None)
    runs: list[list] = []
    for t, v in points:
        t = max(t, start)
        if runs and runs[-1][2] == v:
            continue
        if runs:
            runs[-1][1] = t
        runs.append([t, end, v])
    return runs


def analyse_param_history(
    changes: Iterable[tuple[datetime, float | None]],
    start: datetime,
    end: datetime,
    min_stable: timedelta = MIN_STABLE,
) -> tuple[list[datetime], set[float]]:
    """Return (times of lasting changes, hour timestamps of temporary values)."""
    stable_changes: list[datetime] = []
    temporary: set[float] = set()
    previous: float | None = None
    runs = _runs(changes, start, end)
    for i, (run_start, run_end, value) in enumerate(runs):
        if _stable(runs, i, min_stable):
            if previous is not None and value != previous:
                stable_changes.append(run_start)
            previous = value
        elif previous is not None and value != previous:
            # Short deviation from the lasting value (or a value that has not
            # lasted long enough yet): keep it out of the analysis.
            temporary |= _hours(run_start, run_end)
    return stable_changes, temporary
