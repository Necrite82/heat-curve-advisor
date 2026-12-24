"""Sensors of Heat Curve Advisor."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfPower, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .analysis.engine import AnalysisResult
from .analysis.sources import FUEL_SOURCES, HEAT_PUMPS
from .const import CONF_HEAT_SOURCE
from .coordinator import HeatCurveConfigEntry, HeatCurveCoordinator
from .entity import HeatCurveEntity, remove_unused

# Values come from the coordinator; no requests per entity.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class HeatCurveSensorDescription(SensorEntityDescription):
    """Describes a sensor computed from the analysis result."""

    value_fn: Callable[[AnalysisResult], Any]
    attrs_fn: Callable[[AnalysisResult], dict[str, Any]] | None = None
    # Only created for these heat sources (None: always).
    sources: frozenset[str] | None = None


def _r(value: float | None, digits: int = 2) -> float | None:
    return None if value is None else round(value, digits)


def _building_attrs(res: AnalysisResult) -> dict[str, Any]:
    b = res.building
    if b is None:
        return {}
    return {
        "quality": b.quality,
        "days": b.fit.n,
        "r2": round(b.fit.r2, 2),
        "outdoor_min": round(b.fit.x_min, 1),
        "outdoor_max": round(b.fit.x_max, 1),
        "estimated_from_electricity": b.estimated,
    }


def _curve_attrs(res: AnalysisResult) -> dict[str, Any]:
    c = res.curve
    if c is None:
        return {}
    return {
        "quality": c.quality,
        "hours": c.fit.n,
        "r2": round(c.fit.r2, 2),
        "intercept": round(c.fit.intercept, 1),
        "slope": round(c.fit.slope, 2),
        "outdoor_min": round(c.fit.x_min, 1),
        "outdoor_max": round(c.fit.x_max, 1),
        "used_from": res.hours_used_from.isoformat() if res.hours_used_from else None,
    }


def _rooms_attrs(res: AnalysisResult) -> dict[str, Any]:
    return {
        "rooms": [
            {
                "name": r.config.name,
                "slope_k_per_k": _r(r.slope),
                "judged_at_outdoor": _r(r.cold_point(), 1),
                "expected_when_cold": _r(r.predict(r.cold_point()), 1),
                "deviation_when_cold": _r(r.error(r.cold_point()), 1),
                "nights_outdoor_min": _r(r.x_min, 1),
                "extra_heat": r.config.extra_heat,
                "quality": r.quality,
            }
            for r in res.rooms
        ]
    }


def _rec_attrs(res: AnalysisResult) -> dict[str, Any]:
    rec = res.recommendation
    return {
        "kind": rec.kind,
        "flow_change_at_plus_5": rec.d_warm,
        "flow_change_at_minus_10": rec.d_cold,
        "parameters_old": rec.params_old,
        "parameters_new": rec.params_new,
        "cost_change_percent": rec.cost_pct,
        "cost_source": rec.cost_source,
        "room": rec.room,
        "reasons": rec.reasons,
        "rooms_too_cool": rec.cool_rooms,
        "rooms_too_warm": rec.warm_rooms,
        "notes": res.notes,
    }


def _cop_attrs(res: AnalysisResult) -> dict[str, Any]:
    e = res.efficiency
    if e is None or e.cop is None:
        return {}
    return {
        "quality": e.cop.quality,
        "days": e.cop.fit.n,
        "r2": round(e.cop.fit.r2, 2),
        "change_percent_per_k": round(e.cop.pct_per_k, 1),
        "outdoor_min": round(e.cop.fit.x_min, 1),
        "outdoor_max": round(e.cop.fit.x_max, 1),
        "period_heating": e.cop_period,
        "period_hot_water": e.cop_dhw,
        "cost_per_k_flow_percent": _r(e.cost_per_k * 100, 1) if e.cost_per_k else None,
    }


def _eff(fn: Callable[[Any], Any]) -> Callable[[AnalysisResult], Any]:
    return lambda r: fn(r.efficiency) if r.efficiency is not None else None


def _load(t: float) -> Callable[[AnalysisResult], Any]:
    return lambda r: _r(r.building.heat_load(t), 1) if r.building else None


SENSORS: tuple[HeatCurveSensorDescription, ...] = (
    HeatCurveSensorDescription(
        key="heat_loss",
        native_unit_of_measurement="kW/K",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3,
        value_fn=lambda r: _r(r.building.heat_loss_kw_per_k, 3) if r.building else None,
        attrs_fn=_building_attrs,
    ),
    HeatCurveSensorDescription(
        key="heating_limit",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda r: _r(r.building.heating_limit, 1) if r.building else None,
    ),
    HeatCurveSensorDescription(
        key="heat_load_minus_10",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=1,
        value_fn=_load(-10),
    ),
    HeatCurveSensorDescription(
        key="heat_load_minus_15",
        entity_registry_enabled_default=False,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=1,
        value_fn=_load(-15),
    ),
    HeatCurveSensorDescription(
        key="heat_load_minus_20",
        entity_registry_enabled_default=False,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=1,
        value_fn=_load(-20),
    ),
    HeatCurveSensorDescription(
        key="curve_slope",
        native_unit_of_measurement="K/K",
        suggested_display_precision=2,
        value_fn=lambda r: _r(r.curve.slope) if r.curve else None,
        attrs_fn=_curve_attrs,
    ),
    HeatCurveSensorDescription(
        key="curve_flow_at_0",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda r: _r(r.curve.vl(0), 1) if r.curve else None,
    ),
    HeatCurveSensorDescription(
        key="max_flow_reached_at",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda r: _r(r.curve.t_max_flow, 1) if r.curve else None,
    ),
    HeatCurveSensorDescription(
        key="bottleneck_room",
        value_fn=lambda r: r.bottleneck.config.name if r.bottleneck else None,
        attrs_fn=_rooms_attrs,
    ),
    HeatCurveSensorDescription(
        key="recommendation",
        device_class=SensorDeviceClass.ENUM,
        options=[
            "ok",
            "change",
            "room_level",
            "flow_limit",
            "param_limit",
            "observing",
            "insufficient_data",
        ],
        value_fn=lambda r: r.recommendation.status,
        attrs_fn=_rec_attrs,
    ),
    HeatCurveSensorDescription(
        key="cop_at_0",
        sources=frozenset(HEAT_PUMPS),
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=_eff(lambda e: _r(e.cop.at(0.0)) if e.cop else None),
        attrs_fn=_cop_attrs,
    ),
    HeatCurveSensorDescription(
        key="spread",
        device_class=SensorDeviceClass.TEMPERATURE_DELTA,
        native_unit_of_measurement=UnitOfTemperature.KELVIN,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_eff(lambda e: e.spread),
        attrs_fn=lambda r: {"hours": r.efficiency.spread_hours} if r.efficiency else {},
    ),
    HeatCurveSensorDescription(
        key="dhw_share",
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_eff(
            lambda e: _r(e.dhw_share_heat * 100, 1) if e.dhw_share_heat is not None else None
        ),
        attrs_fn=lambda r: {
            "share_of_electricity_percent": _r(r.efficiency.dhw_share_elec * 100, 1)
            if r.efficiency and r.efficiency.dhw_share_elec is not None
            else None
        },
    ),
    HeatCurveSensorDescription(
        key="starts_per_day",
        native_unit_of_measurement="1/d",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=_eff(lambda e: e.starts_per_day),
        attrs_fn=lambda r: (
            {"mean_runtime_minutes": r.efficiency.runtime_minutes} if r.efficiency else {}
        ),
    ),
    HeatCurveSensorDescription(
        key="seasonal_efficiency",
        sources=frozenset(FUEL_SOURCES),
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_eff(
            lambda e: _r(e.seasonal_efficiency * 100, 1) if e.seasonal_efficiency else None
        ),
    ),
    HeatCurveSensorDescription(
        key="return_below_limit",
        sources=frozenset({"condensing", "district"}),
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=_eff(
            lambda e: _r(e.below_limit_share * 100, 1) if e.below_limit_share is not None else None
        ),
        attrs_fn=lambda r: (
            {
                "return_limit": r.efficiency.return_limit,
                "return_median": r.efficiency.return_median,
            }
            if r.efficiency
            else {}
        ),
    ),
    HeatCurveSensorDescription(
        key="data_hours",
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement="h",
        value_fn=lambda r: r.hours_total,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HeatCurveConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator = entry.runtime_data
    source = coordinator.conf.get(CONF_HEAT_SOURCE, "air_hp")
    entities: list[SensorEntity] = [
        HeatCurveSensor(coordinator, desc)
        for desc in SENSORS
        if desc.sources is None or source in desc.sources
    ]
    entities.append(BaselineSensor(coordinator))
    entities.append(CostTodaySensor(coordinator))
    entities.append(EnergyTodaySensor(coordinator))
    if coordinator.virtual is not None and coordinator.virtual.rooms:
        entities.append(VirtualRoomSensor(coordinator))
    remove_unused(hass, entry, "sensor", {e.unique_id for e in entities})
    async_add_entities(entities)


class HeatCurveSensor(HeatCurveEntity, SensorEntity):
    """A value from the analysis."""

    entity_description: HeatCurveSensorDescription

    def __init__(self, coordinator: HeatCurveCoordinator, desc: HeatCurveSensorDescription) -> None:
        super().__init__(coordinator, desc.key)
        self.entity_description = desc

    @property
    def native_value(self) -> Any:
        """Current value."""
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Details: data basis, quality, reasons."""
        fn = self.entity_description.attrs_fn
        if fn is None or self.coordinator.data is None:
            return None
        return fn(self.coordinator.data)


