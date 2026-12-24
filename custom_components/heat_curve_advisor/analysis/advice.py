"""Advice shown as repair issues: plain findings, never actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .recommendation import MIN_SPAN_FOR_SLOPE

if TYPE_CHECKING:
    from .engine import AnalysisResult

# A room this much below its target at frost is worth a hint (K).
ROOM_COLD_LIMIT = -1.0
# The curve is "higher than needed" from this saving on (%).
MIN_SAVING_PCT = 1.0
# Condensing / district heating: at least this share of heating hours should
# have a return below the limit.
RETURN_SHARE_MIN = 0.5


@dataclass(frozen=True)
class Advice:
    """One finding: `key` is the translation key, `ident` makes it unique."""

    key: str
    ident: str = ""
    placeholders: dict[str, str] = field(default_factory=dict)


def _num(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}"


def build_advice(result: AnalysisResult, t_design: float = -10.0) -> list[Advice]:
    """Findings from a finished analysis (empty when data is not good enough)."""
    out: list[Advice] = []
    curve = result.curve
    rec = result.recommendation
    # Right after a change curve and rooms still show the time before it.
    current = rec.status != "observing"
    if (
        current
        and curve is not None
        and curve.quality != "poor"
        and curve.t_max_flow is not None
        and curve.t_max_flow > t_design
    ):
        out.append(
            Advice(
                "max_flow_reached",
                placeholders={"t": _num(curve.t_max_flow), "t_design": _num(t_design, 0)},
            )
        )
    if current and rec.status != "insufficient_data":
        for room in result.rooms:
            cfg = room.config
            # Frost judgements need a measured slope, not just a mean value.
            if cfg.extra_heat or cfg.weight <= 0 or room.quality not in ("good", "fair"):
                continue
            if room.quality == "good" and room.x_max - room.x_min >= MIN_SPAN_FOR_SLOPE:
                t = room.cold_point(t_design)
            else:  # the slope is not certain enough to look any further
                t = (room.x_min + room.x_max) / 2
            err = room.error(t)
            if err <= ROOM_COLD_LIMIT:
                out.append(
                    Advice(
                        "room_cold",
                        ident=cfg.room_id,
                        placeholders={
                            "room": cfg.name,
                            "t": _num(t, 0),
                            "deviation": _num(-err),
                        },
                    )
                )
    eff = result.efficiency
    if eff is not None and eff.spread is not None and eff.spread_low is not None:
        band = (
            f"{_num(eff.spread_low, 0)}–{_num(eff.spread_high, 0)}"
            if eff.spread_high is not None
            else f"≥ {_num(eff.spread_low, 0)}"
        )
        if eff.spread < eff.spread_low:
            out.append(
                Advice("spread_low", placeholders={"spread": _num(eff.spread), "band": band})
            )
        elif eff.spread_high is not None and eff.spread > eff.spread_high:
            out.append(
                Advice("spread_high", placeholders={"spread": _num(eff.spread), "band": band})
            )
    if (
        eff is not None
        and eff.return_limit is not None
        and eff.below_limit_share is not None
        and eff.below_limit_share < RETURN_SHARE_MIN
    ):
        out.append(
            Advice(
                "condensing_return_high" if eff.source == "condensing" else "district_return_high",
                placeholders={
                    "median": _num(eff.return_median or 0.0),
                    "limit": _num(eff.return_limit, 0),
                    "share": _num((1 - eff.below_limit_share) * 100, 0),
                },
            )
        )
    if (
        rec.status == "change"
        and rec.reasons
        and rec.reasons[0] == "too_warm"
        and -rec.cost_pct >= MIN_SAVING_PCT
    ):
        out.append(Advice("curve_too_high", placeholders={"saving": _num(-rec.cost_pct)}))
    return out
