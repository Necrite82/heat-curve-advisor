"""Diagnostics download – anonymised (no entity ids, names or areas)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_ROOMS, CONF_VIRTUAL_ROOMS
from .coordinator import HeatCurveConfigEntry


def _anonymise(conf: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in conf.items():
        if key == CONF_ROOMS:
            out[key] = [{k: v for k, v in room.items() if k != "name"} for room in value.values()]
        elif key == CONF_VIRTUAL_ROOMS:
            out[key] = len(value)
        elif isinstance(value, str) and "." in value:
            out[key] = "<entity>"
        elif isinstance(value, list):
            out[key] = f"<{len(value)} entities>"
        elif isinstance(value, dict):
            out[key] = {
                k: "<entity>" if isinstance(v, str) and "." in v else v for k, v in value.items()
            }
        else:
            out[key] = value
    return out


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HeatCurveConfigEntry
) -> dict[str, Any]:
    """Return anonymised configuration and results."""
    coordinator = entry.runtime_data
    res = coordinator.data
    result: dict[str, Any] = {}
    if res is not None:
        result = {
            "hours_total": res.hours_total,
            "notes": res.notes,
            "building": None
            if res.building is None
            else {
                "heat_loss_kw_per_k": round(res.building.heat_loss_kw_per_k, 3),
                "heating_limit": round(res.building.heating_limit, 1),
                "quality": res.building.quality,
                "days": res.building.fit.n,
                "r2": round(res.building.fit.r2, 2),
            },
            "curve": None
            if res.curve is None
            else {
                "slope": round(res.curve.slope, 2),
                "flow_at_0": round(res.curve.vl(0), 1),
                "quality": res.curve.quality,
                "hours": res.curve.fit.n,
            },
            "rooms": [
                {
                    "room": f"room_{i + 1}",
                    "slope": None if r.slope is None else round(r.slope, 2),
                    "judged_at_outdoor": round(r.cold_point(), 1),
                    "deviation_when_cold": round(r.error(r.cold_point()), 1),
                    "extra_heat": r.config.extra_heat,
                    "quality": r.quality,
                }
                for i, r in enumerate(res.rooms)
            ],
            "recommendation": {
                "status": res.recommendation.status,
                "kind": res.recommendation.kind,
                "d_warm": res.recommendation.d_warm,
                "d_cold": res.recommendation.d_cold,
                "params_new": res.recommendation.params_new,
                "reasons": res.recommendation.reasons,
            },
        }
    return {
        "config": _anonymise(coordinator.conf),
        "changes": len(coordinator.changes),
        "baseline": None
        if coordinator.baseline is None
        else {
            "ts": coordinator.baseline.get("ts"),
            "curve_params": coordinator.baseline.get("curve_params"),
            "settings": len(coordinator.baseline.get("entities", {})),
        },
        "result": result,
    }
