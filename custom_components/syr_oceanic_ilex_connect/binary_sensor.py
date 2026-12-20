"""Binary sensor component for Syr Oceanic water filter system via Ilex Connect."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

if TYPE_CHECKING:
    from . import ILexConfigEntry
from .coordinator import ILexDataUpdateCoordinator
from .entity import ILexEntity

_LOGGER = logging.getLogger(__name__)


# Entities only read the coordinator's data, so updates need no limit.
PARALLEL_UPDATES = 0


def _check_bool(value: Any) -> bool:
    """Check if value is truthy."""
    return bool(value)


def _check_not_empty(value: str) -> bool:
    """Check if value is not empty."""
    return value != ""


BINARY_MAP: list[dict[str, Any]] = [
    # Stays available while the device is offline; its state is the
    # coordinator's online flag.
    {"translation_key": "connected", "key": "status", "connection": True},
    {
        "translation_key": "regeneration_active",
        "key": "regeneration",
        "check": _check_bool,
    },
    {
        "translation_key": "alarm_active",
        "key": "current_alarm",
        "check": _check_not_empty,
    },
    {
        "translation_key": "network_connected",
        "key": "getNET",
        "check": _check_not_empty,
    },
]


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
            ILexBinarySensor(coordinator, serial, bin_def)
            for serial in new_serials
            for bin_def in BINARY_MAP
        )

    _add_new_devices()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_devices))


class ILexBinarySensor(ILexEntity, BinarySensorEntity):
    """Representation of a Syr Oceanic binary sensor."""

    def __init__(
        self,
        coordinator: ILexDataUpdateCoordinator,
        serial: str,
        bin_def: dict[str, Any],
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, serial)
        self.bin_def = bin_def
        self._attr_translation_key = str(bin_def["translation_key"])
        self._attr_unique_id = f"{serial}_{bin_def['key']}"
        self._is_connection = bool(bin_def.get("connection"))
        self._requires_online = not self._is_connection
        _LOGGER.debug(
            "Initialized binary sensor %s for device %s",
            bin_def["translation_key"],
            serial,
        )

    @property
    def is_on(self) -> bool | None:
        """Return true if the binary sensor is on."""
        if self._is_connection:
            return self.device_online
        value = self.live_data.get(self.bin_def["key"])
        if value is None:
            # A missing field is unknown, not "on" or "off".
            return None
        check_func = self.bin_def["check"]
        if callable(check_func):
            result = check_func(value)
            _LOGGER.debug(
                "Binary sensor %s (%s) value: %s -> %s",
                self.bin_def["translation_key"],
                self.bin_def["key"],
                value,
                result,
            )
            return result
        return None
