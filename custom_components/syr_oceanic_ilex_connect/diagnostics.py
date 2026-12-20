"""Diagnostics support for Syr Oceanic i-Lex Connect."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

if TYPE_CHECKING:
    from . import ILexConfigEntry

# Credentials, and fields of the device that identify it or the home network.
TO_REDACT = {
    CONF_PASSWORD,
    CONF_USERNAME,
    "serial",
    "getSRN",
    "getMAC",
    "getMAC1",
    "getMAC2",
    "getIPA",
    "getWIP",
    "getEIP",
    "getWGW",
    "getEGW",
    "getWFC",
    "getWFS",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ILexConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    return {
        "entry": async_redact_data(entry.as_dict(), {*TO_REDACT, "unique_id"}),
        "last_update_success": coordinator.last_update_success,
        # A list instead of a dict keyed by serial, so the serials stay out.
        "devices": [
            async_redact_data(device, TO_REDACT)
            for device in (coordinator.data or {}).values()
        ],
    }
