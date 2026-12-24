"""Heating curve models of different manufacturers.

Every model maps outdoor temperature -> flow temperature from a few
parameters. Recommendations are computed as "change the flow temperature by
d_warm at a mild and d_cold at a cold outdoor temperature" and then
translated back into the manufacturer's own parameters.

The formulas are approximations of the manufacturers' curves; they are good
enough to tell direction and size of a change, not to replace the manual.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import itertools
import math
from typing import ClassVar

T_WARM = 5.0
T_COLD = -10.0
# Warmest plausible design outdoor temperature (the line runs to 20 °C).
MAX_T_DESIGN = 10.0


# Check of a candidate: may these parameters be recommended?
type Allowed = Callable[[dict[str, float]], bool]


@dataclass(frozen=True)
class ParamSpec:
    """An adjustable parameter of a curve model."""

    key: str
    minimum: float
    maximum: float
    step: float
    max_change: float  # largest change recommended in one step


class CurveModel:
    """Base class. Subclasses define params, free params and vl()."""

    key: ClassVar[str] = ""
    specs: ClassVar[tuple[ParamSpec, ...]] = ()
    # Two parameters used to move the curve: (shift-like, slope-like).
    free: ClassVar[tuple[str, str]] = ("", "")
    defaults: ClassVar[dict[str, float]] = {}

    def __init__(self, params: dict[str, float] | None = None) -> None:
        self.params = {**self.defaults, **(params or {})}

    def vl(self, t_out: float, params: dict[str, float] | None = None) -> float:
        """Flow temperature at outdoor temperature t_out."""
        raise NotImplementedError

    def spec(self, key: str) -> ParamSpec:
        """Return the spec of a parameter."""
        return next(s for s in self.specs if s.key == key)

    def slope_abs(self) -> float:
        """Approximate |dVL/dT| between T_COLD and T_WARM."""
        return abs(self.vl(T_COLD) - self.vl(T_WARM)) / (T_WARM - T_COLD)

    def coldest(self) -> float:
        """Coldest outdoor temperature the curve is defined for (at most T_COLD)."""
        return T_COLD

    def adjust(
        self,
        d_warm: float,
        d_cold: float,
        parallel: bool,
        allowed: Allowed | None = None,
        ranges: bool = True,
    ) -> tuple[dict[str, float], list[str]]:
        """Return new params achieving the wanted flow changes and notes.

        Notes contain "limited" if a change had to be capped. Only parameters
        within one step (`max_change`), within the range of the controller
        (unless `ranges` is off) and accepted by `allowed` are considered; if
        there are none, the current parameters are returned.
        """
        shift_key, slope_key = self.free
        p = dict(self.params)
        target_w = self.vl(T_WARM) + d_warm
        target_c = self.vl(T_COLD) + d_cold
        keys = [shift_key] if parallel else [shift_key, slope_key]
        for _ in range(4):  # a few Newton steps; models are (nearly) linear
            fw = self.vl(T_WARM, p) - target_w
            fc = self.vl(T_COLD, p) - target_c
            jac = {}
            for k in keys:
                h = self.spec(k).step or 0.1
                q = {**p, k: p[k] + h}
                jac[k] = (
                    (self.vl(T_WARM, q) - self.vl(T_WARM, p)) / h,
                    (self.vl(T_COLD, q) - self.vl(T_COLD, p)) / h,
                )
            if len(keys) == 1:
                a, b = jac[keys[0]]
                denom = a * a + b * b
                if denom < 1e-12:
                    break
                p[keys[0]] -= (a * fw + b * fc) / denom
            else:
                (a, c), (b, d) = jac[keys[0]], jac[keys[1]]
                det = a * d - b * c
                if abs(det) < 1e-12:
                    break
                p[keys[0]] -= (d * fw - b * fc) / det
                p[keys[1]] -= (-c * fw + a * fc) / det
        new, notes = self._finalise(p, keys, d_warm, d_cold, allowed, ranges)
        more = [s.key for s in self.specs if s.key not in keys]
        if new == self.params and not parallel and more:
            # The usual two do not get there, e.g. to pivot a steep curve.
            new, notes = self._finalise(p, [*keys, *more], d_warm, d_cold, allowed, ranges)
        return new, notes

    def _finalise(
        self,
        p: dict[str, float],
        keys: list[str],
        d_warm: float,
        d_cold: float,
        allowed: Allowed | None,
        ranges: bool,
    ) -> tuple[dict[str, float], list[str]]:
        """The settable point within one step that comes closest to the wanted curve."""
        # Scale all changes together so the curve keeps the intended shape
        # when one parameter would exceed its maximum step.
        ratio = 1.0
        for k in keys:
            change = abs(p[k] - self.params[k])
            if change > self.spec(k).max_change + 1e-6:
                ratio = min(ratio, self.spec(k).max_change / change)
        limited = ratio < 1.0
        candidates = [
            q
            for combo in itertools.product(*(self._grid(k, ranges) for k in keys))
            if (q := {**self.params, **dict(zip(keys, combo, strict=True))}) == self.params
            or allowed is None
            or allowed(q)
        ]
        best = dict(self.params)
        # First the scaled target; if no step comes closer to it than staying,
        # the full one (which may take a different way there).
        for part in (ratio, 1.0) if limited else (1.0,):
            want_w = self.vl(T_WARM) + d_warm * part
            want_c = self.vl(T_COLD) + d_cold * part
            best_err = math.inf
            for q in candidates:
                err = (self.vl(T_WARM, q) - want_w) ** 2 + (self.vl(T_COLD, q) - want_c) ** 2
                if len(keys) > 2:  # rather two values to set than three
                    err += 0.1 * sum(q[k] != self.params[k] for k in keys)
                if err < best_err - 1e-9:
                    best, best_err = q, err
            if best != self.params:
                break
        return best, ["limited"] if limited else []

    def _grid(self, key: str, ranges: bool) -> list[float]:
        """Settable values of one parameter within one recommendation step."""
        s, now = self.spec(key), self.params[key]
        first = math.ceil((now - s.max_change - 1e-6) / s.step)
        last = math.floor((now + s.max_change + 1e-6) / s.step)
        values = {round(i * s.step, 4) for i in range(first, last + 1)}
        if ranges:
            values = {v for v in values if s.minimum <= v <= s.maximum}
        # nearest first: of equally good values the smallest change wins
        return sorted({now, *values}, key=lambda v: abs(v - now))


class BuderusCurve(CurveModel):
    """Bosch/Buderus (EMS: RC310, HMC, ...): design temp, foot point, offset.

    Approximated as a straight line from (20 °C, foot point) to
    (design outdoor temperature, design flow temperature), shifted in
    parallel by the room temperature offset.
    """

    key = "buderus"
    specs = (
        ParamSpec("design", 30, 90, 1, 2),
        ParamSpec("footpoint", 20, 60, 1, 2),
        ParamSpec("offset", -10, 10, 1, 1),
    )
    free = ("offset", "design")
    defaults = {"design": 55.0, "footpoint": 25.0, "offset": 0.0, "t_design": -10.0}

    def coldest(self) -> float:
        return min(T_COLD, self.params["t_design"])

    def vl(self, t_out: float, params: dict[str, float] | None = None) -> float:
        p = params or self.params
        span = max(1.0, 20.0 - p["t_design"])
        slope = (p["design"] - p["footpoint"]) / span
        base = p["footpoint"] + slope * (20.0 - t_out)
        return base + p["offset"] * (1.0 + slope)


class ViessmannCurve(CurveModel):
    """Viessmann Vitotronic/Vitocal: slope (Neigung) and level (Niveau)."""

    key = "viessmann"
    specs = (
        ParamSpec("slope", 0.2, 3.5, 0.1, 0.2),
        ParamSpec("level", -13, 40, 1, 2),
    )
    free = ("level", "slope")
    defaults = {"slope": 1.4, "level": 0.0, "room_set": 20.0}

    def vl(self, t_out: float, params: dict[str, float] | None = None) -> float:
        p = params or self.params
        dar = t_out - p["room_set"]
        return (
            p["room_set"]
            + p["level"]
            - p["slope"] * dar * (1.4347 + 0.021 * dar + 247.9e-6 * dar * dar)
        )


class VaillantCurve(CurveModel):
    """Vaillant (sensoCOMFORT/multiMATIC): curve number + room set point.

    Simplified linear approximation; the parallel shift is done via the
    room set point (desired day temperature).
    """

    key = "vaillant"
    specs = (
        ParamSpec("curve", 0.1, 4.0, 0.05, 0.2),
        ParamSpec("room_set", 5, 30, 0.5, 1),
    )
    free = ("room_set", "curve")
    defaults = {"curve": 0.6, "room_set": 20.0}

    def vl(self, t_out: float, params: dict[str, float] | None = None) -> float:
        p = params or self.params
        return p["room_set"] + p["curve"] * 1.5 * (p["room_set"] - t_out)


class PointsCurve(CurveModel):
    """Generic two-point curve (e.g. Daikin, Panasonic, Mitsubishi)."""

    key = "points"
    specs = (
        ParamSpec("vl_cold", 20, 80, 1, 2),
        ParamSpec("vl_warm", 15, 60, 1, 2),
    )
    free = ("vl_warm", "vl_cold")
    defaults = {"t_cold": -10.0, "vl_cold": 45.0, "t_warm": 15.0, "vl_warm": 28.0}

    def coldest(self) -> float:
        return min(T_COLD, self.params["t_cold"])

    def vl(self, t_out: float, params: dict[str, float] | None = None) -> float:
        p = params or self.params
        if p["t_warm"] <= p["t_cold"]:  # invalid points (refused in the settings)
            return p["vl_cold"]
        t = min(max(t_out, p["t_cold"]), p["t_warm"])
        frac = (t - p["t_cold"]) / (p["t_warm"] - p["t_cold"])
        return p["vl_cold"] + frac * (p["vl_warm"] - p["vl_cold"])

    def adjust(
        self,
        d_warm: float,
        d_cold: float,
        parallel: bool,
        allowed: Allowed | None = None,
        ranges: bool = True,
    ) -> tuple[dict[str, float], list[str]]:
        # Two-point curves have no shift parameter: move both points alike.
        if parallel:
            d_warm = d_cold = (d_warm + d_cold) / 2
            anyway = allowed

            def allowed(new: dict[str, float]) -> bool:
                moved = [new[k] - self.params[k] for k in self.free]
                return abs(moved[0] - moved[1]) < 1e-6 and (anyway is None or anyway(new))

        return super().adjust(d_warm, d_cold, False, allowed, ranges)


MODELS: dict[str, type[CurveModel]] = {
    m.key: m for m in (BuderusCurve, ViessmannCurve, VaillantCurve, PointsCurve)
}


def curve_error(key: str | None, params: dict[str, float]) -> str | None:
    """Fixed parameter that makes the curve impossible, or None."""
    if key == "points" and params.get("t_warm", 15.0) <= params.get("t_cold", -10.0):
        return "t_warm"
    if key == "points" and params.get("vl_cold", 45.0) < params.get("vl_warm", 28.0):
        return "vl_cold"
    if key == "buderus" and params.get("t_design", -10.0) > MAX_T_DESIGN:
        return "t_design"
    return None


# Parameters that are temperature differences, not temperatures (K).
_DELTAS = {"offset", "level"}
_TEMPERATURES = {"design", "footpoint", "vl_cold", "vl_warm", "room_set"}


def param_celsius(key: str, value: float, unit: str | None) -> float:
    """Curve parameter read from an entity, converted from °F if needed."""
    if unit != "°F":
        return value
    if key in _DELTAS:
        return round(value * 5 / 9, 2)
    if key in _TEMPERATURES:
        return round((value - 32) * 5 / 9, 2)
    return value


def build_model(key: str | None, params: dict[str, float]) -> CurveModel | None:
    """Create a model by key, or None for "unknown/none"."""
    cls = MODELS.get(key or "")
    return cls(params) if cls else None
