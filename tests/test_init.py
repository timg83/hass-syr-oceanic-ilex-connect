"""Tests for setting up and unloading the integration."""

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.syr_oceanic_ilex_connect import (
    async_remove_config_entry_device,
)
from custom_components.syr_oceanic_ilex_connect.const import DOMAIN

from .conftest import DEVICES_URL, LIVE_URL, LOGIN_URL, SERIAL


async def test_setup_and_unload(
    hass: HomeAssistant, api: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    """Test the entry sets up its device and unloads."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, SERIAL), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.name == "Syr Oceanic L20"
    assert device.model == "L20"
    assert device.sw_version == "2.1"

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize("status", [401, 403])
async def test_setup_auth_failed(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    status: int,
) -> None:
    """Test rejected credentials at setup start the reauth flow."""
    aioclient_mock.post(LOGIN_URL, status=status)
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    assert mock_config_entry.error_reason_translation_key == "auth_failed"
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


@pytest.mark.parametrize(
    "login_kwargs",
    [
        {"status": 500},
        {"status": 503},
        {"exc": aiohttp.ClientConnectionError()},
        {"exc": TimeoutError()},
    ],
)
async def test_setup_not_ready(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    login_kwargs: dict,
) -> None:
    """Test an unreachable i-Lex Connect makes setup retry later."""
    aioclient_mock.post(LOGIN_URL, **login_kwargs)
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_config_entry.error_reason_translation_key == "cannot_connect"
    assert not hass.config_entries.flow.async_progress()


async def test_setup_first_refresh_fails(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a failing device list makes setup retry later."""
    aioclient_mock.post(LOGIN_URL, json={"redirect": "/"})
    aioclient_mock.get(DEVICES_URL, status=500)
    aioclient_mock.get(LIVE_URL, status=500)
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_config_entry.error_reason_translation_key == "update_failed"


async def test_remove_stale_device(
    hass: HomeAssistant, api: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    """Test only devices the API no longer reports can be removed."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    device_registry = dr.async_get(hass)
    current = device_registry.async_get_device_by_identifier(
        (DOMAIN, SERIAL), mock_config_entry.entry_id
    )
    stale = device_registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id, identifiers={(DOMAIN, "GONE")}
    )
    assert current is not None

    assert not await async_remove_config_entry_device(
        hass, mock_config_entry, current
    )
    assert await async_remove_config_entry_device(hass, mock_config_entry, stale)
