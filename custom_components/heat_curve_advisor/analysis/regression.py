"""Small, dependency-free linear regression helpers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class LinearFit:
    """Result of y = intercept + slope * x."""

    slope: float
    intercept: float
    r2: float
    n: int
    x_min: float
    x_max: float
    residual_std: float

    def predict(self, x: float) -> float:
        """Return the fitted y for x."""
        return self.intercept + self.slope * x

    def solve_x(self, y: float) -> float | None:
        """Return x where the line reaches y (None for a flat line)."""
        if self.slope == 0:
            return None
        return (y - self.intercept) / self.slope


def linear_fit(
    xs: Sequence[float],
    ys: Sequence[float],
    weights: Sequence[float] | None = None,
) -> LinearFit | None:
    """Weighted least squares fit. Returns None if not computable."""
    n = len(xs)
    if n != len(ys) or n < 2:
        return None
    w = list(weights) if weights is not None else [1.0] * n
    sw = sum(w)
    if sw <= 0:
        return None
    mx = sum(wi * x for wi, x in zip(w, xs, strict=False)) / sw
    my = sum(wi * y for wi, y in zip(w, ys, strict=False)) / sw
    sxx = sum(wi * (x - mx) ** 2 for wi, x in zip(w, xs, strict=False))
    if sxx <= 1e-12:
        return None
    sxy = sum(wi * (x - mx) * (y - my) for wi, x, y in zip(w, xs, ys, strict=False))
    slope = sxy / sxx
    intercept = my - slope * mx
    ss_res = sum(
        wi * (y - (intercept + slope * x)) ** 2 for wi, x, y in zip(w, xs, ys, strict=False)
    )
    ss_tot = sum(wi * (y - my) ** 2 for wi, y in zip(w, ys, strict=False))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 1.0
    resid_std = math.sqrt(ss_res / sw)
    return LinearFit(
        slope=slope,
        intercept=intercept,
        r2=max(0.0, min(1.0, r2)),
        n=n,
        x_min=min(xs),
        x_max=max(xs),
        residual_std=resid_std,
    )


def robust_linear_fit(
    xs: Sequence[float],
    ys: Sequence[float],
    weights: Sequence[float] | None = None,
    sigma: float = 2.5,
    rounds: int = 3,
) -> LinearFit | None:
    """Fit, drop points further than `sigma` residual std-devs away, refit."""
    idx = list(range(len(xs)))
    fit = None
    for _ in range(rounds):
        fit = linear_fit(
            [xs[i] for i in idx],
            [ys[i] for i in idx],
            [weights[i] for i in idx] if weights is not None else None,
        )
        if fit is None or fit.residual_std <= 1e-9:
            return fit
        limit = sigma * fit.residual_std
        keep = [i for i in idx if abs(ys[i] - fit.predict(xs[i])) <= limit]
        if len(keep) == len(idx) or len(keep) < 2:
            return fit
        idx = keep
    return fit
