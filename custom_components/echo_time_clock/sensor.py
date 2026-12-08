"""Sensor entities for Echo Time Clock."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EchoTimeCoordinator
from .const import DOMAIN


@dataclass(frozen=True, kw_only=True)
class EchoTimeSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]


SENSORS: tuple[EchoTimeSensorDescription, ...] = (
    EchoTimeSensorDescription(
        key="next_alarm",
        name="Next Alarm",
        icon="mdi:alarm",
        value_fn=lambda d: d.get("next_alarm") or "None",
    ),
    EchoTimeSensorDescription(
        key="timer_remaining_sec",
        name="Timer Remaining",
        icon="mdi:timer-outline",
        native_unit_of_measurement=UnitOfTime.SECONDS,
        value_fn=lambda d: int(d.get("timer_remaining_sec", 0)),
    ),
    EchoTimeSensorDescription(
        key="timer_label",
        name="Timer Label",
        icon="mdi:label-outline",
        value_fn=lambda d: d.get("timer_label") if d.get("timer_active") else "None",
    ),
    EchoTimeSensorDescription(
        key="dawn_progress",
        name="Sunrise Progress",
        icon="mdi:weather-sunset-up",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: round(float(d.get("dawn_progress", 0.0)) * 100, 1),
    ),
    EchoTimeSensorDescription(
        key="voice_phase",
        name="Voice Phase",
        icon="mdi:microphone-outline",
        value_fn=lambda d: d.get("voice_phase", "IDLE"),
    ),
    EchoTimeSensorDescription(
        key="alarms_count",
        name="Enabled Alarms",
        icon="mdi:alarm-multiple",
        value_fn=lambda d: int(d.get("alarms_count", 0)),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EchoTimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(EchoTimeSensor(coordinator, desc) for desc in SENSORS)


class EchoTimeSensor(CoordinatorEntity[EchoTimeCoordinator], SensorEntity):
    """Sensor exposing live Echo Time Clock telemetry."""

    entity_description: EchoTimeSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EchoTimeCoordinator,
        description: EchoTimeSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.host}_{coordinator.port}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.key == "next_alarm":
            data = self.coordinator.data or {}
            return {"alarms": data.get("alarms", [])}
        return None
