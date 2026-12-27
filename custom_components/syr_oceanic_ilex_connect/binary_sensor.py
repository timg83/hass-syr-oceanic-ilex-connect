"""Binary sensor component for Syr Oceanic water filter system via Ilex Connect."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

if TYPE_CHECKING:
    from . import ILexConfigEntry
from .coordinator import ILexDataUpdateCoordinator
from .entity import ILexEntity

_LOGGER = logging.getLogger(__name__)

# Entities only read the coordinator's data, so updates need no limit.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ILexBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describes a Syr Oceanic binary sensor; key is the field in the live data."""

    is_on_fn: Callable[[Any], bool] = bool
    # The connection sensor shows the coordinator's online flag and stays
    # available while the device is offline.
    connection: bool = False


BINARY_SENSORS: tuple[ILexBinarySensorEntityDescription, ...] = (
    ILexBinarySensorEntityDescription(
        key="status",
        translation_key="connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        connection=True,
    ),
    ILexBinarySensorEntityDescription(
        key="regeneration",
        translation_key="regeneration_active",
        device_class=BinarySensorDeviceClass.RUNNING,
    ),
    ILexBinarySensorEntityDescription(
        key="current_alarm",
        translation_key="alarm_active",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda value: value != "",
    ),
    ILexBinarySensorEntityDescription(
        key="getNET",
        translation_key="network_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda value: value != "",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ILexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Syr Oceanic binary sensors based on a config entry."""
    coordinator: ILexDataUpdateCoordinator = entry.runtime_data
    known_serials: set[str] = set()

    @callback
    def _add_new_devices() -> None:
        """Add binary sensors for devices that are not known yet."""
        new_serials = set(coordinator.data) - known_serials
        if not new_serials:
            return
        known_serials.update(new_serials)
        _LOGGER.debug("Creating binary sensors for device(s) %s", sorted(new_serials))
        async_add_entities(
            ILexBinarySensor(coordinator, serial, description)
            for serial in new_serials
            for description in BINARY_SENSORS
        )

    _add_new_devices()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_devices))


class ILexBinarySensor(ILexEntity, BinarySensorEntity):
    """Representation of a Syr Oceanic binary sensor."""

    entity_description: ILexBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: ILexDataUpdateCoordinator,
        serial: str,
        description: ILexBinarySensorEntityDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, serial)
        self.entity_description = description
        self._attr_unique_id = f"{serial}_{description.key}"
        self._requires_current = not description.connection

    @property
    def is_on(self) -> bool | None:
        """Return true if the binary sensor is on."""
        if self.entity_description.connection:
            return self.device_online
        value = self.live_data.get(self.entity_description.key)
        if value is None:
            # A missing field is unknown, not "on" or "off".
            return None
        return self.entity_description.is_on_fn(value)
