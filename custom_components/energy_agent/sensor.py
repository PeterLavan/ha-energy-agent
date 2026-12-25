"""Sensors for energy agent community forecasts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .api import Forecast, ForecastPoint
from .const import DOMAIN, FORECAST_STATES, INTERVAL, TARGETS
from .coordinator import EnergyAgentConfigEntry, EnergyAgentCoordinator


def interval_start(now: datetime) -> datetime:
    """Start of the 15-minute interval containing now, in UTC."""
    now = dt_util.as_utc(now)
    return now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)


def _points(fc: Forecast, start: datetime, end: datetime) -> list[ForecastPoint]:
    return [p for p in fc.points if start <= p.start < end]


def _sum(points: list[ForecastPoint]) -> dict[str, float] | None:
    if not points:
        return None
    return {
        "p10": round(sum(p.p10 for p in points), 3),
        "p50": round(sum(p.p50 for p in points), 3),
        "p90": round(sum(p.p90 for p in points), 3),
    }


def _day_bounds(now: datetime, offset_days: int) -> tuple[datetime, datetime]:
    # start_of_local_day uses the datetime's own date, so convert first.
    start = dt_util.start_of_local_day(dt_util.as_local(now) + timedelta(days=offset_days))
    end = dt_util.start_of_local_day(start + timedelta(hours=36))
    return start, end


def _energy_now(fc: Forecast, now: datetime) -> dict[str, float] | None:
    start = interval_start(now)
    return _sum(_points(fc, start, start + INTERVAL))


def _next_hour(fc: Forecast, now: datetime) -> dict[str, float] | None:
    start = interval_start(now)
    return _sum(_points(fc, start, start + timedelta(hours=1)))


def _today(fc: Forecast, now: datetime) -> dict[str, float] | None:
    return _sum(_points(fc, *_day_bounds(now, 0)))


def _today_remaining(fc: Forecast, now: datetime) -> dict[str, float] | None:
    return _sum(_points(fc, interval_start(now), _day_bounds(now, 0)[1]))


def _tomorrow(fc: Forecast, now: datetime) -> dict[str, float] | None:
    return _sum(_points(fc, *_day_bounds(now, 1)))


@dataclass(frozen=True, kw_only=True)
class EnergyAgentSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Forecast, datetime], dict[str, float] | None]
    factor: float = 1.0  # kWh per 15 min -> kW: 4


ENERGY_SENSORS: tuple[EnergyAgentSensorDescription, ...] = (
    EnergyAgentSensorDescription(
        key="power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=2,
        value_fn=_energy_now,
        factor=4.0,
    ),
    EnergyAgentSensorDescription(
        key="next_hour",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=_next_hour,
    ),
    EnergyAgentSensorDescription(
        key="today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=_today,
    ),
    EnergyAgentSensorDescription(
        key="today_remaining",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=_today_remaining,
    ),
    EnergyAgentSensorDescription(
        key="tomorrow",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=_tomorrow,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergyAgentConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []
    for community_id, data in coordinator.data.items():
        for target in TARGETS:
            # Only targets that have a forecast set up; reload the integration
            # if the community enables another one later.
            if data.forecasts.get(target) is None:
                continue
            entities.extend(
                EnergyAgentForecastSensor(coordinator, community_id, target, desc)
                for desc in ENERGY_SENSORS
            )
            entities.append(EnergyAgentStateSensor(coordinator, community_id, target))
    async_add_entities(entities)


class _Base(CoordinatorEntity[EnergyAgentCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator: EnergyAgentCoordinator, community_id: str, target: str, key: str) -> None:
        super().__init__(coordinator)
        self._community_id = community_id
        self._target = target
        self._attr_unique_id = f"{community_id}_{target}_{key}"
        self._attr_translation_key = f"{target}_{key}"
        community = coordinator.data[community_id].community
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, community_id)},
            name=community.name,
            manufacturer="energy agent",
            model="Energiegemeinschaft",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://app.energy-agent.at",
        )

    @property
    def forecast(self) -> Forecast | None:
        data = self.coordinator.data.get(self._community_id) if self.coordinator.data else None
        return data.forecasts.get(self._target) if data else None

    @property
    def available(self) -> bool:
        return super().available and self.forecast is not None


class EnergyAgentForecastSensor(_Base):
    entity_description: EnergyAgentSensorDescription
    # The full curve is for charts; don't bloat the recorder with it.
    # Must be set on the class: Home Assistant ignores it on instances.
    _unrecorded_attributes = frozenset({"forecast"})

    def __init__(self, coordinator, community_id, target, description: EnergyAgentSensorDescription) -> None:
        super().__init__(coordinator, community_id, target, description.key)
        self.entity_description = description

    def _values(self) -> dict[str, float] | None:
        fc = self.forecast
        return self.entity_description.value_fn(fc, dt_util.utcnow()) if fc else None

    @property
    def native_value(self) -> float | None:
        values = self._values()
        if values is None:
            return None
        return round(values["p50"] * self.entity_description.factor, 3)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        values = self._values()
        f = self.entity_description.factor
        attrs: dict[str, Any] = {}
        if values is not None:
            attrs["p10"] = round(values["p10"] * f, 3)
            attrs["p90"] = round(values["p90"] * f, 3)
        if self.entity_description.key == "power" and (fc := self.forecast):
            start = interval_start(dt_util.utcnow())
            current = next((p for p in fc.points if p.start == start), None)
            if current is not None:
                attrs["kind"] = current.kind
            attrs["forecast"] = [
                {
                    "datetime": dt_util.as_local(p.start).isoformat(),
                    "p10_kw": round(p.p10 * 4, 3),
                    "p50_kw": round(p.p50 * 4, 3),
                    "p90_kw": round(p.p90 * 4, 3),
                }
                for p in fc.points
                if p.start >= start
            ]
        return attrs or None


class EnergyAgentStateSensor(_Base):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = FORECAST_STATES
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, community_id, target) -> None:
        super().__init__(coordinator, community_id, target, "state")

    @property
    def native_value(self) -> str | None:
        fc = self.forecast
        return fc.state if fc and fc.state in FORECAST_STATES else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fc = self.forecast
        if not fc or not fc.models:
            return None
        return {"models": [m.get("label") or m.get("model") for m in fc.models]}
