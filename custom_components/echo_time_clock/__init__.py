"""Echo Time Clock Home Assistant integration."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_ESPHOME_KEY,
    CONF_ESPHOME_PORT,
    CONF_SCAN_INTERVAL,
    DAY_NAME_TO_CALENDAR,
    DEFAULT_ESPHOME_PORT,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    SERVICE_ADD_TIMER_TIME,
    SERVICE_ANNOUNCE,
    SERVICE_CANCEL_TIMER,
    SERVICE_DISMISS_ALARM,
    SERVICE_PAIR_ESPHOME,
    SERVICE_PAUSE_TIMER,
    SERVICE_PUSH_UPDATE,
    SERVICE_RING_ALARM,
    SERVICE_SET_ALARM,
    SERVICE_SET_VOICE_STATE,
    SERVICE_SNOOZE_ALARM,
    SERVICE_START_SUNRISE,
    SERVICE_START_TIMER,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.NUMBER,
]
if hasattr(Platform, "TIMER_LIST"):
    PLATFORMS.append(Platform.TIMER_LIST)


class EchoTimeCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinator polling GET /api/state on an Echo Time Clock tablet."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.host: str = entry.data[CONF_HOST]
        self.port: int = int(entry.data.get(CONF_PORT, DEFAULT_PORT))
        self.device_name: str = entry.data.get(CONF_NAME, entry.title)
        self.base_url = f"http://{self.host}:{self.port}"
        self._session = async_get_clientsession(hass)

        interval = int(entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.host}_{self.port}",
            update_interval=timedelta(seconds=interval),
        )

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self.host}:{self.port}")},
            name=self.device_name,
            manufacturer="Echo Time Clock",
            model="Android Smart Clock",
            configuration_url=f"{self.base_url}/api/state",
        )

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            async with asyncio.timeout(6):
                async with self._session.get(f"{self.base_url}/api/state") as resp:
                    if resp.status != 200:
                        raise UpdateFailed(f"HTTP {resp.status} from {self.base_url}")
                    return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise UpdateFailed(f"Error talking to {self.base_url}: {err}") from err

    async def async_post(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """Send a POST command to the Echo Time Clock REST API and refresh state."""
        url = f"{self.base_url}{path}"
        async with asyncio.timeout(6):
            async with self._session.post(url, json=payload or {}) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    raise UpdateFailed(f"Command {path} failed ({resp.status}): {data}")
        await self.async_request_refresh()
        return data


def _resolve_coordinators(hass: HomeAssistant, call: ServiceCall) -> list[EchoTimeCoordinator]:
    """Return target coordinators based on device_id/entry_id, or all configured clocks."""
    domain_data: dict[str, EchoTimeCoordinator] = hass.data.get(DOMAIN, {})
    target_entry_ids: set[str] = set()

    if entry_id := call.data.get("entry_id"):
        target_entry_ids.add(str(entry_id))

    device_ids = call.data.get("device_id")
    if isinstance(device_ids, str):
        device_ids = [device_ids]
    if device_ids:
        dev_reg = dr.async_get(hass)
        for did in device_ids:
            dev = dev_reg.async_get(did)
            if dev:
                target_entry_ids.update(dev.config_entries)

    if target_entry_ids:
        return [c for eid, c in domain_data.items() if eid in target_entry_ids]
    return list(domain_data.values())


async def async_pair_esphome_device(
    hass: HomeAssistant,
    host: str,
    noise_psk: str,
    port: int = DEFAULT_ESPHOME_PORT,
) -> bool:
    """Programmatically pair a matching Kiosk Satellite ESPHome device using its encryption key."""
    key = noise_psk.strip()
    if not host or not key:
        return False
    try:
        result = await hass.config_entries.flow.async_init(
            "esphome",
            context={"source": "user"},
            data={"host": host, "port": int(port)},
        )
        flow_id = result.get("flow_id")
        if result.get("type") == "form" and flow_id:
            result = await hass.config_entries.flow.async_configure(
                flow_id,
                {"noise_psk": key},
            )
        if result.get("type") == "create_entry":
            _LOGGER.info("Paired ESPHome satellite at %s:%s", host, port)
            return True
        if result.get("type") == "abort" and result.get("reason") == "already_configured":
            _LOGGER.info("ESPHome satellite at %s:%s is already configured", host, port)
            return True
        _LOGGER.warning("ESPHome pairing for %s:%s ended with: %s", host, port, result)
        return False
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("ESPHome pairing failed for %s:%s: %s", host, port, err)
        return False


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_START_TIMER):
        return

    async def handle_start_timer(call: ServiceCall) -> None:
        payload = {
            "seconds": int(call.data["seconds"]),
            "label": str(call.data.get("label", "Timer")),
        }
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/timer/start", payload)

    async def handle_pause_timer(call: ServiceCall) -> None:
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/timer/pause")

    async def handle_add_timer_time(call: ServiceCall) -> None:
        payload = {"seconds": int(call.data.get("seconds", 60))}
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/timer/add", payload)

    async def handle_cancel_timer(call: ServiceCall) -> None:
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/timer/cancel")

    async def handle_set_alarm(call: ServiceCall) -> None:
        raw_days = call.data.get("repeat_days") or []
        repeat_days = [
            DAY_NAME_TO_CALENDAR[str(d).lower()]
            for d in raw_days
            if str(d).lower() in DAY_NAME_TO_CALENDAR
        ]
        payload = {
            "hour": int(call.data["hour"]),
            "minute": int(call.data["minute"]),
            "label": str(call.data.get("label", "Wake Up")),
            "enabled": bool(call.data.get("enabled", True)),
            "repeat_days": repeat_days,
            "sunrise_enabled": bool(call.data.get("sunrise_enabled", True)),
        }
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/alarm/set", payload)

    async def handle_ring_alarm(call: ServiceCall) -> None:
        payload = {"label": str(call.data.get("label", "Sunrise Alarm"))}
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/alarm/ring", payload)

    async def handle_dismiss_alarm(call: ServiceCall) -> None:
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/alarm/dismiss")

    async def handle_snooze_alarm(call: ServiceCall) -> None:
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/alarm/snooze")

    async def handle_start_sunrise(call: ServiceCall) -> None:
        payload: dict[str, Any] = {}
        if call.data.get("stop"):
            payload["stop"] = True
        elif "duration_sec" in call.data:
            payload["duration_sec"] = int(call.data["duration_sec"])
        elif "progress" in call.data:
            payload["progress"] = float(call.data["progress"])
        else:
            payload["duration_sec"] = 900
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/sunrise", payload)

    async def handle_announce(call: ServiceCall) -> None:
        payload = {
            "text": str(call.data["text"]),
            "duration_sec": int(call.data.get("duration_sec", 8)),
        }
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/announce", payload)

    async def handle_set_voice_state(call: ServiceCall) -> None:
        payload = {
            "phase": str(call.data.get("phase", "IDLE")),
            "transcript": str(call.data.get("transcript", "")),
            "response": str(call.data.get("response", "")),
        }
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/voice", payload)

    async def handle_push_update(call: ServiceCall) -> None:
        payload = {
            "version_name": str(call.data["version_name"]),
            "apk_url": str(call.data["apk_url"]),
            "notes": str(call.data.get("notes", "Tap Install to update Echo Time.")),
        }
        for coord in _resolve_coordinators(hass, call):
            await coord.async_post("/api/update", payload)

    async def handle_pair_esphome(call: ServiceCall) -> None:
        key = str(call.data["noise_psk"]).strip()
        port = int(call.data.get("port", DEFAULT_ESPHOME_PORT))
        for coord in _resolve_coordinators(hass, call):
            await async_pair_esphome_device(hass, coord.host, key, port)

    base_target = {
        vol.Optional("device_id"): vol.Any(cv.string, [cv.string]),
        vol.Optional("entry_id"): cv.string,
    }

    hass.services.async_register(
        DOMAIN,
        SERVICE_START_TIMER,
        handle_start_timer,
        schema=vol.Schema({**base_target, vol.Required("seconds"): vol.All(int, vol.Range(min=1, max=86400)), vol.Optional("label", default="Timer"): cv.string}),
    )
    hass.services.async_register(DOMAIN, SERVICE_PAUSE_TIMER, handle_pause_timer, schema=vol.Schema(base_target))
    hass.services.async_register(
        DOMAIN,
        SERVICE_ADD_TIMER_TIME,
        handle_add_timer_time,
        schema=vol.Schema({**base_target, vol.Optional("seconds", default=60): vol.All(int, vol.Range(min=1, max=3600))}),
    )
    hass.services.async_register(DOMAIN, SERVICE_CANCEL_TIMER, handle_cancel_timer, schema=vol.Schema(base_target))
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_ALARM,
        handle_set_alarm,
        schema=vol.Schema({
            **base_target,
            vol.Required("hour"): vol.All(int, vol.Range(min=0, max=23)),
            vol.Required("minute"): vol.All(int, vol.Range(min=0, max=59)),
            vol.Optional("label", default="Wake Up"): cv.string,
            vol.Optional("enabled", default=True): cv.boolean,
            vol.Optional("repeat_days", default=[]): [vol.In(list(DAY_NAME_TO_CALENDAR.keys()))],
            vol.Optional("sunrise_enabled", default=True): cv.boolean,
        }),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RING_ALARM,
        handle_ring_alarm,
        schema=vol.Schema({**base_target, vol.Optional("label", default="Sunrise Alarm"): cv.string}),
    )
    hass.services.async_register(DOMAIN, SERVICE_DISMISS_ALARM, handle_dismiss_alarm, schema=vol.Schema(base_target))
    hass.services.async_register(DOMAIN, SERVICE_SNOOZE_ALARM, handle_snooze_alarm, schema=vol.Schema(base_target))
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_SUNRISE,
        handle_start_sunrise,
        schema=vol.Schema({
            **base_target,
            vol.Optional("duration_sec"): vol.All(int, vol.Range(min=5, max=3600)),
            vol.Optional("progress"): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=1.0)),
            vol.Optional("stop", default=False): cv.boolean,
        }),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_ANNOUNCE,
        handle_announce,
        schema=vol.Schema({
            **base_target,
            vol.Required("text"): cv.string,
            vol.Optional("duration_sec", default=8): vol.All(int, vol.Range(min=2, max=60)),
        }),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_VOICE_STATE,
        handle_set_voice_state,
        schema=vol.Schema({
            **base_target,
            vol.Required("phase"): vol.In(["IDLE", "LISTENING", "PROCESSING", "RESPONDING", "ANNOUNCEMENT"]),
            vol.Optional("transcript", default=""): cv.string,
            vol.Optional("response", default=""): cv.string,
        }),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PUSH_UPDATE,
        handle_push_update,
        schema=vol.Schema({
            **base_target,
            vol.Required("version_name"): cv.string,
            vol.Required("apk_url"): cv.string,
            vol.Optional("notes", default="Tap Install to update Echo Time."): cv.string,
        }),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PAIR_ESPHOME,
        handle_pair_esphome,
        schema=vol.Schema({
            **base_target,
            vol.Required("noise_psk"): cv.string,
            vol.Optional("port", default=DEFAULT_ESPHOME_PORT): vol.All(int, vol.Range(min=1, max=65535)),
        }),
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Echo Time Clock from a config entry."""
    coordinator = EchoTimeCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    _register_services(hass)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # If an ESPHome encryption key was supplied during setup, pair the companion satellite automatically
    esphome_key = str(entry.data.get(CONF_ESPHOME_KEY, "")).strip()
    if esphome_key:
        esphome_port = int(entry.data.get(CONF_ESPHOME_PORT, DEFAULT_ESPHOME_PORT))
        hass.async_create_task(
            async_pair_esphome_device(hass, coordinator.host, esphome_key, esphome_port)
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok
