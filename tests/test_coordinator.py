"""Tests for fetching data and handling failures during updates."""

from datetime import timedelta
from typing import Any

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)
from yarl import URL

from .conftest import DEVICES, DEVICES_URL, LIVE_DATA, LIVE_URL, LOGIN_URL, mock_api

PRESSURE = "sensor.syr_oceanic_l20_water_pressure"
CONNECTED = "binary_sensor.syr_oceanic_l20_connected"


async def _setup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    mock_api(aioclient_mock)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _refresh(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


def _reauth_flows(hass: HomeAssistant) -> list[dict[str, Any]]:
    return [
        flow
        for flow in hass.config_entries.flow.async_progress()
        if flow["context"]["source"] == SOURCE_REAUTH
    ]


async def test_session_expired_logs_in_again(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a 401 makes the client log in again and retry once."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    calls = 0

    async def expire_once(method: str, url: URL, data: Any) -> AiohttpClientMockResponse:
        nonlocal calls
        calls += 1
        status = 401 if calls == 1 else 200
        return AiohttpClientMockResponse(method, url, status=status, json=DEVICES)

    aioclient_mock.clear_requests()
    aioclient_mock.post(LOGIN_URL, json={"redirect": "/"})
    aioclient_mock.get(DEVICES_URL, side_effect=expire_once)
    aioclient_mock.get(LIVE_URL, json={**LIVE_DATA, "getPRS": "3.9"})
    await _refresh(hass, mock_config_entry)

    assert calls == 2
    assert hass.states.get(PRESSURE).state == "3.9"
    assert not _reauth_flows(hass)


async def test_password_changed_starts_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a rejected login during an update starts the reauth flow."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.post(LOGIN_URL, status=403)
    aioclient_mock.get(DEVICES_URL, status=401)
    await _refresh(hass, mock_config_entry)

    assert len(_reauth_flows(hass)) == 1


async def test_still_unauthorized_after_login_starts_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a 401 that persists after logging in again starts the reauth flow."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.post(LOGIN_URL, json={"redirect": "/"})
    aioclient_mock.get(DEVICES_URL, json=DEVICES)
    aioclient_mock.get(LIVE_URL, status=401)
    await _refresh(hass, mock_config_entry)

    assert len(_reauth_flows(hass)) == 1


async def test_server_error_on_login_does_not_start_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a 5xx while logging in again is a temporary failure."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.post(LOGIN_URL, status=502)
    aioclient_mock.get(DEVICES_URL, status=401)
    await _refresh(hass, mock_config_entry)
    await _refresh(hass, mock_config_entry)

    assert not _reauth_flows(hass)
    assert hass.states.get(PRESSURE).state == STATE_UNAVAILABLE
    assert hass.states.get(CONNECTED).state == STATE_UNAVAILABLE

    mock_api(aioclient_mock)
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == "4.2"


async def test_device_offline(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test an offline device hides its measurements but keeps Connected."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    mock_api(aioclient_mock, live={**LIVE_DATA, "status": "offline"})
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == STATE_UNAVAILABLE
    assert hass.states.get(CONNECTED).state == STATE_OFF

    mock_api(aioclient_mock)
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == "4.2"
    assert hass.states.get(CONNECTED).state == STATE_ON


async def test_live_data_fails(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test live data failing twice marks the device offline; once is bridged."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.get(DEVICES_URL, json=DEVICES)
    aioclient_mock.get(LIVE_URL, status=500)
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == "4.2"
    assert hass.states.get(CONNECTED).state == STATE_ON

    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == STATE_UNAVAILABLE
    assert hass.states.get(CONNECTED).state == STATE_OFF

    mock_api(aioclient_mock)
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == "4.2"
    assert hass.states.get(CONNECTED).state == STATE_ON


async def test_device_list_fails(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test one failed poll keeps the values and a success resets the count."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    for _ in range(2):
        aioclient_mock.clear_requests()
        aioclient_mock.get(DEVICES_URL, status=500)
        await _refresh(hass, mock_config_entry)
        assert hass.states.get(PRESSURE).state == "4.2"
        assert hass.states.get(CONNECTED).state == STATE_ON

        mock_api(aioclient_mock)
        await _refresh(hass, mock_config_entry)

    aioclient_mock.clear_requests()
    aioclient_mock.get(DEVICES_URL, status=500)
    await _refresh(hass, mock_config_entry)
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == STATE_UNAVAILABLE
    assert hass.states.get(CONNECTED).state == STATE_UNAVAILABLE


@pytest.mark.parametrize(
    ("error", "failures", "calls", "pressure"),
    [
        (aiohttp.ServerDisconnectedError(), 2, 3, "3.9"),
        (aiohttp.ClientPayloadError(), 1, 2, "3.9"),
        # Given up after three attempts; the last values are kept.
        (aiohttp.ServerDisconnectedError(), 3, 3, "4.2"),
        # Timeouts are not retried.
        (aiohttp.ConnectionTimeoutError(), 1, 1, "4.2"),
    ],
)
async def test_dropped_connection_is_retried(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    error: Exception,
    failures: int,
    calls: int,
    pressure: str,
) -> None:
    """Test a dropped connection is retried within the same poll."""
    await _setup(hass, aioclient_mock, mock_config_entry)

    count = 0

    async def drop(method: str, url: URL, data: Any) -> AiohttpClientMockResponse:
        nonlocal count
        count += 1
        if count <= failures:
            raise error
        return AiohttpClientMockResponse(method, url, json=DEVICES)

    aioclient_mock.clear_requests()
    aioclient_mock.get(DEVICES_URL, side_effect=drop)
    aioclient_mock.get(LIVE_URL, json={**LIVE_DATA, "getPRS": "3.9"})
    await _refresh(hass, mock_config_entry)

    assert count == calls
    assert hass.states.get(PRESSURE).state == pressure


async def test_connecting_keeps_values_until_stale(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a connecting device shows values while it keeps reporting."""
    await _setup(hass, aioclient_mock, mock_config_entry)
    connecting = {**LIVE_DATA, "status": "connecting"}

    freezer.tick(timedelta(minutes=29))
    mock_api(aioclient_mock, live=connecting)
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == "4.2"
    assert hass.states.get(CONNECTED).state == STATE_OFF

    # A new report restarts the 30 minutes.
    reported = {**connecting, "getDAT": "10:29:00 27.12.2026", "getPRS": "3.9"}
    mock_api(aioclient_mock, live=reported)
    await _refresh(hass, mock_config_entry)
    freezer.tick(timedelta(minutes=29))
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == "3.9"

    freezer.tick(timedelta(minutes=1))
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == STATE_UNAVAILABLE
    assert hass.states.get(CONNECTED).state == STATE_OFF

    mock_api(aioclient_mock)
    await _refresh(hass, mock_config_entry)
    assert hass.states.get(PRESSURE).state == "4.2"
    assert hass.states.get(CONNECTED).state == STATE_ON
