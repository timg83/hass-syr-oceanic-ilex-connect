"""Tests for the diagnostics."""

import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from .conftest import LIVE_DATA, SERIAL, USER_INPUT

REDACTED = "**REDACTED**"


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    api: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test the diagnostics show the data without credentials or identifiers."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    result = await get_diagnostics_for_config_entry(
        hass, hass_client, mock_config_entry
    )

    assert result["entry"]["data"] == {"username": REDACTED, "password": REDACTED}
    assert result["entry"]["unique_id"] == REDACTED
    assert result["last_update_success"] is True
    [device] = result["devices"]
    assert device["online"] is True
    assert device["meta"] == {"serial": REDACTED, "dtype": "L20"}
    assert device["live"]["getMAC"] == REDACTED
    assert device["live"]["getPRS"] == LIVE_DATA["getPRS"]

    dump = json.dumps(result)
    for secret in (SERIAL, USER_INPUT["password"], "example.com", LIVE_DATA["getMAC"]):
        assert secret not in dump, secret
