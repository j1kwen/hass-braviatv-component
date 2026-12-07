"""Remote control support for Bravia TV Custom."""

from __future__ import annotations

from homeassistant.components.remote import RemoteEntity, RemoteEntityFeature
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

    _attr_supported_features = (
        RemoteEntityFeature.SEND_COMMAND
        | RemoteEntityFeature.TURN_ON
        | RemoteEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the remote."""
        super().__init__(coordinator, "remote")
        self._attr_name = None

    @property
    def is_on(self) -> bool:
        """Return whether the TV is on."""
        return self.coordinator.data.is_on

    async def async_turn_on(self, **kwargs) -> None:
        """Turn on the TV."""
        await self.coordinator.async_turn_on()

    async def async_turn_off(self, **kwargs) -> None:
        """Turn off the TV."""
        await self.coordinator.async_turn_off()

    async def async_send_command(self, command: list[str], **kwargs) -> None:
        """Send one or more keys."""
        repeats = int(kwargs.get("repeat", 1))
        for _ in range(repeats):
            for key in command:
                await self.coordinator.async_send_key(key)
