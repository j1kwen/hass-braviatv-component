"""Config flow for Bravia TV Custom."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from androidtvremote2 import CannotConnect, ConnectionClosed, InvalidAuth
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import (
    CONF_ADB_PORT,
    CONF_APP_LIST,
    CONF_ENABLE_LOGCAT,
    CONF_PSK,
    CONF_SCAN_INTERVAL,
    CONF_USE_ADB,
    CONF_USE_REMOTE,
    CONF_USE_REST,
    CONF_USE_SSL,
    DEFAULT_ADB_PORT,
    DEFAULT_NAME,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .helpers import async_remote_name_and_mac, create_remote, ensure_remote_cert

_LOGGER = logging.getLogger(__name__)

STEP_USER = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
        vol.Optional(CONF_USE_REMOTE, default=True): bool,
        vol.Optional(CONF_USE_ADB, default=True): bool,
        vol.Optional(CONF_USE_REST, default=True): bool,
        vol.Optional(CONF_PSK, default=""): str,
        vol.Optional(CONF_USE_SSL, default=False): bool,
        vol.Optional(CONF_ADB_PORT, default=DEFAULT_ADB_PORT): int,
        vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
            vol.Coerce(int), vol.Range(min=2)
        ),
    }
)

STEP_PIN = vol.Schema({vol.Required("pin"): str})


class BraviaTVConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Bravia TV Custom."""

    VERSION = 1
    _host: str
    _name: str
    _mac: str
    _data: dict[str, Any]
    _api: Any = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle manual setup."""
        if user_input is not None:
            self._host = user_input[CONF_HOST]
            self._name = user_input.get(CONF_NAME, DEFAULT_NAME)
            self._data = dict(user_input)
            self._mac = "00:00:00:00:00:00"
            if user_input.get(CONF_USE_REMOTE):
                try:
                    self._name, mac = await async_remote_name_and_mac(
                        self.hass, self._host
                    )
                    self._mac = format_mac(mac)
                except (CannotConnect, ConnectionClosed):
                    pass
            await self.async_set_unique_id(self._mac)
            self._abort_if_unique_id_configured()
            if self._data.get(CONF_USE_REMOTE):
                return await self._async_start_pair()
            return self._async_finish()

        return self.async_show_form(step_id="user", data_schema=STEP_USER)

    async def _async_start_pair(self) -> config_entries.ConfigFlowResult:
        """Start Android TV Remote pairing."""
        self._api = create_remote(self.hass, self._host)
        await ensure_remote_cert(self.hass)
        try:
            await self._api.async_start_pairing()
        except (CannotConnect, ConnectionClosed):
            return self.async_abort(reason="cannot_connect")
        return await self.async_step_pair()

    async def async_step_pair(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Enter the PIN shown on the TV."""
        if user_input is not None:
            try:
                await self._api.async_finish_pairing(user_input["pin"])
            except InvalidAuth:
                return self.async_show_form(
                    step_id="pair", data_schema=STEP_PIN, errors={"base": "invalid_auth"}
                )
            except ConnectionClosed:
                return await self._async_start_pair()
            return self._async_finish()
        return self.async_show_form(
            step_id="pair",
            data_schema=STEP_PIN,
            description_placeholders={"name": self._name},
        )

    def _async_finish(self) -> config_entries.ConfigFlowResult:
        """Create the config entry."""
        data = {
            **self._data,
            CONF_HOST: self._host,
            CONF_NAME: self._name,
            "mac": self._mac,
        }
        return self.async_create_entry(title=self._name, data=data)

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> config_entries.ConfigFlowResult:
        """Handle Android TV Remote zeroconf discovery."""
        self._host = discovery_info.host
        self._name = discovery_info.name.removesuffix(
            "._androidtvremote2._tcp.local."
        )
        mac = discovery_info.properties.get("bt") or discovery_info.host
        self._mac = format_mac(mac) if ":" in str(mac) else str(mac)
        await self.async_set_unique_id(self._mac)
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_discover_confirm()

    async def async_step_ssdp(
        self, discovery_info: SsdpServiceInfo
    ) -> config_entries.ConfigFlowResult:
        """Handle Sony Bravia SSDP discovery."""
        self._host = discovery_info.host
        self._name = discovery_info.name or DEFAULT_NAME
        mac = discovery_info.properties.get("mac", self._host)
        self._mac = format_mac(mac) if ":" in str(mac) else str(mac)
        await self.async_set_unique_id(self._mac)
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        self.context["title_placeholders"] = {"name": self._name}
        return await self.async_step_discover_confirm()

    async def async_step_discover_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Confirm a discovered TV and choose transports."""
        if user_input is not None:
            self._data = dict(user_input)
            if user_input.get(CONF_USE_REMOTE):
                return await self._async_start_pair()
            return self._async_finish()
        schema = vol.Schema(
            {
                vol.Optional(CONF_USE_REMOTE, default=True): bool,
                vol.Optional(CONF_USE_ADB, default=True): bool,
                vol.Optional(CONF_USE_REST, default=True): bool,
                vol.Optional(CONF_PSK, default=""): str,
                vol.Optional(CONF_ADB_PORT, default=DEFAULT_ADB_PORT): int,
            }
        )
        return self.async_show_form(
            step_id="discover_confirm",
            data_schema=schema,
            description_placeholders={"name": self._name},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> BraviaTVOptionsFlow:
        """Create the options flow."""
        return BraviaTVOptionsFlow(config_entry)


class BraviaTVOptionsFlow(config_entries.OptionsFlow):
    """Options flow."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self.config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        options = self.config_entry.options
        coordinator = self.config_entry.runtime_data
        current_apps: list[str] = []
        if coordinator is not None:
            current_apps = [
                item["title"]
                for item in coordinator.data.source_map.values()
                if item.get("type") == "app"
            ]
        all_apps = sorted(set(current_apps) | set(options.get(CONF_APP_LIST, [])))
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(vol.Coerce(int), vol.Range(min=2)),
                vol.Optional(
                    CONF_ENABLE_LOGCAT,
                    default=options.get(CONF_ENABLE_LOGCAT, True),
                ): bool,
                vol.Optional(
                    CONF_APP_LIST,
                    default=options.get(CONF_APP_LIST, []),
                ): cv.multi_select(all_apps),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
