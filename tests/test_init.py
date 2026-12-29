"""Tests for setting up and unloading the integration."""

from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)
from yarl import URL

from custom_components.syr_oceanic_ilex_connect import (
    async_remove_config_entry_device,
)
from custom_components.syr_oceanic_ilex_connect.api import ILexAuthError, ILexClient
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


async def test_account_sessions_are_isolated(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """A second account and rejected reconfiguration must not change login cookies."""
    second_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="other@example.com",
        data={CONF_USERNAME: "other@example.com", CONF_PASSWORD: "other-secret"},
    )
    sessions: list[aiohttp.ClientSession] = []

    async def login(client: ILexClient) -> None:
        # Simulate the cloud setting its cookie on each successful login.
        sessions.append(client._session)
        client._session.cookie_jar.update_cookies(
            {"session": client._username}, response_url=URL(LOGIN_URL)
        )

    # Mock API methods rather than HA's session factory to exercise its
    # actual cleanup hooks and shared connector without making HTTP requests.
    with (
        patch.object(ILexClient, "login", login),
        patch.object(ILexClient, "get_devices", return_value={"results": []}),
    ):
        for entry in (mock_config_entry, second_entry):
            entry.add_to_hass(hass)
            assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        first, second = sessions
        assert first is not second
        assert first.cookie_jar is not second.cookie_jar
        connector = first.connector
        assert connector is not None
        assert (
            first.cookie_jar.filter_cookies(URL(LOGIN_URL))["session"].value
            == "User@Example.com"
        )
        assert (
            second.cookie_jar.filter_cookies(URL(LOGIN_URL))["session"].value
            == "other@example.com"
        )

        result = await mock_config_entry.start_reconfigure_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], second_entry.data
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "wrong_account"
        validation = sessions[-1]
        assert validation is not first and validation is not second
        assert validation.closed
        assert (
            first.cookie_jar.filter_cookies(URL(LOGIN_URL))["session"].value
            == "User@Example.com"
        )
        assert (
            second.cookie_jar.filter_cookies(URL(LOGIN_URL))["session"].value
            == "other@example.com"
        )
        assert not first.closed
        assert not second.closed

        assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
        await hass.async_block_till_done()
        reloaded = sessions[-1]
        assert first.closed
        assert reloaded is not first and reloaded is not second
        assert not reloaded.closed
        assert not second.closed
        assert not connector.closed
        assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
        assert reloaded.closed
        assert await hass.config_entries.async_unload(second_entry.entry_id)
        assert second.closed
        assert not connector.closed


@pytest.mark.parametrize("error", [ILexAuthError, aiohttp.ClientConnectionError])
async def test_failed_setup_detaches_session(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, error: type[Exception]
) -> None:
    """A failed or retryable setup must not leave the dedicated session attached."""
    sessions: list[aiohttp.ClientSession] = []

    async def login(client: ILexClient) -> None:
        sessions.append(client._session)
        raise error()

    mock_config_entry.add_to_hass(hass)
    with patch.object(ILexClient, "login", login):
        assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert len(sessions) == 1
    assert sessions[0].closed
