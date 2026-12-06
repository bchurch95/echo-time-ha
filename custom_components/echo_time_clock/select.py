"""Select entity to switch Echo Time Clock faces live."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import EchoTimeCoordinator
from .const import CLOCKFACE_LABELS, CLOCKFACES, DOMAIN, LABEL_TO_CLOCKFACE_ID


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: EchoTimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EchoTimeClockfaceSelect(coordinator)])


class EchoTimeClockfaceSelect(CoordinatorEntity[EchoTimeCoordinator], SelectEntity):
    """Select entity controlling the active Echo Time clockface."""

    _attr_has_entity_name = True
    _attr_name = "Clockface"
    _attr_icon = "mdi:clock-outline"
    _attr_options = CLOCKFACE_LABELS

    def __init__(self, coordinator: EchoTimeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.host}_{coordinator.port}_clockface"
        self._attr_device_info = coordinator.device_info

    @property
    def current_option(self) -> str | None:
        face_id = (self.coordinator.data or {}).get("active_face")
        return CLOCKFACES.get(face_id)

    async def async_select_option(self, option: str) -> None:
        face_id = LABEL_TO_CLOCKFACE_ID.get(option, option)
        await self.coordinator.async_post("/api/face", {"face": face_id})
