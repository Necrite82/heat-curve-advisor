"""Run the complete analysis on hourly data."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .building import BuildingResult, analyse_building
from .curve_fit import MeasuredCurve, analyse_curve
from .curves import CurveModel
from .data import HourRecord, aggregate_days
from .recommendation import WAIT_DAYS, Recommendation, recommend
from .rooms import RoomConfig, RoomResult, analyse_rooms, bottleneck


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
    cost_per_k: float = 0.025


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


def run_analysis(
    hours: list[HourRecord],
    config: AnalysisConfig,
    now: datetime,
    last_change: datetime | None = None,
) -> AnalysisResult:
    """Building model on all data; curve and rooms only after the last change.

    Mixing data from before and after a curve change would blur the result,
    so curve and room analysis use only data after `last_change` (plus the
    settling time) when there is enough of it.
    """
    notes: list[str] = []
    building = analyse_building(aggregate_days(hours))

    used = hours
    used_from = None
    if last_change is not None:
        settle = timedelta(days=WAIT_DAYS.get(config.emitter, 3))
        after = [h for h in hours if h.start >= last_change + settle]
        if len(after) >= 72:
            used = after
            used_from = last_change + settle
        else:
            notes.append("mixed_before_after_change")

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
        config.cost_per_k,
        data_ok,
    )
    return AnalysisResult(
        building=building,
        curve=curve,
        rooms=rooms,
        bottleneck=bottleneck(rooms),
        recommendation=rec,
        hours_total=len(hours),
        hours_used_from=used_from,
        notes=notes,
    )
