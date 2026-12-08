"""Native Home Assistant Timer List platform for Echo Time Clock (HA 2026.12+).

Provides:
1. A per-clock `timer_list.<clock>_timers` entity supporting multiple concurrent
   timers synced bidirectionally by `timer_id` with that tablet.
2. A fleet-wide `timer_list.echo_time_all_timers` ("All Echo Time Timers") entity
   that dynamically aggregates live timers from EVERY configured Echo Time clock
   in your home, prefixed with the clock name (e.g., "Kitchen: Pasta"), and routes
   Pause / Resume / +1m / Cancel actions right back to the owning tablet!
"""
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
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import EchoTimeCoordinator
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_FLEET_ENTITY_KEY = "_fleet_timer_list_entity"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up per-clock and shared fleet-wide native timer_list entities."""
    coordinator: EchoTimeCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[InMemoryTimerListEntity] = [EchoTimeTimerListEntity(coordinator)]

    # Create the shared fleet-wide aggregator entity once across all clock entries
    if _FLEET_ENTITY_KEY not in hass.data[DOMAIN]:
        fleet = EchoTimeFleetTimerListEntity(hass)
        hass.data[DOMAIN][_FLEET_ENTITY_KEY] = fleet
        entities.append(fleet)
    else:
        fleet = hass.data[DOMAIN][_FLEET_ENTITY_KEY]

    fleet.attach_coordinator(coordinator)
    async_add_entities(entities)


def _extract_tablet_timers(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Read multi-timer array (v5.2+) or fall back to legacy single-timer fields."""
    raw_list = data.get("timers")
    if isinstance(raw_list, list):
        return [t for t in raw_list if isinstance(t, dict) and t.get("id")]

    if data.get("timer_active"):
        status = (
            "ringing"
            if data.get("timer_ringing")
            else ("paused" if data.get("timer_paused") else "active")
        )
        rem = max(0, int(data.get("timer_remaining_sec", 0)))
        return [
            {
                "id": "primary",
                "label": str(data.get("timer_label") or "Timer"),
                "status": status,
                "total_seconds": max(1, rem),
                "remaining_seconds": rem,
            }
        ]
    return []


