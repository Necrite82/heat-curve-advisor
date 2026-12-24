"""Turn room behaviour into a heating curve recommendation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math

from .curves import T_COLD, T_WARM, CurveModel
from .rooms import MAX_EXTRAPOLATION, RoomResult

# A room deviation smaller than this (K) is "fine".
TOLERANCE = 0.3
# Rooms counting as "too cold" for the single-room check.
SHORT_LIMIT = -0.5
# Distribution check: rooms this far below / above their target (K).
DIST_LIMIT = 0.5
# Rough rule: 1 K higher flow temperature costs about this share of energy.
DEFAULT_COST_PER_K = 0.025
# Days to wait after a curve change before recommending again.
WAIT_DAYS = {"radiators": 2, "underfloor": 5, "mixed": 4, "fan_coils": 1}
# Below this outdoor span of the data only a parallel shift can be judged.
MIN_SPAN_FOR_SLOPE = 5.0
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
    return sum(r.error(t_out) * r.config.weight for r in results) / total_w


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

    # Evaluate rooms only where data exists (plus a little extrapolation).
    x_min = min(r.x_min for r in relevant)
    x_max = max(r.x_max for r in relevant)
    t_warm = max(x_min - MAX_EXTRAPOLATION, min(T_WARM, x_max + MAX_EXTRAPOLATION))
    t_cold = max(T_COLD, x_min - MAX_EXTRAPOLATION)
    slope_known = x_max - x_min >= MIN_SPAN_FOR_SLOPE and t_cold < t_warm
    if not slope_known:
        # Only the level is known: judge it in the middle of the data, where
        # the slope of a room's fit does not matter.
        weight = sum(r.config.weight for r in relevant)
        t_warm = t_cold = sum((r.x_min + r.x_max) / 2 * r.config.weight for r in relevant) / weight

    rec = _recommend(
        relevant, measured_slope, model, max_flow, cost_per_k, t_warm, t_cold, slope_known
    )
    # Distribution: some rooms too cool, others too warm at the same time.
    errors = {r.config.name: (r.error(t_warm) + r.error(t_cold)) / 2 for r in relevant}
    cool = sorted((n for n, e in errors.items() if e < -DIST_LIMIT), key=lambda n: errors[n])
    warm = sorted((n for n, e in errors.items() if e > DIST_LIMIT), key=lambda n: -errors[n])
    if cool and warm:
        rec.cool_rooms, rec.warm_rooms = cool, warm
        rec.reasons.append("distribution")
    return rec


def _recommend(
    relevant: list[RoomResult],
    measured_slope: float | None,
    model: CurveModel | None,
    max_flow: float | None,
    cost_per_k: float,
    t_warm: float,
    t_cold: float,
    slope_known: bool,
) -> Recommendation:
    """Curve or single-room recommendation for the evaluated range."""
    # One single room too cold while the others are fine -> fix that room.
    short = [r for r in relevant if min(r.error(t_warm), r.error(t_cold)) < SHORT_LIMIT]
    others = [r for r in relevant if r not in short]
    if (
        len(relevant) >= 3
        and len(short) == 1
        and others
        and all(min(r.error(t_warm), r.error(t_cold)) >= -TOLERANCE for r in others)
    ):
        return Recommendation(
            status="room_level", room=short[0].config.name, reasons=["single_room"]
        )

    e_warm = _weighted(relevant, t_warm)
    e_cold = _weighted(relevant, t_cold)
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

    reasons.insert(0, "too_cold" if (e_warm + e_cold) < 0 else "too_warm")
    rec = Recommendation(status="change", kind=kind, reasons=reasons)

    if model is not None:
        new, notes = _best_step(model, d_warm, d_cold, kind == "parallel", max_flow, gain)
        if max_flow is not None:
            free, _ = _best_step(model, d_warm, d_cold, kind == "parallel", None, gain)
            if free != new:
                rec.reasons.append("max_flow")
        if new == model.params:
            # Nothing useful can be set: say why.
            rec.kind = None
            if "max_flow" in rec.reasons:
                rec.status = "flow_limit"
            elif (
                _best_step(model, d_warm, d_cold, kind == "parallel", max_flow, gain, False)[0]
                != model.params
            ):
                rec.status = "param_limit"
            else:
                rec.status = "ok"
                rec.reasons.append("below_step")
        elif "limited" in notes:
            rec.reasons.append("step_limited")
        rec.params_old = {k: model.params[k] for k in new if new[k] != model.params[k]}
        rec.params_new = {k: new[k] for k in rec.params_old}
        # The effective change after rounding and limiting; it names the advice.
        d_warm = model.vl(T_WARM, new) - model.vl(T_WARM)
        d_cold = model.vl(T_COLD, new) - model.vl(T_COLD)
        if rec.status == "change":
            diff = d_cold - d_warm
            rec.kind = "parallel" if abs(diff) < 0.5 else "steeper" if diff > 0 else "flatter"

    rec.d_warm = round(d_warm, 1)
    rec.d_cold = round(d_cold, 1)
    rec.cost_pct = round((d_warm + d_cold) / 2 * cost_per_k * 100, 1)
    return rec


def _best_step(
    model: CurveModel,
    d_warm: float,
    d_cold: float,
    parallel: bool,
    max_flow: float | None,
    gain: float,
    ranges: bool = True,
) -> tuple[dict[str, float], list[str]]:
    """Best settable step towards the wanted flow change (unchanged: there is none).

    A step must not raise the flow above the maximum at any point of the
    curve, must not work against the wanted direction and must clearly bring
    the rooms closer to their targets.
    """
    points = (T_WARM, T_COLD, model.coldest())
    significant = TOLERANCE * gain

    def allowed(new: dict[str, float]) -> bool:
        if max_flow is not None and any(
            model.vl(t, new) > max(max_flow, model.vl(t)) + 1e-6 for t in points
        ):
            return False
        e_warm = model.vl(T_WARM, new) - model.vl(T_WARM)
        e_cold = model.vl(T_COLD, new) - model.vl(T_COLD)
        for want, effect in (
            (d_warm, e_warm),
            (d_cold, e_cold),
            ((d_warm + d_cold) / 2, (e_warm + e_cold) / 2),
        ):
            if abs(want) >= significant and effect * (1 if want > 0 else -1) < -SLACK:
                return False
        before = math.hypot(d_warm, d_cold)
        after = math.hypot(d_warm - e_warm, d_cold - e_cold)
        return (before - after) / math.sqrt(2) / gain >= MIN_GAIN

    new, notes = model.adjust(d_warm, d_cold, parallel, allowed, ranges)
    if parallel and new == model.params:
        # The shift alone does not help (range or maximum flow): use both.
        new, notes = model.adjust(d_warm, d_cold, False, allowed, ranges)
    return new, notes
