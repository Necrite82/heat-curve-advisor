"""Efficiency: seasonal performance (COP) vs. outdoor temperature, spread, cycling.

All values come from data the user already records; nothing is estimated
without saying so. Every function returns None when the data is not enough.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import itertools
from statistics import median

from .data import MIN_HEATING_FLOW, DayRecord, HourRecord, exclusion_reason
from .regression import LinearFit, robust_linear_fit
from .sources import FUEL_SOURCES, HEAT_PUMPS, profile, spread_band

# Daily COP outside this range is a metering problem, not a heat pump.
COP_MIN, COP_MAX = 1.0, 8.0
# Days need at least this much heating heat / electricity to give a COP.
MIN_DAY_HEAT_KWH = 2.0
MIN_DAY_ELEC_KWH = 0.3
# Days warmer than this hardly heat; their COP is dominated by standby.
MAX_DAY_TEMP = 15.0
# Hours count as "heating" for the spread above this heat per hour.
MIN_HOUR_HEAT_KWH = 0.2
# Seasonal efficiency of a boiler (heat / fuel) outside this is a metering issue.
EFF_MIN, EFF_MAX = 0.5, 1.1
# Hours of heating needed before the spread is judged.
MIN_SPREAD_HOURS = 48
# Own cost per K flow temperature is only trusted inside this band.
COST_PER_K_MIN, COST_PER_K_MAX = 0.01, 0.06


@dataclass(frozen=True)
class CopResult:
    """Daily COP against outdoor temperature (heating only)."""

    fit: LinearFit
    quality: str  # good | fair | poor
    points: list[tuple[float, float]]  # (outdoor, COP) per day

    def at(self, t_out: float) -> float:
        """Expected daily COP at an outdoor temperature."""
        return self.fit.predict(t_out)

    @property
    def pct_per_k(self) -> float:
        """Change of the COP per K outdoor temperature, relative to 0 °C (%)."""
        base = self.at(0.0)
        return self.fit.slope / base * 100 if base > 0 else 0.0


@dataclass
class EfficiencyResult:
    """Everything about efficiency; fields stay None without data."""

    cop: CopResult | None = None
    cop_period: float | None = None  # heating, whole period
    cop_dhw: float | None = None  # hot water, whole period
    dhw_share_heat: float | None = None  # share of heat used for hot water (0..1)
    dhw_share_elec: float | None = None
    spread: float | None = None  # median flow - return while heating (K)
    spread_hours: int = 0
    starts_per_day: float | None = None
    runtime_minutes: float | None = None  # mean runtime per start
    cost_per_k: float | None = None  # own: energy share per K flow temperature
    cost_quality: str | None = None
    source: str = "air_hp"
    spread_low: float | None = None  # usual band for this heat source and emitter
    spread_high: float | None = None
    seasonal_efficiency: float | None = None  # boilers: heat / fuel (0..1)
    return_median: float | None = None  # °C while heating
    return_limit: float | None = None  # condensing / district heating
    below_limit_share: float | None = None  # share of heating hours below return_limit
    notes: list[str] = field(default_factory=list)


def _quality(fit: LinearFit, n_good: int, span_good: float) -> str:
    span = fit.x_max - fit.x_min
    if fit.n >= n_good and fit.r2 >= 0.4 and span >= span_good:
        return "good"
    if fit.n >= 7 and span >= 3:
        return "fair"
    return "poor"


def _day_cop(d: DayRecord) -> float | None:
    if d.heat_heating is None or d.elec_heating is None:
        return None
    if d.heat_heating < MIN_DAY_HEAT_KWH or d.elec_heating < MIN_DAY_ELEC_KWH:
        return None
    cop = d.heat_heating / d.elec_heating
    return cop if COP_MIN <= cop <= COP_MAX else None


def analyse_cop(days: list[DayRecord]) -> CopResult | None:
    """Fit the daily heating COP against the daily mean outdoor temperature."""
    pts = [
        (d.t_out, cop) for d in days if d.t_out <= MAX_DAY_TEMP and (cop := _day_cop(d)) is not None
    ]
    if len(pts) < 5:
        return None
    fit = robust_linear_fit([p[0] for p in pts], [p[1] for p in pts])
    if fit is None:
        return None
    return CopResult(
        fit=fit,
        quality=_quality(fit, 14, 5.0),
        points=[(round(x, 2), round(y, 2)) for x, y in pts],
    )


def own_cost_per_k(
    days: list[DayRecord], hours: list[HourRecord], source: str = "air_hp"
) -> tuple[float, str] | None:
    """Energy share per K flow temperature, from the user's own COP data.

    The COP of a heat pump depends on the lift = flow - outdoor temperature
    (Carnot). Fitting the daily COP against the daily lift gives dCOP/dK;
    1 K more flow at the same outdoor temperature is 1 K more lift, so the
    electricity changes by -dCOP/dK / COP. Returns (share, quality) or None.
    Ground source heat pumps use the brine temperature instead of outdoors
    (and need it); other heat sources have no COP.
    """
    if source not in HEAT_PUMPS:
        return None
    flow_by_day: dict = {}
    for h in hours:
        flow = h.flow_actual if h.flow_actual is not None else h.flow_target
        if flow is None or exclusion_reason(h):
            continue
        if h.heat_heating is not None and h.heat_heating < MIN_HOUR_HEAT_KWH:
            continue
        flow_by_day.setdefault(h.local_date, []).append(flow)
    xs: list[float] = []
    ys: list[float] = []
    for d in days:
        cop = _day_cop(d)
        flows = flow_by_day.get(d.day, [])
        cold_side = d.source_temp if source == "ground_hp" else d.t_out
        if cop is None or cold_side is None or d.t_out > MAX_DAY_TEMP or len(flows) < 6:
            continue
        xs.append(sum(flows) / len(flows) - cold_side)
        ys.append(cop)
    if len(xs) < 7:
        return None
    fit = robust_linear_fit(xs, ys)
    if fit is None or fit.slope >= 0:
        return None
    quality = _quality(fit, 14, 5.0)
    if quality == "poor":
        return None
    typical = fit.predict(sum(xs) / len(xs))
    if typical <= 0:
        return None
    share = -fit.slope / typical
    if not COST_PER_K_MIN <= share <= COST_PER_K_MAX:
        return None
    return share, quality


def _period_ratio(num: list[float | None], den: list[float | None]) -> float | None:
    pairs = [(a, b) for a, b in zip(num, den, strict=False) if a is not None and b is not None]
    total_den = sum(b for _, b in pairs)
    if not pairs or total_den <= 0:
        return None
    return sum(a for a, _ in pairs) / total_den


def _is_heating(h: HourRecord) -> bool:
    """The heating really ran in this hour (as far as the data tells)."""
    if exclusion_reason(h) or (h.flow_target is not None and h.flow_target < MIN_HEATING_FLOW):
        return False
    if h.heat_heating is not None:
        return h.heat_heating >= MIN_HOUR_HEAT_KWH
    return h.fuel != 0 and h.elec_heating != 0  # None: not metered


def analyse_spread(hours: list[HourRecord], source: str = "air_hp") -> tuple[float | None, int]:
    """Median flow - return temperature in heating hours (not DHW, not defrost)."""
    vals = [
        h.flow_actual - h.return_temp
        for h in hours
        if h.flow_actual is not None and h.return_temp is not None and _is_heating(h)
    ]
    # Boilers and district heating may run far larger spreads than heat pumps.
    limit = 25.0 if source in HEAT_PUMPS else 70.0
    vals = [v for v in vals if -2.0 <= v <= limit]
    if len(vals) < MIN_SPREAD_HOURS:
        return None, len(vals)
    return round(median(vals), 1), len(vals)


def count_starts(
    timeline: list[tuple[datetime, bool | None]], start: datetime, end: datetime
) -> tuple[float, int | None] | None:
    """Starts per day and mean runtime (minutes) of a compressor on/off entity.

    `timeline` holds (time, on) changes; None means unknown/unavailable and
    ends a run without counting a new start. Needs at least one full day; the
    days count from the first known state (a new sensor has a short history).
    """
    first = next((t for t, on in timeline if on is not None), None)
    if first is None:
        return None
    start = max(start, first)
    days = (end - start).total_seconds() / 86400
    if days < 1:
        return None
    starts = 0
    runtime = 0.0
    events = [*timeline, (end, None)]
    prev_on: bool | None = None
    for (t0, on), (t1, _) in itertools.pairwise(events):
        t0 = max(t0, start)
        if t1 <= start:
            prev_on = on
            continue
        if on and prev_on is False:
            starts += 1
        if on:
            runtime += max(0.0, (t1 - t0).total_seconds())
        prev_on = on
    run_min = round(runtime / 60 / starts) if starts else None
    return round(starts / days, 1), run_min


def _heating_returns(hours: list[HourRecord]) -> list[float]:
    return [h.return_temp for h in hours if h.return_temp is not None and _is_heating(h)]


def analyse_efficiency(
    days: list[DayRecord],
    hours: list[HourRecord],
    source: str = "air_hp",
    emitter: str = "radiators",
) -> EfficiencyResult:
    """Efficiency figures that fit the heat source (COP, boiler efficiency, returns)."""
    res = EfficiencyResult(source=source)
    res.spread_low, res.spread_high = spread_band(source, emitter)
    if source in HEAT_PUMPS:
        res.cop = analyse_cop(days)
        res.cop_period = _rounded(
            _period_ratio([d.heat_heating for d in days], [d.elec_heating for d in days]), 2
        )
        res.cop_dhw = _rounded(
            _period_ratio([d.heat_dhw for d in days], [d.elec_dhw for d in days]), 2
        )
    if source in FUEL_SOURCES:
        # A gap in the hot water meter must not look like heat that got lost.
        metered_dhw = any(d.heat_dhw is not None for d in days)
        heat = [
            None
            if d.heat_heating is None or (metered_dhw and d.heat_dhw is None)
            else d.heat_heating + (d.heat_dhw or 0.0)
            for d in days
        ]
        eff = _period_ratio(heat, [d.fuel for d in days])
        if eff is not None and EFF_MIN <= eff <= EFF_MAX:
            res.seasonal_efficiency = round(eff, 3)
    limit = profile(source).return_limit
    returns = _heating_returns(hours)
    if limit is not None and len(returns) >= MIN_SPREAD_HOURS:
        res.return_limit = limit
        res.return_median = round(median(returns), 1)
        res.below_limit_share = round(sum(1 for r in returns if r < limit) / len(returns), 3)
    for attr, (a, b) in (
        ("dhw_share_heat", ("heat_dhw", "heat_heating")),
        ("dhw_share_elec", ("elec_dhw", "elec_heating")),
    ):
        both = [(getattr(d, a), getattr(d, b)) for d in days]
        both = [(x, y) for x, y in both if x is not None and y is not None]
        total = sum(x + y for x, y in both)
        if both and total > 0:
            setattr(res, attr, round(sum(x for x, _ in both) / total, 3))
    res.spread, res.spread_hours = analyse_spread(hours, source)
    own = own_cost_per_k(days, hours, source)
    if own is not None:
        res.cost_per_k = round(own[0], 4)
        res.cost_quality = own[1]
    return res


def _rounded(value: float | None, digits: int) -> float | None:
    if value is None:
        return None
    if not COP_MIN <= value <= COP_MAX:
        return None
    return round(value, digits)
