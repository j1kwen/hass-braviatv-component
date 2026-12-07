"""Base entity for Bravia TV Custom."""

from __future__ import annotations

from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import BraviaTVCoordinator


class BraviaTVEntity(CoordinatorEntity[BraviaTVCoordinator]):
    """Common entity for the integration."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BraviaTVCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id or entry.entry_id}_{key}"
        name = entry.data.get("name", "Sony Bravia TV")
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name=name,
            manufacturer="Sony",
            model=coordinator.data.model,
            sw_version=coordinator.data.firmware,
        )
