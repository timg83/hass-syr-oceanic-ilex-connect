"""Base entity for Syr Oceanic i-Lex Connect."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ILexDataUpdateCoordinator


class ILexEntity(CoordinatorEntity[ILexDataUpdateCoordinator]):
    """Common base for Syr Oceanic entities.

    The entity is only available while the coordinator holds data for its
    device, so a device that drops out of the API response turns its entities
    unavailable instead of raising a KeyError.
    """

    _attr_has_entity_name = True

    def __init__(self, coordinator: ILexDataUpdateCoordinator, serial: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.serial = serial
        meta = coordinator.data[serial]["meta"]
        live = coordinator.data[serial]["live"]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, serial)},
            name=f"Syr Oceanic {meta['dtype']}",
            manufacturer="Syr / Oceanic",
            model=meta["dtype"],
            sw_version=live.get("firmware_version"),
        )

    @property
    def available(self) -> bool:
        """Return True if the coordinator has data for this device."""
        return super().available and self.serial in self.coordinator.data

    @property
    def live_data(self) -> dict[str, Any]:
        """Return the live data of this device, empty if there is none."""
        device = self.coordinator.data.get(self.serial)
        return device["live"] if device else {}
