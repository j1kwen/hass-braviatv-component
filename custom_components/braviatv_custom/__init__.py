"""The Sony Bravia TV (Custom) integration."""

from __future__ import annotations

import logging

from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant

from .const import CONF_USE_ADB, CONF_USE_REMOTE, DOMAIN, PLATFORMS
from .coordinator import BraviaTVCoordinator
from .helpers import create_adb, create_remote

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry) -> bool:
    """Set up Bravia TV Custom from a config entry."""
    from .helpers import ensure_remote_cert

    if entry.data.get(CONF_USE_REMOTE, True):
        await ensure_remote_cert(hass)
    remote = (
        create_remote(hass, entry.data["host"])
        if entry.data.get(CONF_USE_REMOTE, True)
        else None
    )
    adb = (
        create_adb(
            hass,
            entry.data["host"],
            int(entry.data.get("adb_port", 5555)),
        )
        if entry.data.get(CONF_USE_ADB, True)
        else None
    )
    coordinator = BraviaTVCoordinator(hass, entry, remote, adb)
    await coordinator.async_connect()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(
        entry, [Platform(platform) for platform in PLATFORMS]
    )

    async def _on_stop(event) -> None:
        await coordinator.async_disconnect()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop)
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry) -> bool:
    """Unload a config entry."""
    coordinator: BraviaTVCoordinator = entry.runtime_data
    await coordinator.async_disconnect()
    return await hass.config_entries.async_unload_platforms(
        entry, [Platform(platform) for platform in PLATFORMS]
    )


async def async_migrate_entry(hass: HomeAssistant, entry) -> bool:
    """Migrate old config entries."""
    return True
