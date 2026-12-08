"""Config flow for Echo Time Clock."""
from __future__ import annotations

import asyncio
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components.zeroconf import ZeroconfServiceInfo
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    CONF_ESPHOME_KEY,
    CONF_ESPHOME_PORT,
    CONF_SCAN_INTERVAL,
    DEFAULT_ESPHOME_PORT,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)


class EchoTimeConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Echo Time Clock."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            name = user_input[CONF_NAME].strip() or f"Echo Time ({host})"
            scan_interval = int(user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))

            await self.async_set_unique_id(f"{host}:{port}")
            self._abort_if_unique_id_configured()

            session = async_get_clientsession(self.hass)
            url = f"http://{host}:{port}/api/state"
            try:
                async with asyncio.timeout(6):
                    async with session.get(url) as resp:
                        if resp.status != 200:
                            errors["base"] = "cannot_connect"
                        else:
                            data = await resp.json(content_type=None)
                            if data.get("status") != "ok":
                                errors["base"] = "invalid_response"
            except (aiohttp.ClientError, TimeoutError, ValueError):
                errors["base"] = "cannot_connect"

            if not errors:
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_NAME: name,
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_SCAN_INTERVAL: scan_interval,
                        CONF_ESPHOME_KEY: str(user_input.get(CONF_ESPHOME_KEY, "")).strip(),
                        CONF_ESPHOME_PORT: int(user_input.get(CONF_ESPHOME_PORT, DEFAULT_ESPHOME_PORT)),
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default="Bedroom Clock"): str,
                vol.Required(CONF_HOST): str,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    int, vol.Range(min=3, max=120)
                ),
                vol.Optional(CONF_ESPHOME_KEY, default=""): str,
                vol.Optional(CONF_ESPHOME_PORT, default=DEFAULT_ESPHOME_PORT): int,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> config_entries.ConfigFlowResult:
        """Auto-discover Echo Time tablets broadcasting _echotime._tcp.local."""
        host = str(discovery_info.host)
        port = int(discovery_info.port or DEFAULT_PORT)
        raw_name = discovery_info.name.split(".")[0].replace("EchoTime-", "").strip()
        self._discovered_host = host
        self._discovered_port = port
        self._discovered_name = f"Echo Time {raw_name}" if raw_name else f"Echo Time ({host})"

        await self.async_set_unique_id(f"{host}:{port}")
        self._abort_if_unique_id_configured()

        self.context["title_placeholders"] = {"name": self._discovered_name}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Confirm adding an auto-discovered Echo Time tablet."""
        if user_input is not None:
            name = user_input.get(CONF_NAME, self._discovered_name).strip() or self._discovered_name
            return self.async_create_entry(
                title=name,
                data={
                    CONF_NAME: name,
                    CONF_HOST: self._discovered_host,
                    CONF_PORT: self._discovered_port,
                    CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
                    CONF_ESPHOME_KEY: str(user_input.get(CONF_ESPHOME_KEY, "")).strip(),
                    CONF_ESPHOME_PORT: int(user_input.get(CONF_ESPHOME_PORT, DEFAULT_ESPHOME_PORT)),
                },
            )
        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=self._discovered_name): str,
                vol.Optional(CONF_ESPHOME_KEY, default=""): str,
                vol.Optional(CONF_ESPHOME_PORT, default=DEFAULT_ESPHOME_PORT): int,
            }
        )
        return self.async_show_form(
            step_id="zeroconf_confirm",
            data_schema=schema,
            description_placeholders={"name": self._discovered_name, "host": self._discovered_host},
        )