class VirtualRoomSensor(HeatCurveEntity, SensorEntity):
    """Robust median of the selected rooms."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "virtual_room_temperature")
        self._manager = coordinator.virtual

    async def async_added_to_hass(self) -> None:
        """Follow the manager."""
        await super().async_added_to_hass()
        self.async_on_remove(self._manager.add_listener(self._handle_virtual))

    @callback
    def _handle_virtual(self) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self) -> float | None:
        """Median room temperature."""
        return self._manager.value

    @property
    def available(self) -> bool:
        """Unavailable if too few plausible rooms."""
        return self._manager.value is not None


class BaselineSensor(HeatCurveEntity, SensorEntity):
    """When the original settings were saved, with the saved values."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "baseline")

    @property
    def native_value(self) -> datetime | None:
        """Time the baseline was taken."""
        base = self.coordinator.baseline
        return dt_util.parse_datetime(base["ts"]) if base else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Saved values."""
        base = self.coordinator.baseline
        if not base:
            return None
        return {
            "curve_params": base.get("curve_params", {}),
            "settings": {eid: item["state"] for eid, item in base.get("entities", {}).items()},
        }


class CostTodaySensor(HeatCurveEntity, SensorEntity):
    """Costs of the heat source today (finished hours, price of each hour)."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "cost_today")
        self._attr_native_unit_of_measurement = coordinator.hass.config.currency

    @property
    def native_value(self) -> float | None:
        info = self.coordinator.costs.summary(self.coordinator.conf)
        return info["today_cost"] if info["configured"] else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        info = self.coordinator.costs.summary(self.coordinator.conf)
        return {
            "until": info["today_until"],
            "price_now": info["price_now"],
            "price_source": info["source"],
            "grid_share_last_hour": _r(info["share_last_hour"]),
            "fixed_costs_per_month": info["fixed_month"],
            "costs_from": info["costs_from"],
            "statistic_id": info["statistic_id"],
        }


class EnergyTodaySensor(HeatCurveEntity, SensorEntity):
    """Energy of the heat source today (finished hours): heating + hot water."""

    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: HeatCurveCoordinator) -> None:
        super().__init__(coordinator, "energy_today")

    @property
    def native_unit_of_measurement(self) -> str | None:
        source = self.coordinator.conf.get(CONF_HEAT_SOURCE, "air_hp")
        return self.coordinator.costs.meter_unit if source in FUEL_SOURCES else "kWh"

    @property
    def device_class(self) -> SensorDeviceClass | None:
        """Energy, unless a fuel meter counts in m³, litres or kg."""
        unit = self.native_unit_of_measurement
        return SensorDeviceClass.ENERGY if unit in ("Wh", "kWh", "MWh", "MJ", "GJ") else None

    @property
    def native_value(self) -> float | None:
        parts = [v for v in self.coordinator.today_energy.values() if v is not None]
        return round(sum(parts), 2) if parts else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "heating": self.coordinator.today_energy.get("heating"),
            "hot_water": self.coordinator.today_energy.get("dhw"),
            "heating_per_day_7d": self.coordinator.heating_per_day,
        }