class EchoTimeTimerListEntity(InMemoryTimerListEntity):
    """Per-clock multi-timer `timer_list` entity synced bidirectionally with one tablet."""

    _attr_has_entity_name = True
    _attr_name = "Timers"
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: EchoTimeCoordinator) -> None:
        super().__init__()
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.host}_{coordinator.port}_timer_list"
        self._attr_device_info = coordinator.device_info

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
        secs = max(1, int(duration.total_seconds()))
        try:
            await self.coordinator.async_post(
                "/api/timer/start",
                {"id": timer_id, "seconds": secs, "label": name or "Timer"},
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed pushing timer start to %s: %s", self.coordinator.base_url, err)
        return timer_id

    async def async_pause_timer(self, timer_id: str) -> None:
        timer = self._timers.get(timer_id)
        was_active = timer is not None and timer.status == TimerStatus.ACTIVE
        await super().async_pause_timer(timer_id)
        if was_active:
            try:
                await self.coordinator.async_post("/api/timer/pause", {"id": timer_id})
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Failed pushing timer pause: %s", err)

    async def async_unpause_timer(self, timer_id: str) -> None:
        timer = self._timers.get(timer_id)
        was_paused = timer is not None and timer.status == TimerStatus.PAUSED
        await super().async_unpause_timer(timer_id)
        if was_paused:
            try:
                await self.coordinator.async_post("/api/timer/pause", {"id": timer_id})
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Failed pushing timer resume: %s", err)

    async def async_add_time(self, timer_id: str, duration: timedelta) -> None:
        await super().async_add_time(timer_id, duration)
        secs = int(duration.total_seconds())
        if secs != 0:
            try:
                await self.coordinator.async_post("/api/timer/add", {"id": timer_id, "seconds": secs})
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Failed pushing timer add_time: %s", err)

    async def async_cancel_timer(self, timer_id: str) -> None:
        await super().async_cancel_timer(timer_id)
        try:
            await self.coordinator.async_post("/api/timer/cancel", {"id": timer_id})
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed pushing timer cancel: %s", err)

    async def async_finish_timer(self, timer_id: str) -> None:
        await super().async_finish_timer(timer_id)
        try:
            await self.coordinator.async_post("/api/timer/cancel", {"id": timer_id})
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Failed pushing timer finish: %s", err)

    # ── Tablet -> HA multi-timer mirror ──────────────────────────────────

    @callback
    def _handle_coordinator_update(self) -> None:
        remote_list = _extract_tablet_timers(self.coordinator.data or {})
        now = dt_util.utcnow()
        remote_ids: set[str] = set()

        for rt in remote_list:
            tid = str(rt["id"])
            remote_ids.add(tid)
            label = str(rt.get("label") or "Timer")
            status = str(rt.get("status") or "active")
            total_s = max(1, int(rt.get("total_seconds", 60)))
            rem_s = max(0, int(rt.get("remaining_seconds", 0)))
            existing = self._timers.get(tid)

            if status == "ringing":
                if existing and existing.status in (TimerStatus.ACTIVE, TimerStatus.PAUSED):
                    self._archive(existing, TimerStatus.FINISHED)
                continue

            if existing is None or existing.status in (TimerStatus.FINISHED, TimerStatus.CANCELLED):
                item = TimerItem(
                    timer_id=tid,
                    name=label,
                    status=TimerStatus.PAUSED if status == "paused" else TimerStatus.ACTIVE,
                    created_duration=timedelta(seconds=total_s),
                    created_at=now,
                    total_duration=timedelta(seconds=total_s),
                    paused_remaining=timedelta(seconds=rem_s) if status == "paused" else None,
                )
                self._timers[tid] = item
                if status == "active":
                    self._schedule(item, now + timedelta(seconds=max(1, rem_s)))
                self._notify(TimerListEventType.CREATED, item)
            elif status == "paused" and existing.status == TimerStatus.ACTIVE:
                existing.paused_remaining = timedelta(seconds=rem_s)
                existing.finishes_at = None
                existing.status = TimerStatus.PAUSED
                self._unschedule(tid)
                self._notify(TimerListEventType.PAUSED, existing)
            elif status == "active" and existing.status == TimerStatus.PAUSED:
                existing.paused_remaining = None
                existing.status = TimerStatus.ACTIVE
                self._schedule(existing, now + timedelta(seconds=max(1, rem_s)))
                self._notify(TimerListEventType.UNPAUSED, existing)

        # Cancel local active/paused timers that disappeared from the tablet
        for tid, item in list(self._timers.items()):
            if tid not in remote_ids and item.status in (TimerStatus.ACTIVE, TimerStatus.PAUSED):
                self._archive(item, TimerStatus.CANCELLED)

        self.async_write_ha_state()


class EchoTimeFleetTimerListEntity(InMemoryTimerListEntity):
    """Fleet-wide aggregator `timer_list.all_echo_time_timers` combining every clock!

    Each timer is labeled "<Clock Name>: <Label>" and every dashboard action
    (Pause, Resume, +1m, Cancel) routes straight back to the owning clock.
    """

    _attr_has_entity_name = False
    _attr_name = "All Echo Time Timers"
    _attr_unique_id = "echo_time_fleet_all_timers"
    _attr_icon = "mdi:timer-sync-outline"

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__()
        self.hass = hass
        self._coordinators: dict[str, EchoTimeCoordinator] = {}
        self._unsubs: list[Any] = []
        # Map composite fleet timer_id -> (entry_id, remote_timer_id)
        self._owner_map: dict[str, tuple[str, str]] = {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, "fleet_timers")},
            name="Echo Time Fleet",
            manufacturer="Echo Time Clock",
            model="Multi-Clock Fleet Aggregator",
        )

    def attach_coordinator(self, coordinator: EchoTimeCoordinator) -> None:
        eid = coordinator.entry.entry_id
        if eid in self._coordinators:
            return
        self._coordinators[eid] = coordinator
        unsub = coordinator.async_add_listener(self._sync_fleet)
        self._unsubs.append(unsub)
        if self.hass is not None and self.entity_id:
            self._sync_fleet()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._sync_fleet()

    async def async_will_remove_from_hass(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await super().async_will_remove_from_hass()

    async def async_create_timer(self, *, name: str | None, duration: timedelta) -> str:
        # Start on the first available clock in the fleet
        target = next(iter(self._coordinators.values()), None)
        timer_id = await super().async_create_timer(name=name, duration=duration)
        if target:
            secs = max(1, int(duration.total_seconds()))
            self._owner_map[timer_id] = (target.entry.entry_id, timer_id)
            try:
                await target.async_post("/api/timer/start", {"id": timer_id, "seconds": secs, "label": name or "Timer"})
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Fleet timer start failed: %s", err)
        return timer_id

    async def _route(self, fleet_tid: str, path: str, payload: dict[str, Any] | None = None) -> None:
        owner = self._owner_map.get(fleet_tid)
        if not owner:
            return
        eid, remote_tid = owner
        coord = self._coordinators.get(eid)
        if not coord:
            return
        body = {"id": remote_tid, **(payload or {})}
        try:
            await coord.async_post(path, body)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Fleet timer route %s failed: %s", path, err)

    async def async_pause_timer(self, timer_id: str) -> None:
        await super().async_pause_timer(timer_id)
        await self._route(timer_id, "/api/timer/pause")

    async def async_unpause_timer(self, timer_id: str) -> None:
        await super().async_unpause_timer(timer_id)
        await self._route(timer_id, "/api/timer/pause")

    async def async_add_time(self, timer_id: str, duration: timedelta) -> None:
        await super().async_add_time(timer_id, duration)
        secs = int(duration.total_seconds())
        if secs != 0:
            await self._route(timer_id, "/api/timer/add", {"seconds": secs})

    async def async_cancel_timer(self, timer_id: str) -> None:
        await super().async_cancel_timer(timer_id)
        await self._route(timer_id, "/api/timer/cancel")

    async def async_finish_timer(self, timer_id: str) -> None:
        await super().async_finish_timer(timer_id)
        await self._route(timer_id, "/api/timer/cancel")

    @callback
    def _sync_fleet(self) -> None:
        now = dt_util.utcnow()
        live_fleet_ids: set[str] = set()

        for eid, coord in list(self._coordinators.items()):
            for rt in _extract_tablet_timers(coord.data or {}):
                remote_tid = str(rt["id"])
                fleet_tid = f"{eid}:{remote_tid}"
                live_fleet_ids.add(fleet_tid)
                self._owner_map[fleet_tid] = (eid, remote_tid)

                label = f"{coord.device_name}: {rt.get('label') or 'Timer'}"
                status = str(rt.get("status") or "active")
                total_s = max(1, int(rt.get("total_seconds", 60)))
                rem_s = max(0, int(rt.get("remaining_seconds", 0)))
                existing = self._timers.get(fleet_tid)

                if status == "ringing":
                    if existing and existing.status in (TimerStatus.ACTIVE, TimerStatus.PAUSED):
                        self._archive(existing, TimerStatus.FINISHED)
                    continue

                if existing is None or existing.status in (TimerStatus.FINISHED, TimerStatus.CANCELLED):
                    item = TimerItem(
                        timer_id=fleet_tid,
                        name=label,
                        status=TimerStatus.PAUSED if status == "paused" else TimerStatus.ACTIVE,
                        created_duration=timedelta(seconds=total_s),
                        created_at=now,
                        total_duration=timedelta(seconds=total_s),
                        paused_remaining=timedelta(seconds=rem_s) if status == "paused" else None,
                    )
                    self._timers[fleet_tid] = item
                    if status == "active":
                        self._schedule(item, now + timedelta(seconds=max(1, rem_s)))
                    self._notify(TimerListEventType.CREATED, item)
                elif status == "paused" and existing.status == TimerStatus.ACTIVE:
                    existing.paused_remaining = timedelta(seconds=rem_s)
                    existing.finishes_at = None
                    existing.status = TimerStatus.PAUSED
                    self._unschedule(fleet_tid)
                    self._notify(TimerListEventType.PAUSED, existing)
                elif status == "active" and existing.status == TimerStatus.PAUSED:
                    existing.paused_remaining = None
                    existing.status = TimerStatus.ACTIVE
                    self._schedule(existing, now + timedelta(seconds=max(1, rem_s)))
                    self._notify(TimerListEventType.UNPAUSED, existing)

        for tid, item in list(self._timers.items()):
            if tid not in live_fleet_ids and item.status in (TimerStatus.ACTIVE, TimerStatus.PAUSED):
                self._archive(item, TimerStatus.CANCELLED)

        if self.entity_id:
            self.async_write_ha_state()
