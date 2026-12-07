"""Picture mode select for Bravia TV Custom."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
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
    """Set up the picture mode select."""
    coordinator: BraviaTVCoordinator = entry.runtime_data
    if coordinator.use_rest:
        async_add_entities([PictureModeSelect(coordinator)])


class PictureModeSelect(BraviaTVEntity, SelectEntity):
    """Picture mode exposed by Sony REST IP Control."""

    _attr_icon = "mdi:television-image"

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the select."""
        super().__init__(coordinator, "picture_mode")
        self._attr_name = "Picture mode"

    @property
    def current_option(self) -> str | None:
        """Return current picture mode."""
        return self.coordinator.data.picture_mode

    @property
    def options(self) -> list[str]:
        """Return available picture modes."""
        return self.coordinator.data.picture_options

    async def async_select_option(self, option: str) -> None:
        """Set picture mode."""
        await self.coordinator.async_set_picture_setting("pictureMode", option)
        self.coordinator.data.picture_mode = option
        self.async_write_ha_state()
