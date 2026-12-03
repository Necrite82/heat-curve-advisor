"""Room analysis at night: how rooms react to outdoor temperature."""

from __future__ import annotations

from dataclasses import dataclass

from .data import HourRecord, exclusion_reason
from .regression import robust_linear_fit

# Room behaviour is not extrapolated further than this beyond the data (K).
MAX_EXTRAPOLATION = 5.0


@dataclass(frozen=True)
class RoomConfig:
    """User settings for one room."""

    room_id: str
    name: str
    target: float = 21.0
    weight: float = 1.0
    extra_heat: bool = False  # e.g. wood stove: never the only reference


@dataclass(frozen=True)
class RoomResult:
    """Night behaviour of one room."""

    config: RoomConfig
    n: int
    mean: float
    slope: float | None  # K room per K outdoor; None if range too small
    intercept: float | None
    quality: str
    x_min: float = 0.0  # outdoor range covered by the data
    x_max: float = 0.0

    def predict(self, t_out: float) -> float:
        """Expected night temperature at an outdoor temperature."""
        if self.slope is None or self.intercept is None:
            return self.mean
        return self.intercept + self.slope * t_out

    def error(self, t_out: float) -> float:
        """Expected deviation from the target (negative = too cold)."""
        return self.predict(t_out) - self.config.target

    def cold_point(self, t_out: float = -10.0) -> float:
        """Coldest outdoor temperature that may be judged from the data.

        Never more than MAX_EXTRAPOLATION K below the coldest measured night.
        """
        return max(t_out, self.x_min - MAX_EXTRAPOLATION)


def is_night(hour: int, start: int, end: int) -> bool:
    """True if `hour` is inside [start, end) wrapping over midnight."""
    if start <= end:
        return start <= hour < end
    return hour >= start or hour < end


def analyse_rooms(
    hours: list[HourRecord],
    rooms: list[RoomConfig],
    night_start: int = 23,
    night_end: int = 6,
    max_valid: float = 24.0,
) -> list[RoomResult]:
    """Fit each room's night temperature against outdoor temperature."""
    results: list[RoomResult] = []
    for room in rooms:
        xs: list[float] = []
        ys: list[float] = []
        for rec in hours:
            if not is_night(rec.local_hour, night_start, night_end):
                continue
            if exclusion_reason(rec):
                continue
            value = rec.rooms.get(room.room_id)
            if value is None or value > max_valid:
                continue
            xs.append(rec.outdoor)  # type: ignore[arg-type]
            ys.append(value)
        if len(xs) < 12:
            continue
        mean = sum(ys) / len(ys)
        span = max(xs) - min(xs)
        fit = robust_linear_fit(xs, ys) if span >= 3 and len(xs) >= 24 else None
        if fit is not None and fit.r2 >= 0.2 and span >= 5 and fit.n >= 48:
            quality = "good"
        elif fit is not None:
            quality = "fair"
        else:
            quality = "poor"
        results.append(
            RoomResult(
                config=room,
                n=len(xs),
                mean=mean,
                slope=fit.slope if fit else None,
                intercept=fit.intercept if fit else None,
                quality=quality,
                x_min=min(xs),
                x_max=max(xs),
            )
        )
    return results


def bottleneck(results: list[RoomResult], t_out: float = -10.0) -> RoomResult | None:
    """Room with the largest expected shortfall when it gets cold.

    Judged at the coldest outdoor temperature the data allows (see
    `cold_point`), the same for all rooms. Rooms with extra heat (wood
    stove ...) or weight 0 are not considered.
    """
    candidates = [r for r in results if not r.config.extra_heat and r.config.weight > 0]
    if not candidates:
        return None
    t = max(r.cold_point(t_out) for r in candidates)
    return min(candidates, key=lambda r: r.error(t))
