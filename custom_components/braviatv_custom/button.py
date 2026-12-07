"""Buttons for Bravia TV Custom."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
    """Set up buttons."""
    coordinator: BraviaTVCoordinator = entry.runtime_data
    async_add_entities(
        [RebootButton(coordinator), TerminateAppsButton(coordinator)]
    )


class RebootButton(BraviaTVEntity, ButtonEntity):
    """Reboot the TV via REST."""

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "reboot")
        self._attr_name = "Restart"

    async def async_press(self) -> None:
        """Restart."""
        await self.coordinator.async_reboot()


class TerminateAppsButton(BraviaTVEntity, ButtonEntity):
    """Terminate all apps via REST."""

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "terminate_apps")
        self._attr_name = "Close all apps"

    async def async_press(self) -> None:
        """Terminate apps."""
        await self.coordinator.async_terminate_apps()
