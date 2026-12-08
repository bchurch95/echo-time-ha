"""Binary sensor entities for Echo Time Clock."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EchoTimeCoordinator
from .const import DOMAIN


@dataclass(frozen=True, kw_only=True)
class EchoTimeBinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], bool]


BINARY_SENSORS: tuple[EchoTimeBinarySensorDescription, ...] = (
    EchoTimeBinarySensorDescription(
        key="timer_active",
        name="Timer Active",
        icon="mdi:timer-sand",
        value_fn=lambda d: bool(d.get("timer_active", False)),
    ),
    EchoTimeBinarySensorDescription(
        key="timer_paused",
        name="Timer Paused",
        icon="mdi:timer-pause-outline",
        value_fn=lambda d: bool(d.get("timer_paused", False)),
    ),
    EchoTimeBinarySensorDescription(
        key="timer_ringing",
        name="Timer Ringing",
        icon="mdi:bell-ring",
        value_fn=lambda d: bool(d.get("timer_ringing", False)),
    ),
    EchoTimeBinarySensorDescription(
        key="sunrise_active",
        name="Sunrise Active",
        icon="mdi:white-balance-sunny",
        value_fn=lambda d: bool(d.get("sunrise_active", False)),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EchoTimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        EchoTimeBinarySensor(coordinator, desc) for desc in BINARY_SENSORS
    )


class EchoTimeBinarySensor(CoordinatorEntity[EchoTimeCoordinator], BinarySensorEntity):
    """Binary sensor for Echo Time Clock states."""

    entity_description: EchoTimeBinarySensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EchoTimeCoordinator,
        description: EchoTimeBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.host}_{coordinator.port}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool:
        return self.entity_description.value_fn(self.coordinator.data or {})
