"""Building model: heat loss coefficient, heating limit and design heat load."""

from __future__ import annotations

from dataclasses import dataclass

from .data import DayRecord
from .regression import LinearFit, robust_linear_fit

# Days warmer than this are ignored (little or no space heating).
MAX_DAY_TEMP = 15.0
# Days with less heating energy are ignored (heating off / summer).
MIN_DAY_HEAT_KWH = 2.0
# Fallback COP when only electrical energy is available (marked as estimate).
FALLBACK_COP = 3.0


@dataclass(frozen=True)
class BuildingResult:
    """Result of the daily heat vs. outdoor temperature regression."""

    heat_loss_kw_per_k: float
    heating_limit: float
    fit: LinearFit
    estimated: bool
    quality: str  # "good" | "fair" | "poor"

    def heat_load(self, t_out: float) -> float:
        """Heat load in kW at a given outdoor temperature."""
        return max(0.0, self.fit.predict(t_out))


def _quality(fit: LinearFit) -> str:
    span = fit.x_max - fit.x_min
    if fit.n >= 14 and fit.r2 >= 0.7 and span >= 5:
        return "good"
    if fit.n >= 7 and fit.r2 >= 0.5 and span >= 3:
        return "fair"
    return "poor"


def analyse_building(days: list[DayRecord]) -> BuildingResult | None:
    """Fit average heating power (kW) against daily outdoor temperature."""
    xs: list[float] = []
    ys: list[float] = []
    estimated = False
    for d in days:
        heat = d.heat_heating
        if heat is None and d.elec_heating is not None:
            heat = d.elec_heating * FALLBACK_COP
            estimated = True
        if heat is None or heat < MIN_DAY_HEAT_KWH or d.t_out > MAX_DAY_TEMP:
            continue
        xs.append(d.t_out)
        ys.append(heat / d.energy_hours)  # mean power in kW
    if len(xs) < 5:
        return None
    fit = robust_linear_fit(xs, ys)
    if fit is None or fit.slope >= 0:
        return None
    limit = fit.solve_x(0.0)
    if limit is None:
        return None
    return BuildingResult(
        heat_loss_kw_per_k=-fit.slope,
        heating_limit=limit,
        fit=fit,
        estimated=estimated,
        # An estimate from electrical energy is downgraded one level.
        quality={"good": "fair", "fair": "poor"}.get(_quality(fit), "poor")
        if estimated
        else _quality(fit),
    )
