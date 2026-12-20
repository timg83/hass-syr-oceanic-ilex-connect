"""Sensor component for Syr Oceanic water filter system via Ilex Connect."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfPressure,
    UnitOfTime,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

if TYPE_CHECKING:
    from . import ILexConfigEntry
from .const import FRENCH_DEGREE_HARDNESS
from .coordinator import ILexDataUpdateCoordinator
from .entity import ILexEntity

_LOGGER = logging.getLogger(__name__)

SENSOR_MAP = [
    {
        "translation_key": "water_pressure",
        "key": "getPRS",
        "unit": UnitOfPressure.BAR,
        "device_class": SensorDeviceClass.PRESSURE,
        "state_class": SensorStateClass.MEASUREMENT,
    },
    {
        "translation_key": "current_flow",
        "key": "getFLO",
        "unit": UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
        "device_class": SensorDeviceClass.VOLUME_FLOW_RATE,
        "state_class": SensorStateClass.MEASUREMENT,
    },
    {
        "translation_key": "remaining_capacity",
        "key": "getRES",
        "unit": UnitOfVolume.LITERS,
        "state_class": SensorStateClass.MEASUREMENT,
    },
    {
        "translation_key": "water_used_today",
        "key": "getTOF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL,
    },
    {
        "translation_key": "water_used_yesterday",
        "key": "getYEF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL,
    },
    {
        "translation_key": "water_used_current_week",
        "key": "getCWF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL,
    },
    {
        "translation_key": "water_used_last_week",
        "key": "getLWF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL,
    },
    {
        "translation_key": "water_used_current_month",
        "key": "getCMF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL,
    },
    {
        "translation_key": "water_used_last_month",
        "key": "getLMF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL,
    },
    {"translation_key": "days_remaining", "key": "getRPD", "unit": UnitOfTime.DAYS},
    {
        "translation_key": "total_usage",
        "key": "getCOF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL_INCREASING,
    },
    {
        "translation_key": "total_usage_hard_water",
        "key": "getUWF",
        "unit": UnitOfVolume.CUBIC_METERS,
        "device_class": SensorDeviceClass.WATER,
        "state_class": SensorStateClass.TOTAL_INCREASING,
    },
    {"translation_key": "last_regeneration", "key": "getLAR"},
    {"translation_key": "normal_regenerations", "key": "getNOR"},
    {"translation_key": "service_regenerations", "key": "getSRE"},
    {"translation_key": "incomplete_regenerations", "key": "getINR"},
    {
        "translation_key": "inbound_water_hardness",
        "key": "getIWH",
        "unit": FRENCH_DEGREE_HARDNESS,
    },
    {
        "translation_key": "outbound_water_hardness",
        "key": "getOWH",
        "unit": FRENCH_DEGREE_HARDNESS,
    },
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ILexConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Syr Oceanic sensors based on a config entry."""
    coordinator: ILexDataUpdateCoordinator = entry.runtime_data
    known_serials: set[str] = set()

    @callback
    def _add_new_devices() -> None:
        """Add sensors for devices that are not known yet."""
        new_serials = set(coordinator.data) - known_serials
        if not new_serials:
            return
        known_serials.update(new_serials)
        _LOGGER.debug("Creating sensors for device(s) %s", sorted(new_serials))
        async_add_entities(
            ILexSensor(coordinator, serial, sensor_def)
            for serial in new_serials
            for sensor_def in SENSOR_MAP
        )

    _add_new_devices()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_devices))


class ILexSensor(ILexEntity, SensorEntity):
    """Representation of a Syr Oceanic sensor."""

    def __init__(
        self,
        coordinator: ILexDataUpdateCoordinator,
        serial: str,
        sensor_def: dict[str, str],
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, serial)
        self.sensor_def = sensor_def
        self._attr_translation_key = sensor_def["translation_key"]
        self._attr_unique_id = f"{serial}_{sensor_def['key']}"
        self._attr_native_unit_of_measurement = sensor_def.get("unit")
        self._attr_device_class = sensor_def.get("device_class")
        self._attr_state_class = sensor_def.get("state_class")
        _LOGGER.debug(
            "Initialized sensor %s for device %s",
            sensor_def["translation_key"],
            serial,
        )

    @property
    def native_value(self) -> StateType:
        """Return the state of the sensor."""
        value = self.live_data.get(self.sensor_def["key"])
        _LOGGER.debug(
            "Sensor %s (%s) reading value: %s",
            self.sensor_def["translation_key"],
            self.sensor_def["key"],
            value,
        )
        if value in (None, ""):
            return None
        # Only convert to float if sensor has a unit (numeric sensor)
        if self.sensor_def.get("unit"):
            try:
                return float(value)
            except (ValueError, TypeError):
                _LOGGER.warning(
                    "Could not convert value %s to float for sensor %s",
                    value,
                    self.sensor_def["translation_key"],
                )
                return None
        return value
