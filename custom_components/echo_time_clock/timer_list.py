"""Native Home Assistant Timer List platform for Echo Time Clock (HA 2026.12+)."""
from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.components.timer_list import (
    InMemoryTimerListEntity,
    TimerItem,
    TimerListEventType,
    TimerStatus,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util, ulid as ulid_util

from . import EchoTimeCoordinator
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Echo Time native timer_list entity."""
    coordinator: EchoTimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EchoTimeTimerListEntity(coordinator)])


class EchoTimeTimerListEntity(InMemoryTimerListEntity):
    """Bidirectional native timer_list entity synced with an Echo Time tablet.

    - Creating, pausing, resuming, extending, or cancelling a timer from Home
      Assistant's Timer List Card or an automation pushes the command live to
      the Echo Time Android clock overlay.
    - Timers started on the tablet (via touch or Kiosk Satellite voice) sync
      back into this entity so dashboards and HA timer_list triggers stay live.
    """

    _attr_has_entity_name = True
    _attr_name = "Timers"
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: EchoTimeCoordinator) -> None:
        super().__init__()
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.host}_{coordinator.port}_timer_list"
        self._attr_device_info = coordinator.device_info
        self._active_tablet_timer_id: str | None = None
        self._suppress_next_sync = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.async_add_listener(self._handle_coordinator_update)
        )
        self._handle_coordinator_update()

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success

    # ── HA -> Tablet commands ────────────────────────────────────────────

    async def async_create_timer(self, *, name: str | None, duration: timedelta) -> str:
        timer_id = await super().async_create_timer(name=name, duration=duration)
        self._active_tablet_timer_id = timer_id
        self._suppress_next_sync = True
        secs = max(1, int(duration.total_seconds()))
        try:
            await self.coordinator.async_post(
                "/api/timer/start",
                {"seconds": secs, "label": name or "Timer"},
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed pushing timer start to %s: %s", self.coordinator.base_url, err)
        return timer_id

    async def async_pause_timer(self, timer_id: str) -> None:
        await super().async_pause_timer(timer_id)
        if timer_id == self._active_tablet_timer_id:
            data = self.coordinator.data or {}
            if data.get("timer_active") and not data.get("timer_paused"):
                self._suppress_next_sync = True
                try:
                    await self.coordinator.async_post("/api/timer/pause")
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Failed pushing timer pause: %s", err)

    async def async_unpause_timer(self, timer_id: str) -> None:
        await super().async_unpause_timer(timer_id)
        if timer_id == self._active_tablet_timer_id:
            data = self.coordinator.data or {}
            if data.get("timer_active") and data.get("timer_paused"):
                self._suppress_next_sync = True
                try:
                    await self.coordinator.async_post("/api/timer/pause")
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Failed pushing timer resume: %s", err)

    async def async_add_time(self, timer_id: str, duration: timedelta) -> None:
        await super().async_add_time(timer_id, duration)
        if timer_id == self._active_tablet_timer_id:
            secs = int(duration.total_seconds())
            if secs > 0:
                self._suppress_next_sync = True
                try:
                    await self.coordinator.async_post("/api/timer/add", {"seconds": secs})
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Failed pushing timer add_time: %s", err)

    async def async_cancel_timer(self, timer_id: str) -> None:
        await super().async_cancel_timer(timer_id)
        if timer_id == self._active_tablet_timer_id:
            self._active_tablet_timer_id = None
            self._suppress_next_sync = True
            try:
                await self.coordinator.async_post("/api/timer/cancel")
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Failed pushing timer cancel: %s", err)

    async def async_finish_timer(self, timer_id: str) -> None:
        await super().async_finish_timer(timer_id)
        if timer_id == self._active_tablet_timer_id:
            self._active_tablet_timer_id = None
            self._suppress_next_sync = True
            try:
                await self.coordinator.async_post("/api/timer/cancel")
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Failed pushing timer finish: %s", err)

    # ── Tablet -> HA state mirror ────────────────────────────────────────

    @callback
    def _handle_coordinator_update(self) -> None:
        if self._suppress_next_sync:
            self._suppress_next_sync = False
            self.async_write_ha_state()
            return

        data: dict[str, Any] = self.coordinator.data or {}
        t_active = bool(data.get("timer_active", False))
        t_paused = bool(data.get("timer_paused", False))
        t_ringing = bool(data.get("timer_ringing", False))
        t_label = str(data.get("timer_label") or "Timer")
        t_rem = max(0, int(data.get("timer_remaining_sec", 0)))
        now = dt_util.utcnow()

        tracked = (
            self._timers.get(self._active_tablet_timer_id)
            if self._active_tablet_timer_id
            else None
        )

        if not t_active:
            if tracked and tracked.status in (TimerStatus.ACTIVE, TimerStatus.PAUSED):
                self._archive(tracked, TimerStatus.CANCELLED)
            self._active_tablet_timer_id = None
            self.async_write_ha_state()
            return

        if t_ringing:
            if tracked and tracked.status in (TimerStatus.ACTIVE, TimerStatus.PAUSED):
                self._archive(tracked, TimerStatus.FINISHED)
            self._active_tablet_timer_id = None
            self.async_write_ha_state()
            return

        # Timer is running or paused on the tablet
        if tracked is None or tracked.status in (TimerStatus.FINISHED, TimerStatus.CANCELLED):
            dur = timedelta(seconds=max(1, t_rem))
            new_id = ulid_util.ulid_now()
            item = TimerItem(
                timer_id=new_id,
                name=t_label,
                status=TimerStatus.PAUSED if t_paused else TimerStatus.ACTIVE,
                created_duration=dur,
                created_at=now,
                paused_remaining=dur if t_paused else None,
            )
            self._timers[new_id] = item
            self._active_tablet_timer_id = new_id
            if not t_paused:
                self._schedule(item, now + dur)
            self._notify(TimerListEventType.CREATED, item)
            self.async_write_ha_state()
            return

        # Sync pause/resume transitions initiated on the tablet
        if t_paused and tracked.status == TimerStatus.ACTIVE:
            tracked.paused_remaining = timedelta(seconds=t_rem)
            tracked.finishes_at = None
            tracked.status = TimerStatus.PAUSED
            self._unschedule(tracked.timer_id)
            self._notify(TimerListEventType.PAUSED, tracked)
        elif not t_paused and tracked.status == TimerStatus.PAUSED:
            rem_td = timedelta(seconds=max(1, t_rem))
            tracked.paused_remaining = None
            tracked.status = TimerStatus.ACTIVE
            self._schedule(tracked, now + rem_td)
            self._notify(TimerListEventType.UNPAUSED, tracked)

        self.async_write_ha_state()
