"""Button entities for quick Echo Time Clock actions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EchoTimeCoordinator
from .const import DOMAIN


@dataclass(frozen=True, kw_only=True)
class EchoTimeButtonDescription(ButtonEntityDescription):
    endpoint: str
    payload: dict[str, Any]


BUTTONS: tuple[EchoTimeButtonDescription, ...] = (
    EchoTimeButtonDescription(
        key="ring_alarm",
        name="Ring Sunrise Alarm",
        icon="mdi:alarm-bell",
        endpoint="/api/alarm/ring",
        payload={"label": "Sunrise Alarm"},
    ),
    EchoTimeButtonDescription(
        key="dismiss_alarm",
        name="Dismiss Alarm",
        icon="mdi:alarm-off",
        endpoint="/api/alarm/dismiss",
        payload={},
    ),
    EchoTimeButtonDescription(
        key="snooze_alarm",
        name="Snooze Alarm (+9m)",
        icon="mdi:alarm-snooze",
        endpoint="/api/alarm/snooze",
        payload={},
    ),
    EchoTimeButtonDescription(
        key="pause_timer",
        name="Pause / Resume Timer",
        icon="mdi:play-pause",
        endpoint="/api/timer/pause",
        payload={},
    ),
    EchoTimeButtonDescription(
        key="add_timer_1m",
        name="Add +1 min to Timer",
        icon="mdi:timer-plus-outline",
        endpoint="/api/timer/add",
        payload={"seconds": 60},
    ),
    EchoTimeButtonDescription(
        key="cancel_timer",
        name="Cancel / Dismiss Timer",
        icon="mdi:timer-off-outline",
        endpoint="/api/timer/cancel",
        payload={},
    ),
    EchoTimeButtonDescription(
        key="start_sunrise_15m",
        name="Start 15m Sunrise Wake",
        icon="mdi:weather-sunset-up",
        endpoint="/api/sunrise",
        payload={"duration_sec": 900},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EchoTimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(EchoTimeButton(coordinator, desc) for desc in BUTTONS)


class EchoTimeButton(CoordinatorEntity[EchoTimeCoordinator], ButtonEntity):
    """Action button for Echo Time Clock."""

    entity_description: EchoTimeButtonDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EchoTimeCoordinator,
        description: EchoTimeButtonDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.host}_{coordinator.port}_{description.key}"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        await self.coordinator.async_post(
            self.entity_description.endpoint,
            self.entity_description.payload,
        )
