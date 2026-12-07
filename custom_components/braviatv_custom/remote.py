"""Remote control support for Bravia TV Custom."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import (
    DEFAULT_DELAY_SECS,
    DEFAULT_NUM_REPEATS,
    RemoteEntity,
    RemoteServiceArgument,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import BraviaTVCoordinator
from .entity import BraviaTVEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the remote entity."""
    coordinator: BraviaTVCoordinator = entry.runtime_data
    async_add_entities([BraviaTVRemote(coordinator)])


class BraviaTVRemote(BraviaTVEntity, RemoteEntity):
    """Send keys over Android TV Remote, REST or ADB."""

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the remote."""
        super().__init__(coordinator, "remote")
        self._attr_name = None

    @property
    def is_on(self) -> bool:
        """Return whether the TV is on."""
        return self.coordinator.data.is_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the TV."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the TV."""
        await self.coordinator.async_turn_off()

    async def async_send_command(
        self, command: Iterable[str], **kwargs: Any
    ) -> None:
        """Send one or more keys."""
        repeats = int(kwargs.get(RemoteServiceArgument.NUM_REPEATS, DEFAULT_NUM_REPEATS))
        delay = float(kwargs.get(RemoteServiceArgument.DELAY_SECS, DEFAULT_DELAY_SECS))
        for _ in range(repeats):
            for key in command:
                await self.coordinator.async_send_key(key)
                if delay:
                    await asyncio.sleep(delay)
