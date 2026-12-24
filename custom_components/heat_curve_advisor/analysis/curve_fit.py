"""Measured heating curve: flow target vs. outdoor temperature."""

from __future__ import annotations

from dataclasses import dataclass

from .data import MIN_HEATING_FLOW, HourRecord, exclusion_reason
from .regression import LinearFit, robust_linear_fit

# A flat curve (underfloor heating) with an undamped outdoor sensor scatters as
# much as it rises: a small scatter (K) is then as good as a high r².
MAX_SCATTER = 1.5
# A line flatter than this (K per K) is a constant flow: where it would reach
# the maximum is only noise.
MIN_SLOPE = -0.05


@dataclass(frozen=True)
class MeasuredCurve:
    """Fitted flow target = intercept + slope * outdoor temperature."""

    fit: LinearFit
    quality: str
    t_max_flow: float | None  # outdoor temp at which max flow is reached

    @property
    def slope(self) -> float:
        """Slope in K flow per K outdoor (negative for heating curves)."""
        return self.fit.slope

    def vl(self, t_out: float) -> float:
        """Measured flow target at an outdoor temperature."""
        return self.fit.predict(t_out)


def analyse_curve(hours: list[HourRecord], max_flow: float | None = None) -> MeasuredCurve | None:
    """Fit the flow target of all valid heating hours."""
    xs: list[float] = []
    ys: list[float] = []
    for rec in hours:
        if exclusion_reason(rec) or rec.flow_target is None:
            continue
        if rec.flow_target < MIN_HEATING_FLOW:
            continue
        xs.append(rec.outdoor)  # type: ignore[arg-type]
        ys.append(rec.flow_target)
    if len(xs) < 24:
        return None
    fit = robust_linear_fit(xs, ys)
    if fit is None:
        return None
    span = fit.x_max - fit.x_min
    if fit.n >= 72 and fit.r2 >= 0.8 and span >= 5:
        quality = "good"
    elif fit.n >= 24 and (fit.r2 >= 0.5 or fit.residual_std <= MAX_SCATTER) and span >= 3:
        quality = "fair"
    else:
        quality = "poor"
    t_max = fit.solve_x(max_flow) if max_flow is not None and fit.slope < MIN_SLOPE else None
    return MeasuredCurve(fit=fit, quality=quality, t_max_flow=t_max)
