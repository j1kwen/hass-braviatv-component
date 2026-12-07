"""Sensors for Bravia TV Custom."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import SIGNAL_STRENGTH_DECIBELS_MILLIWATT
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
    """Set up sensors."""
    coordinator: BraviaTVCoordinator = entry.runtime_data
    async_add_entities(
        [
            ConnectionSensor(coordinator),
            CurrentAppSensor(coordinator),
            WifiRssiSensor(coordinator),
        ]
    )


class ConnectionSensor(BraviaTVEntity, SensorEntity):
    """Which transport is currently providing state."""

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "connection")
        self._attr_name = "Connection"
        self._attr_icon = "mdi:lan-connect"

    @property
    def native_value(self) -> str:
        """Return the active transport."""
        data = self.coordinator.data
        if data.remote_available:
            return "remote"
        if data.adb_available:
            return "adb"
        if data.rest_available:
            return "rest"
        return "unavailable"

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Return transport details."""
        data = self.coordinator.data
        return {
            "remote": str(data.remote_available),
            "adb": str(data.adb_available),
            "rest": str(data.rest_available),
            "reason": data.connection_reason,
        }


class CurrentAppSensor(BraviaTVEntity, SensorEntity):
    """Foreground app reported by remote protocol or ADB."""

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "current_app")
        self._attr_name = "Current app"
        self._attr_icon = "mdi:application"

    @property
    def native_value(self) -> str | None:
        """Return the app name."""
        return self.coordinator.data.app_name

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Return the package id."""
        return {"app_id": self.coordinator.data.app_id}


class WifiRssiSensor(BraviaTVEntity, SensorEntity):
    """Wi-Fi signal strength from ADB."""

    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: BraviaTVCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "wifi_rssi")
        self._attr_name = "Wi-Fi signal"

    @property
    def native_value(self) -> int | None:
        """Return RSSI."""
        return self.coordinator.data.wifi_rssi

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Return SSID."""
        return {"ssid": self.coordinator.data.wifi_ssid}
