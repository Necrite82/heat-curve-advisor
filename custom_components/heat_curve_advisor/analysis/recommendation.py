"""Turn room behaviour into a heating curve recommendation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial
import math

from .curve_fit import MeasuredCurve
from .curves import T_COLD, T_WARM, CurveModel
from .rooms import RoomResult

# A room deviation smaller than this (K) is "fine".
TOLERANCE = 0.3
# Rooms counting as "too cold" for the single-room check.
SHORT_LIMIT = -0.5
# Distribution check: rooms this far below / above their target (K).
DIST_LIMIT = 0.5
# Rough rule: 1 K higher flow temperature costs about this share of energy.
DEFAULT_COST_PER_K = 0.025
# Without a curve model: largest flow change recommended in one step (K).
MAX_STEP_FREE = 3.0
# The set curve differs this much (K) from the measured flow: something is wrong.
MISMATCH = 4.0
# Lowering the curve stops when the coldest room is this far below target (K);
# valves can throttle warm rooms, but not warm up cold ones.
COLD_MARGIN = 0.2
# Days to wait after a curve change before recommending again.
WAIT_DAYS = {"radiators": 2, "underfloor": 5, "mixed": 4, "fan_coils": 1}
# Below this outdoor span of the data only a parallel shift can be judged.
MIN_SPAN_FOR_SLOPE = 8.0
# A change must bring the rooms at least this much (K) closer to their targets;
# otherwise the advice would go back and forth between two neighbouring steps.
MIN_GAIN = 0.1
# Rounding may move the flow this far (K) against the wanted direction.
SLACK = 0.25

STATUSES = (
    "ok",
    "change",
    "room_level",
    "flow_limit",  # rooms too cold, but the flow may not get hotter
    "param_limit",  # the parameters are at the end of the controller's range
    "observing",
    "insufficient_data",
)


@dataclass
class Recommendation:
    """What to do with the heating curve, and why."""

    status: str  # see STATUSES
    kind: str | None = None  # parallel | steeper | flatter
    d_warm: float = 0.0  # wanted flow change at T_WARM (K)
    d_cold: float = 0.0  # wanted flow change at T_COLD (K)
    params_old: dict[str, float] = field(default_factory=dict)
    params_new: dict[str, float] = field(default_factory=dict)
    cost_pct: float = 0.0
    room: str | None = None  # for room_level
    # Rooms clearly too cool / too warm while others are the opposite:
    # a matter of valves and thermostatic heads, not of the curve.
    cool_rooms: list[str] = field(default_factory=list)
    warm_rooms: list[str] = field(default_factory=list)
    cost_source: str = "rule"  # rule (2.5 %/K) | own (from the user's COP data)
    reasons: list[str] = field(default_factory=list)


def _weighted(results: list[RoomResult], t_out: float) -> float:
    total_w = sum(r.config.weight for r in results)
    return sum(r.measured_error(t_out) * r.config.weight for r in results) / total_w


def recommend(
    rooms: list[RoomResult],
    measured_slope: float | None,
    model: CurveModel | None,
    max_flow: float | None,
    emitter: str = "radiators",
    last_change: datetime | None = None,
    now: datetime | None = None,
    cost_per_k: float = DEFAULT_COST_PER_K,
    data_ok: bool = True,
    collecting: bool = False,
    measured: MeasuredCurve | None = None,
) -> Recommendation:
    """Compute a recommendation. Never changes anything itself.

    `collecting` means: a curve change happened and there is not yet enough
    data after it - no new recommendation on old data.
    """
    relevant = [
        r for r in rooms if not r.config.extra_heat and r.config.weight > 0 and r.quality != "poor"
    ]
    if not data_ok or not relevant:
        return Recommendation(status="insufficient_data", reasons=["data"])

    if last_change and now:
        wait = timedelta(days=WAIT_DAYS.get(emitter, 3))
        if now - last_change < wait:
            return Recommendation(status="observing", reasons=["recent_change"])
    if collecting:
        return Recommendation(status="observing", reasons=["collecting_after_change"])

    # Judge the rooms only where they were measured: the ends of a fitted line
    # are uncertain enough without extrapolation.
    x_min = min(r.x_min for r in relevant)
    x_max = max(r.x_max for r in relevant)
    t_warm = max(x_min, min(T_WARM, x_max))
    t_cold = x_min
    slope_known = x_max - x_min >= MIN_SPAN_FOR_SLOPE and t_cold < t_warm
    if not slope_known:
        # Only the level is known: judge it in the middle of the data, where
        # the slope of a room's fit does not matter.
        weight = sum(r.config.weight for r in relevant)
        t_warm = t_cold = sum((r.x_min + r.x_max) / 2 * r.config.weight for r in relevant) / weight

    rec = _recommend(
        relevant,
        measured_slope,
        model,
        FlowLimit(model, max_flow, measured),
        cost_per_k,
        t_warm,
        t_cold,
        slope_known,
    )
    if model is not None and measured is not None:
        middle = (measured.fit.x_min + measured.fit.x_max) / 2
        if abs(measured.vl(middle) - model.vl(middle)) > MISMATCH:
            rec.reasons.append("curve_mismatch")
    # Distribution: some rooms too cool, others too warm at the same time.
    errors = {
        r.config.name: (r.measured_error(t_warm) + r.measured_error(t_cold)) / 2 for r in relevant
    }
    cool = sorted((n for n, e in errors.items() if e < -DIST_LIMIT), key=lambda n: errors[n])
    warm = sorted((n for n, e in errors.items() if e > DIST_LIMIT), key=lambda n: -errors[n])
    if cool and warm:
        rec.cool_rooms, rec.warm_rooms = cool, warm
        rec.reasons.append("distribution")
    elif cool and rec.status == "ok":
        # The average fits, but these rooms do not.
        rec.cool_rooms = cool
        rec.reasons.append("cool_rooms")
    return rec


class FlowLimit:
    """Maximum flow temperature, judged by the measured flow where it is known.

    The curve models are approximations, and the set values may be wrong; the
    model only tells how much a step changes the flow.
    """

    def __init__(
        self, model: CurveModel | None, max_flow: float | None, measured: MeasuredCurve | None
    ) -> None:
        self.model, self.max_flow, self.measured = model, max_flow, measured

    def flow(self, t_out: float) -> float | None:
        """Flow temperature with the present curve."""
        if self.measured is None:
            return self.model.vl(t_out) if self.model else None
        if self.model is None:
            return self.measured.vl(t_out)
        fit = self.measured.fit
        near = min(max(t_out, fit.x_min), fit.x_max)
        return self.model.vl(t_out) + self.measured.vl(near) - self.model.vl(near)

    def allows(self, t_out: float, change: float) -> bool:
        """The flow may be raised by `change` at this outdoor temperature."""
        flow = self.flow(t_out)
        if self.max_flow is None or flow is None or change <= 1e-6:
            return True
        return flow + change <= self.max_flow + 1e-6


def _recommend(
    relevant: list[RoomResult],
    measured_slope: float | None,
    model: CurveModel | None,
    limit: FlowLimit,
    cost_per_k: float,
    t_warm: float,
    t_cold: float,
    slope_known: bool,
) -> Recommendation:
    """Curve or single-room recommendation for the evaluated range."""

    def ends(room: RoomResult) -> tuple[float, float]:
        return room.measured_error(t_warm), room.measured_error(t_cold)

    # One single room too cold while the others are fine -> fix that room.
    short = [r for r in relevant if min(ends(r)) < SHORT_LIMIT]
    others = [r for r in relevant if r not in short]
    if (
        len(relevant) >= 3
        and len(short) == 1
        and others
        and all(min(ends(r)) >= -TOLERANCE for r in others)
    ):
        return Recommendation(
            status="room_level", room=short[0].config.name, reasons=["single_room"]
        )

    e_warm = _weighted(relevant, t_warm)
    e_cold = _weighted(relevant, t_cold)
    coldest = [min(r.measured_error(t) for r in relevant) for t in (t_warm, t_cold)]
    # Do not cool the others down because of a few warm rooms.
    capped = tuple(
        min(e, max(0.0, room + COLD_MARGIN))
        for e, room in zip((e_warm, e_cold), coldest, strict=True)
    )
    if (
        e_warm + e_cold > 0
        and max(e_warm, e_cold) >= TOLERANCE > max(capped)
        and min(capped) > -TOLERANCE
    ):
        warm = {r.config.name: sum(ends(r)) / 2 for r in relevant}
        names = sorted((n for n, e in warm.items() if e > DIST_LIMIT), key=lambda n: -warm[n])
        return Recommendation(
            status="room_level",
            room=max(warm, key=lambda n: warm[n]),
            warm_rooms=names,
            reasons=["warm_rooms"],
        )
    mean = ((t_warm, e_warm), (t_cold, e_cold))
    e_warm, e_cold = capped
    if abs(e_warm) < TOLERANCE and abs(e_cold) < TOLERANCE:
        return Recommendation(status="ok", reasons=["comfortable"])

    # Room deviation -> flow deviation: dVL = -dTroom * (1 + |curve slope|).
    gain = 1.0 + (abs(measured_slope) if measured_slope is not None else 1.0)
    d_w = -e_warm * gain
    d_c = -e_cold * gain
    reasons: list[str] = []
    if not slope_known or abs(e_cold - e_warm) < 0.4:
        kind = "parallel"
        d_warm = d_cold = (d_w + d_c) / 2
        if not slope_known:
            reasons.append("outdoor_range_small")
    else:
        kind = "steeper" if d_c > d_w else "flatter"
        # Wanted change is linear in outdoor temperature; carry it from the
        # evaluated range to the model's reference points.
        per_k = (d_c - d_w) / (t_cold - t_warm)
        d_warm = d_w + per_k * (T_WARM - t_warm)
        d_cold = d_w + per_k * (T_COLD - t_warm)
        if t_cold > T_COLD:
            reasons.append("extrapolated")

    # About the rooms as measured, never about the (rounded) advice.
    reasons.insert(0, _main_reason(-e_warm, -e_cold))
    cool = min(e_warm, e_cold) < -TOLERANCE
    rec = Recommendation(status="change", kind=kind, reasons=reasons)

    if model is None:
        # Unknown parameters: only the wanted flow change, in moderate steps.
        largest = max(abs(d_warm), abs(d_cold))
        if largest > MAX_STEP_FREE:
            d_warm, d_cold = (d * MAX_STEP_FREE / largest for d in (d_warm, d_cold))
            rec.reasons.append("step_limited")
        if not (limit.allows(T_WARM, d_warm) and limit.allows(T_COLD, d_cold)):
            rec.reasons.append("max_flow")
            room = [
                max(0.0, limit.max_flow - (limit.flow(t) or 0.0))  # type: ignore[operator]
                for t in (T_WARM, T_COLD)
            ]
            d_warm, d_cold = min(d_warm, room[0]), min(d_cold, room[1])
            if max(abs(d_warm), abs(d_cold)) < 0.5:
                rec.status, rec.kind = "flow_limit", None
                if not cool:
                    _nothing_useful(rec)
                d_warm = d_cold = 0.0
    else:
        no_limit = FlowLimit(model, None, None)
        best = partial(
            _best_step,
            model,
            gain=gain,
            tilt=slope_known,
            coldest=list(zip((t_warm, t_cold), coldest, strict=True)),
            measured=((t_warm, e_warm), (t_cold, e_cold)),
            mean=mean,
        )
        # Too cold (too warm) wherever it was measured: a shift helps in any
        # case, also if the slope cannot be corrected at the same time.
        level = (d_w + d_c) / 2 if kind != "parallel" and e_warm * e_cold > 0 else None

        def step(limit: FlowLimit, ranges: bool = True) -> tuple[dict[str, float], list[str]]:
            wanted = partial(best, d_warm, d_cold, kind == "parallel", limit=limit, ranges=ranges)
            if level is None:
                return wanted()
            # First what really helps where it was measured, then the rest.
            found = wanted(least=MIN_GAIN)
            if found[0] == model.params:
                found = best(level, level, True, limit=limit, ranges=ranges, least=MIN_GAIN)
            return wanted() if found[0] == model.params else found

        new, notes = step(limit=limit)
        if limit.max_flow is not None:
            free, _ = step(limit=no_limit)
            if free != new:
                rec.reasons.append("max_flow")
        if new == model.params:
            # Nothing useful can be set: say why.
            rec.kind = None
            if "max_flow" in rec.reasons and cool:
                rec.status = "flow_limit"
            elif step(limit=limit, ranges=False)[0] != model.params:
                rec.status = "param_limit"
            else:
                _nothing_useful(rec)
        elif "limited" in notes:
            rec.reasons.append("step_limited")
        rec.params_old = {k: model.params[k] for k in new if new[k] != model.params[k]}
        rec.params_new = {k: new[k] for k in rec.params_old}
        # The effective change after rounding and limiting; it names the advice.
        d_warm = model.vl(T_WARM, new) - model.vl(T_WARM)
        d_cold = model.vl(T_COLD, new) - model.vl(T_COLD)
    if rec.status == "change":
        # Named after what is really advised, not after what was wanted.
        diff = d_cold - d_warm
        rec.kind = "parallel" if abs(diff) < 0.5 else "steeper" if diff > 0 else "flatter"
        against = {"too_warm": 1, "too_cold": -1}.get(rec.reasons[0], 0) * (d_warm + d_cold)
        if against > 0.1:
            # Too warm on average, yet a steeper curve costs more (or the other
            # way round): "you can save here" would be wrong for this step.
            rec.reasons[0] = "slope"

    rec.d_warm = round(d_warm, 1)
    rec.d_cold = round(d_cold, 1)
    rec.cost_pct = round((d_warm + d_cold) / 2 * cost_per_k * 100, 1)
    return rec


def _nothing_useful(rec: Recommendation) -> None:
    """No settable change helps; the maximum flow does not leave a room cold."""
    rec.status, rec.kind = "ok", None
    rec.reasons = [r for r in rec.reasons if r != "max_flow"] + ["below_step"]


def _main_reason(need_warm: float, need_cold: float) -> str:
    """What is wrong with the rooms: missing warmth (K) at the two ends."""
    if min(need_warm, need_cold) <= -TOLERANCE and max(need_warm, need_cold) >= TOLERANCE:
        return "mixed"  # too cool at one end, too warm at the other
    return "too_cold" if need_warm + need_cold > 0 else "too_warm"


def _best_step(
    model: CurveModel,
    d_warm: float,
    d_cold: float,
    parallel: bool,
    limit: FlowLimit,
    gain: float,
    ranges: bool = True,
    tilt: bool = True,
    coldest: list[tuple[float, float]] | None = None,
    measured: tuple[tuple[float, float], ...] = (),
    mean: tuple[tuple[float, float], ...] = (),
    least: float = 0.0,
) -> tuple[dict[str, float], list[str]]:
    """Best settable step towards the wanted flow change (unchanged: there is none).

    A step must not raise the flow above the maximum at any point of the
    curve, must not work against the wanted direction and must clearly bring
    the rooms closer to their targets. `tilt`: the slope may change, too.
    `coldest`: deviation of the coldest room at outdoor temperatures; no step
    may make it clearly too cold there. `measured`: mean deviation where the
    rooms were really measured; it must get smaller there, too (by more than
    `least`), not only at the extrapolated reference points. `mean`: the same
    without the consideration for the coldest room; it must not get worse.
    """
    points = (T_WARM, T_COLD, model.coldest())
    significant = TOLERANCE * gain
    # A small deviation at one end must not block a large one at the other.
    largest = max(abs(d_warm), abs(d_cold))

    def allowed(new: dict[str, float]) -> bool:
        if not all(limit.allows(t, model.vl(t, new) - model.vl(t)) for t in points):
            return False
        if model.vl(T_COLD, new) < model.vl(T_WARM, new):
            return False
        for t_out, room in coldest or ():
            change = (model.vl(t_out, new) - model.vl(t_out)) / gain
            if change < -0.1 and room + change < SHORT_LIMIT:
                return False
        e_warm = model.vl(T_WARM, new) - model.vl(T_WARM)
        e_cold = model.vl(T_COLD, new) - model.vl(T_COLD)
        middle = (d_warm + d_cold) / 2
        if d_warm * d_cold < 0 and abs(middle) < 0.3 * largest:
            middle = 0.0  # opposite ends: the mean says little about the need
        for want, effect, floor in (
            (d_warm, e_warm, largest / 2),
            (d_cold, e_cold, largest / 2),
            (middle, (e_warm + e_cold) / 2, 0.0),
        ):
            against = effect * (1 if want > 0 else -1) < -SLACK
            if abs(want) >= max(significant, floor) and against:
                return False
        if mean:
            now = [e for _, e in mean]
            then = [e + (model.vl(t, new) - model.vl(t)) / gain for t, e in mean]
            if math.hypot(*then) > math.hypot(*now) + 0.02:
                return False
        if measured:
            now = [e for _, e in measured]
            then = [e + (model.vl(t, new) - model.vl(t)) / gain for t, e in measured]
            better = (math.hypot(*now) - math.hypot(*then)) / math.sqrt(2)
            # Where one end gets worse, the other must really pay for it.
            hurts = any(
                abs(b) > max(TOLERANCE, abs(a) + 0.02) for a, b in zip(now, then, strict=True)
            )
            if better <= (max(least, MIN_GAIN) if hurts else least):
                return False
        before = math.hypot(d_warm, d_cold)
        after = math.hypot(d_warm - e_warm, d_cold - e_cold)
        return (before - after) / math.sqrt(2) / gain >= MIN_GAIN

    new, notes = model.adjust(d_warm, d_cold, parallel, allowed, ranges)
    if parallel and tilt and new == model.params:
        # The shift alone does not help (range or maximum flow): use both.
        new, notes = model.adjust(d_warm, d_cold, False, allowed, ranges)
    return new, notes
