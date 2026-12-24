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


def _fit(heats: list[tuple[DayRecord, float | None]]) -> LinearFit | None:
    """Mean heating power (kW) of the usable days against their outdoor temperature."""
    points = [
        (d.t_out, heat / d.energy_hours)
        for d, heat in heats
        if heat is not None and heat >= MIN_DAY_HEAT_KWH and d.t_out <= MAX_DAY_TEMP
    ]
    if len(points) < 5:
        return None
    fit = robust_linear_fit([p[0] for p in points], [p[1] for p in points])
    return fit if fit is not None and fit.slope < 0 else None


def analyse_building(
    days: list[DayRecord], source: str = "air_hp", fuel_efficiency: float | None = None
) -> BuildingResult | None:
    """Fit average heating power (kW) against daily outdoor temperature.

    A heat meter is used directly; otherwise heat pumps estimate the heat
    from electricity and boilers from the fuel (marked as estimated).
    """
    # Measured heat alone if it is enough; a gap in the meter must not mix in
    # an estimate.
    fit = _fit([(d, d.heat_heating) for d in days])
    estimated = fit is None or _quality(fit) == "poor"
    if estimated:
        heats = [
            d.heat_heating
            if d.heat_heating is not None
            else _estimated_heat(d, source, fuel_efficiency)
            for d in days
        ]
        if all(h == d.heat_heating for h, d in zip(heats, days, strict=True)):
            estimated = False  # nothing to estimate from
        else:
            fit = None
            if source in FUEL_SOURCES and any(d.heat_dhw is not None for d in days):
                # Days without a hot water value would mix in unknown hot
                # water - unless the meter is too new to do without them.
                fit = _fit(
                    [
                        (d, None if d.heat_heating is None and d.heat_dhw is None else h)
                        for d, h in zip(days, heats, strict=True)
                    ]
                )
            if fit is None or _quality(fit) == "poor":
                fit = _fit(list(zip(days, heats, strict=True)))
    if fit is None:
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
