"""Building model: heat loss coefficient, heating limit and design heat load."""

from __future__ import annotations

from dataclasses import dataclass

from .data import DayRecord
from .regression import LinearFit, robust_linear_fit
from .sources import FUEL_SOURCES, HEAT_PUMPS, profile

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


def _estimated_heat(d: DayRecord, source: str, fuel_efficiency: float | None) -> float | None:
    """Heating heat from electricity (heat pumps) or fuel (boilers) – an estimate."""
    if source in HEAT_PUMPS and d.elec_heating is not None:
        return d.elec_heating * FALLBACK_COP
    if source in FUEL_SOURCES and d.fuel is not None:
        eff = fuel_efficiency or profile(source).fuel_efficiency or 0.9
        # A fuel meter usually covers hot water as well; take it out if metered.
        return max(0.0, d.fuel * eff - (d.heat_dhw or 0.0))
    return None


def analyse_building(
    days: list[DayRecord], source: str = "air_hp", fuel_efficiency: float | None = None
) -> BuildingResult | None:
    """Fit average heating power (kW) against daily outdoor temperature.

    A heat meter is used directly; otherwise heat pumps estimate the heat
    from electricity and boilers from the fuel (marked as estimated).
    """
    xs: list[float] = []
    ys: list[float] = []
    estimated = False
    for d in days:
        heat = d.heat_heating
        if heat is None:
            heat = _estimated_heat(d, source, fuel_efficiency)
            estimated = estimated or heat is not None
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
