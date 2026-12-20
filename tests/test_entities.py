"""Tests for the sensor and binary sensor entities."""

from datetime import UTC, datetime
from typing import Any

import pytest
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import (
    ATTR_STATE_CLASS,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    STATE_OFF,
    STATE_ON,
    STATE_UNKNOWN,
    EntityCategory,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from .conftest import LIVE_DATA, mock_api

PREFIX = "syr_oceanic_l20"


async def _setup(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    entry: MockConfigEntry,
    live: dict[str, Any] | None = None,
) -> None:
    mock_api(aioclient_mock, live=live)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("entity_id", "state"),
    [
        ("sensor.syr_oceanic_l20_water_pressure", "4.2"),
        ("sensor.syr_oceanic_l20_remaining_capacity", "1500.0"),
        ("sensor.syr_oceanic_l20_remaining_capacity_percentage", "74.0"),
        ("sensor.syr_oceanic_l20_salt_stock", "18.0"),
        ("sensor.syr_oceanic_l20_salt_supply", "20.0"),
        ("sensor.syr_oceanic_l20_water_used_today", "0.12"),
        ("sensor.syr_oceanic_l20_total_usage", "123.4"),
        ("sensor.syr_oceanic_l20_normal_regenerations", "42"),
        ("sensor.syr_oceanic_l20_inbound_water_hardness", "30.0"),
    ],
)
async def test_sensor_states(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_id: str,
    state: str,
) -> None:
    """Test sensors show the live data."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    assert hass.states.get(entity_id).state == state


@pytest.mark.parametrize(
    ("key", "state_class"),
    [
        ("water_used_today", SensorStateClass.TOTAL_INCREASING),
        ("water_used_this_week", SensorStateClass.TOTAL_INCREASING),
        ("water_used_this_month", SensorStateClass.TOTAL_INCREASING),
        ("water_used_yesterday", None),
        ("water_used_last_week", None),
        ("water_used_last_month", None),
        ("total_usage", SensorStateClass.TOTAL_INCREASING),
    ],
)
async def test_water_usage_state_classes(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    key: str,
    state_class: SensorStateClass | None,
) -> None:
    """Test running periods count up and closed periods have no state class."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    state = hass.states.get(f"sensor.{PREFIX}_{key}")
    assert state is not None
    assert state.attributes.get(ATTR_STATE_CLASS) == state_class


async def test_sensor_invalid_number(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a value that is not a number shows as unknown."""
    await _setup(
        hass, aioclient_mock, mock_config_entry, live={**LIVE_DATA, "getPRS": "n/a"}
    )
    assert hass.states.get(f"sensor.{PREFIX}_water_pressure").state == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, {"alarm_active": STATE_OFF, "network_connected": STATE_ON,
              "regeneration_active": STATE_OFF, "connected": STATE_ON}),
        ({"current_alarm": "Salt low", "regeneration": True},
         {"alarm_active": STATE_ON, "regeneration_active": STATE_ON}),
        ({"getNET": ""}, {"network_connected": STATE_OFF}),
    ],
)
async def test_binary_sensor_states(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    changes: dict[str, Any],
    expected: dict[str, str],
) -> None:
    """Test binary sensors follow the live data."""
    await _setup(hass, aioclient_mock, mock_config_entry, live={**LIVE_DATA, **changes})
    for key, state in expected.items():
        assert hass.states.get(f"binary_sensor.{PREFIX}_{key}").state == state, key


async def test_binary_sensor_missing_field(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a field missing from the live data is unknown, not on."""
    live = {
        k: v
        for k, v in LIVE_DATA.items()
        if k not in ("current_alarm", "getNET", "regeneration")
    }
    await _setup(hass, aioclient_mock, mock_config_entry, live=live)
    for key in ("alarm_active", "network_connected", "regeneration_active"):
        assert hass.states.get(f"binary_sensor.{PREFIX}_{key}").state == STATE_UNKNOWN


async def test_last_regeneration_timestamp(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the last regeneration is a timestamp in Home Assistant's time zone."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    expected = datetime(2026, 12, 13, 3, 54, 45, tzinfo=dt_util.get_default_time_zone())
    state = hass.states.get(f"sensor.{PREFIX}_last_regeneration")
    assert state.state == expected.astimezone(UTC).isoformat()
    assert state.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.TIMESTAMP


async def test_last_regeneration_unknown_format(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a last regeneration in another format shows as unknown."""
    await _setup(
        hass, aioclient_mock, mock_config_entry, live={**LIVE_DATA, "getLAR": "never"}
    )
    assert hass.states.get(f"sensor.{PREFIX}_last_regeneration").state == STATE_UNKNOWN


@pytest.mark.parametrize(
    ("entity_id", "device_class", "entity_category"),
    [
        ("sensor.syr_oceanic_l20_remaining_capacity", SensorDeviceClass.VOLUME_STORAGE, None),
        ("sensor.syr_oceanic_l20_days_remaining", SensorDeviceClass.DURATION, None),
        ("sensor.syr_oceanic_l20_salt_stock", SensorDeviceClass.WEIGHT, None),
        ("sensor.syr_oceanic_l20_salt_supply", SensorDeviceClass.DURATION, None),
        ("sensor.syr_oceanic_l20_normal_regenerations", None, EntityCategory.DIAGNOSTIC),
        ("sensor.syr_oceanic_l20_service_regenerations", None, EntityCategory.DIAGNOSTIC),
        ("sensor.syr_oceanic_l20_incomplete_regenerations", None, EntityCategory.DIAGNOSTIC),
        ("binary_sensor.syr_oceanic_l20_connected", BinarySensorDeviceClass.CONNECTIVITY, EntityCategory.DIAGNOSTIC),
        ("binary_sensor.syr_oceanic_l20_network_connected", BinarySensorDeviceClass.CONNECTIVITY, EntityCategory.DIAGNOSTIC),
        ("binary_sensor.syr_oceanic_l20_alarm_active", BinarySensorDeviceClass.PROBLEM, None),
        ("binary_sensor.syr_oceanic_l20_regeneration_active", BinarySensorDeviceClass.RUNNING, None),
    ],
)
async def test_device_classes_and_categories(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    entity_id: str,
    device_class: str | None,
    entity_category: EntityCategory | None,
) -> None:
    """Test the device class and entity category of the entities."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    entry = entity_registry.async_get(entity_id)
    assert entry is not None
    assert entry.original_device_class == device_class
    assert entry.entity_category == entity_category


async def test_regeneration_counters_are_numbers(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the regeneration counters are whole numbers with statistics."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    state = hass.states.get(f"sensor.{PREFIX}_incomplete_regenerations")
    assert state.state == "0"
    assert state.attributes[ATTR_STATE_CLASS] == SensorStateClass.TOTAL_INCREASING
