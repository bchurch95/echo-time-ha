"""Number entity for Echo Time Clock screen brightness control."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EchoTimeCoordinator
from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EchoTimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EchoTimeBrightnessNumber(coordinator)])


class EchoTimeBrightnessNumber(CoordinatorEntity[EchoTimeCoordinator], NumberEntity):
    """Slider controlling the tablet's screen brightness (1-100%)."""

    _attr_has_entity_name = True
    _attr_name = "Screen Brightness"
    _attr_icon = "mdi:brightness-6"
    _attr_native_min_value = 1
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: EchoTimeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.host}_{coordinator.port}_brightness"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float | None:
        raw = (self.coordinator.data or {}).get("brightness")
        if raw is None:
            return None
        return round(float(raw) * 100)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_post(
            "/api/brightness",
            {"brightness": max(0.01, min(1.0, value / 100.0))},
        )
