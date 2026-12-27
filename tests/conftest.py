"""Common fixtures for the Syr Oceanic i-Lex Connect tests."""

from collections.abc import Generator
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.syr_oceanic_ilex_connect.const import (
    BASE_URL,
    DEVICES_ENDPOINT,
    DOMAIN,
    LOGIN_ENDPOINT,
)

pytest_plugins = "pytest_homeassistant_custom_component"

SERIAL = "SERIAL1"
LOGIN_URL = f"{BASE_URL}{LOGIN_ENDPOINT}"
DEVICES_URL = f"{BASE_URL}{DEVICES_ENDPOINT}"
LIVE_URL = f"{BASE_URL}/api/devices/{SERIAL}/live"

USER_INPUT = {CONF_USERNAME: "User@Example.com", CONF_PASSWORD: "secret"}

DEVICES: dict[str, Any] = {"results": [{"serial": SERIAL, "dtype": "L20"}]}

LIVE_DATA: dict[str, Any] = {
    "status": "online",
    "getDAT": "10:00:00 27.12.2026",
    "firmware_version": "2.1",
    "getPRS": "4.2",
    "getFLO": "0",
    "getRES": "1500",
    "getCS1": "74",
    "getSV1": "18",
    "getSS1": "20",
    "getTOF": "0.12",
    "getYEF": "0.31",
    "getCWF": "0.9",
    "getLWF": "2.1",
    "getCMF": "3.5",
    "getLMF": "9.8",
    "getRPD": "5",
    "getCOF": "123.4",
    "getUWF": "120.1",
    "getLAR": "03:54:45 13.12.2026",
    "getMAC": "00:11:22:33:44:55",
    "getNOR": "42",
    "getSRE": "1",
    "getINR": "0",
    "getIWH": "30",
    "getOWH": "8",
    "regeneration": False,
    "current_alarm": "",
    "getNET": "WiFi",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable custom integrations in all tests."""


@pytest.fixture(autouse=True)
def no_retry_delay() -> Generator[None]:
    """Retry dropped connections without waiting."""
    with patch(f"custom_components.{DOMAIN}.api.RETRY_DELAYS", (0, 0)):
        yield


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a config entry for the integration."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Syr Oceanic i-Lex Connect",
        unique_id=USER_INPUT[CONF_USERNAME].lower(),
        data=dict(USER_INPUT),
    )


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Skip setting up the entry after the config flow."""
    with patch(
        f"custom_components.{DOMAIN}.async_setup_entry", return_value=True
    ) as mock:
        yield mock


def mock_api(
    aioclient_mock: AiohttpClientMocker,
    *,
    login_status: int = 200,
    live: dict[str, Any] | None = None,
) -> None:
    """Register responses of the i-Lex Connect API."""
    aioclient_mock.clear_requests()
    aioclient_mock.post(LOGIN_URL, status=login_status, json={"redirect": "/"})
    aioclient_mock.get(DEVICES_URL, json=DEVICES)
    aioclient_mock.get(LIVE_URL, json=LIVE_DATA if live is None else live)


@pytest.fixture
def api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Mock a working i-Lex Connect API."""
    mock_api(aioclient_mock)
    return aioclient_mock
