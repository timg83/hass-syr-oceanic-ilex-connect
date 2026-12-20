"""Sensor component for Syr Oceanic water filter system via Ilex Connect."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfMass,
    UnitOfPressure,
    UnitOfTime,
    UnitOfVolume,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from . import ILexConfigEntry
from .const import FRENCH_DEGREE_HARDNESS
from .coordinator import ILexDataUpdateCoordinator
from .entity import ILexEntity

_LOGGER = logging.getLogger(__name__)

# Entities only read the coordinator's data, so updates need no limit.
PARALLEL_UPDATES = 0

# The device reports local time, e.g. "03:54:45 13.12.2026".
_TIMESTAMP_FORMAT = "%H:%M:%S %d.%m.%Y"


def _to_float(value: Any) -> float:
    return float(value)


def _to_int(value: Any) -> int:
    return int(float(value))


def _to_timestamp(value: Any) -> datetime:
    return datetime.strptime(str(value), _TIMESTAMP_FORMAT).replace(
        tzinfo=dt_util.get_default_time_zone()
    )


@dataclass(frozen=True, kw_only=True)
class ILexSensorEntityDescription(SensorEntityDescription):
    """Describes a Syr Oceanic sensor; key is the field in the live data."""

    value_fn: Callable[[Any], StateType | datetime] = _to_float


def _water(key: str, translation_key: str, **kwargs: Any) -> ILexSensorEntityDescription:
    return ILexSensorEntityDescription(
        key=key,
        translation_key=translation_key,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        device_class=SensorDeviceClass.WATER,
        **kwargs,
    )


def _regenerations(key: str, translation_key: str) -> ILexSensorEntityDescription:
    return ILexSensorEntityDescription(
        key=key,
        translation_key=translation_key,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_to_int,
    )


SENSORS: tuple[ILexSensorEntityDescription, ...] = (
    ILexSensorEntityDescription(
        key="getPRS",
        translation_key="water_pressure",
        native_unit_of_measurement=UnitOfPressure.BAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ILexSensorEntityDescription(
        key="getFLO",
        translation_key="current_flow",
        native_unit_of_measurement=UnitOfVolumeFlowRate.LITERS_PER_MINUTE,
        device_class=SensorDeviceClass.VOLUME_FLOW_RATE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ILexSensorEntityDescription(
        key="getRES",
        translation_key="remaining_capacity",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    # The keys ending in 1 belong to the first (on a single unit: only) bottle.
    ILexSensorEntityDescription(
        key="getCS1",
        translation_key="remaining_capacity_percentage",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ILexSensorEntityDescription(
        key="getSV1",
        translation_key="salt_stock",
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
        device_class=SensorDeviceClass.WEIGHT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    ILexSensorEntityDescription(
        key="getSS1",
        translation_key="salt_supply",
        native_unit_of_measurement=UnitOfTime.WEEKS,
        device_class=SensorDeviceClass.DURATION,
    ),
    # Running periods count up and reset; closed periods are a fixed figure
    # that changes once per period, so they get no state class.
    _water("getTOF", "water_used_today", state_class=SensorStateClass.TOTAL_INCREASING),
    _water("getYEF", "water_used_yesterday"),
    _water(
        "getCWF",
        "water_used_current_week",
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    _water("getLWF", "water_used_last_week"),
    _water(
        "getCMF",
        "water_used_current_month",
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    _water("getLMF", "water_used_last_month"),
    ILexSensorEntityDescription(
        key="getRPD",
        translation_key="days_remaining",
        native_unit_of_measurement=UnitOfTime.DAYS,
        device_class=SensorDeviceClass.DURATION,
    ),
    _water("getCOF", "total_usage", state_class=SensorStateClass.TOTAL_INCREASING),
    _water(
        "getUWF",
        "total_usage_hard_water",
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    ILexSensorEntityDescription(
        key="getLAR",
        translation_key="last_regeneration",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_to_timestamp,
    ),
    _regenerations("getNOR", "normal_regenerations"),
    _regenerations("getSRE", "service_regenerations"),
    _regenerations("getINR", "incomplete_regenerations"),
    ILexSensorEntityDescription(
        key="getIWH",
        translation_key="inbound_water_hardness",
        native_unit_of_measurement=FRENCH_DEGREE_HARDNESS,
    ),
    ILexSensorEntityDescription(
        key="getOWH",
        translation_key="outbound_water_hardness",
        native_unit_of_measurement=FRENCH_DEGREE_HARDNESS,
    ),
)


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
            ILexSensor(coordinator, serial, description)
            for serial in new_serials
            for description in SENSORS
        )

    _add_new_devices()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_devices))


class ILexSensor(ILexEntity, SensorEntity):
    """Representation of a Syr Oceanic sensor."""

    entity_description: ILexSensorEntityDescription

    def __init__(
        self,
        coordinator: ILexDataUpdateCoordinator,
        serial: str,
        description: ILexSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, serial)
        self.entity_description = description
        self._attr_unique_id = f"{serial}_{description.key}"

    @property
    def native_value(self) -> StateType | datetime:
        """Return the state of the sensor."""
        value = self.live_data.get(self.entity_description.key)
        if value in (None, ""):
            return None
        try:
            return self.entity_description.value_fn(value)
        except (ValueError, TypeError):
            _LOGGER.debug(
                "Could not convert value %r of sensor %s",
                value,
                self.entity_description.translation_key,
            )
            return None
