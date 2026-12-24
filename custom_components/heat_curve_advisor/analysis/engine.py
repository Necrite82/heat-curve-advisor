"""Run the complete analysis on hourly data."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .building import BuildingResult, analyse_building
from .curve_fit import MeasuredCurve, analyse_curve
from .curves import CurveModel
from .data import (
    MIN_HEATING_FLOW,
    HourRecord,
    aggregate_days,
    drop_outdoor_faults,
    exclusion_reason,
)
from .efficiency import EfficiencyResult, analyse_efficiency
from .recommendation import WAIT_DAYS, Recommendation, recommend
from .rooms import (
    MIN_LEVEL_HOURS,
    ROOM_MARGIN,
    RoomConfig,
    RoomResult,
    analyse_rooms,
    bottleneck,
    sunny_days,
)
from .sources import profile

# Hours of data needed after a curve change before recommending again.
MIN_HOURS_AFTER_CHANGE = 72
# Measured points handed to the frontend chart (evenly thinned out).
MAX_CHART_POINTS = 400


@dataclass
class AnalysisConfig:
    """Settings of one installation / heating circuit."""

    rooms: list[RoomConfig]
    emitter: str = "radiators"
    max_flow: float | None = None
    model: CurveModel | None = None
    night_start: int = 23
    night_end: int = 6
    max_valid_room: float = 24.0
    cost_per_k: float | None = None  # None: rule of thumb of the heat source
    heat_source: str = "air_hp"
    fuel_efficiency: float | None = None  # None: rule of thumb of the heat source
    # The curve is currently set differently from `model` (the last lasting
    # values): just changed, or a temporary override.
    pending_change: bool = False


@dataclass
class AnalysisResult:
    """Everything the integration exposes."""

    building: BuildingResult | None
    curve: MeasuredCurve | None
    rooms: list[RoomResult]
    bottleneck: RoomResult | None
    recommendation: Recommendation
    hours_total: int
    hours_used_from: datetime | None
    notes: list[str] = field(default_factory=list)
    # (outdoor, flow target) of usable heating hours, for the chart
    points: list[tuple[float, float]] = field(default_factory=list)
    # the same for the hours before the current data window (for comparison)
    points_before: list[tuple[float, float]] = field(default_factory=list)
    # usable hours since the start of the current data window / needed
    progress_hours: int = 0
    progress_needed: int = MIN_HOURS_AFTER_CHANGE
    # settling period after a curve change (no data counted during it)
    settle_start: datetime | None = None
    settle_until: datetime | None = None
    efficiency: EfficiencyResult | None = None
    # What still blocks a recommendation although hours are collected:
    # "curve" (flow data), "rooms" (night hours per room), "no_rooms" (no room
    # can ever be judged: all have extra heat, weight 0 or implausible values).
    blocker: str | None = None
    night_range: tuple[float, float] | None = None  # outdoor range of usable nights
    ignored_rooms: list[str] = field(default_factory=list)
    sunny_days: int = 0  # days recognised as sunny (sun sensor)


def ignored_rooms(hours: list[HourRecord], config: AnalysisConfig, used: set[str]) -> list[str]:
    """Ids of rooms that report values far too warm to be used (e.g. a stove)."""
    out = []
    for room in config.rooms:
        values = [v for h in hours if (v := h.rooms.get(room.room_id)) is not None]
        limit = max(config.max_valid_room, room.target + ROOM_MARGIN)
        too_warm = sum(v > limit for v in values) * 2 > len(values) >= MIN_LEVEL_HOURS
        if room.room_id not in used and too_warm:
            out.append(room.room_id)
    return out


def chart_points(hours: list[HourRecord]) -> list[tuple[float, float]]:
    """Usable heating hours as (outdoor, flow target), at most MAX_CHART_POINTS."""
    pts = [
        (round(h.outdoor, 2), round(h.flow_target, 2))  # type: ignore[arg-type]
        for h in hours
        if not exclusion_reason(h)
        and h.flow_target is not None
        and h.flow_target >= MIN_HEATING_FLOW
    ]
    if len(pts) <= MAX_CHART_POINTS:
        return pts
    step = len(pts) / MAX_CHART_POINTS
    return [pts[int(i * step)] for i in range(MAX_CHART_POINTS)]


def run_analysis(
    hours: list[HourRecord],
    config: AnalysisConfig,
    now: datetime,
    last_change: datetime | None = None,
    data_from: datetime | None = None,
) -> AnalysisResult:
    """Building model on all data; curve and rooms only after the last change.

    Mixing data from before and after a curve change would blur the result,
    so curve and room analysis use only data after `last_change` (plus the
    settling time) when there is enough of it.
    """
    notes: list[str] = []
    drop_outdoor_faults(hours)
    days = aggregate_days(hours)
    building = analyse_building(days, config.heat_source, config.fuel_efficiency)
    efficiency = analyse_efficiency(days, hours, config.heat_source, config.emitter)
    # Own data beats the rule of thumb for the cost of 1 K flow temperature.
    cost_per_k = (
        efficiency.cost_per_k or config.cost_per_k or profile(config.heat_source).cost_per_k
    )

    # Data before `data_from` (set by the user, e.g. old night set-back) is
    # never used for curve and rooms.
    used = [h for h in hours if data_from is None or h.start >= data_from]
    used_from = data_from
    collecting = False
    window_start = data_from
    settle_start = settle_until = None
    if last_change is not None:
        settle = timedelta(days=WAIT_DAYS.get(config.emitter, 3))
        start = last_change + settle
        settle_start, settle_until = last_change, start
        window_start = start if data_from is None else max(start, data_from)
        after = [h for h in used if h.start >= start]
        usable = sum(1 for h in after if not exclusion_reason(h))
        if usable >= MIN_HOURS_AFTER_CHANGE:
            used = after
            used_from = start if data_from is None else max(start, data_from)
        else:
            # Not enough data after the change yet: show the old analysis,
            # but do not recommend anything based on it.
            collecting = True
            notes.append("collecting_after_change")

    curve = analyse_curve(used, config.max_flow)
    rooms = analyse_rooms(
        used,
        config.rooms,
        config.night_start,
        config.night_end,
        config.max_valid_room,
    )
    data_ok = curve is not None and curve.quality != "poor"
    rec = recommend(
        rooms,
        curve.slope if curve else None,
        config.model,
        config.max_flow,
        config.emitter,
        last_change,
        now,
        cost_per_k,
        data_ok,
        collecting,
        curve,
    )
    if config.pending_change and rec.status == "change":
        # Do not stack a second step on a change that is only hours old.
        rec = Recommendation(status="observing", reasons=["pending_change"])
    rec.cost_source = "own" if efficiency.cost_per_k else "rule"
    ignored = ignored_rooms(used, config, {r.config.room_id for r in rooms})
    blocker = None
    if rec.status == "insufficient_data":
        usable_rooms = [
            r
            for r in rooms
            if not r.config.extra_heat and r.config.weight > 0 and r.quality != "poor"
        ]
        blocker = "rooms" if data_ok and not usable_rooms else "curve" if not data_ok else None
        judged = {c.room_id for c in config.rooms if not c.extra_heat and c.weight > 0}
        if blocker == "rooms" and judged <= set(ignored):
            blocker = "no_rooms"
    night_range = (
        (round(min(r.x_min for r in rooms), 1), round(max(r.x_max for r in rooms), 1))
        if rooms
        else None
    )
    window = [h for h in hours if window_start is None or h.start >= window_start]
    progress = sum(1 for h in window if not exclusion_reason(h))
    return AnalysisResult(
        building=building,
        curve=curve,
        rooms=rooms,
        bottleneck=bottleneck(rooms),
        recommendation=rec,
        hours_total=len(hours),
        hours_used_from=used_from,
        notes=notes,
        points=chart_points(used),
        points_before=chart_points(
            [h for h in hours if window_start is not None and h.start < window_start]
        ),
        progress_hours=progress,
        settle_start=settle_start,
        settle_until=settle_until,
        efficiency=efficiency,
        sunny_days=len(sunny_days(used)),
        blocker=blocker,
        ignored_rooms=ignored,
        night_range=night_range,
    )
