"""The Syr Oceanic i-Lex Connect integration."""

from __future__ import annotations

import logging

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.device_registry import DeviceEntry

from .api import ILexAuthError, ILexClient
from .const import DOMAIN
from .coordinator import ILexDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

_PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

type ILexConfigEntry = ConfigEntry[ILexDataUpdateCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: ILexConfigEntry) -> bool:
    """Set up Syr Oceanic i-Lex Connect from a config entry."""
    _LOGGER.debug("Setting up Syr Oceanic i-Lex Connect integration")
    # Authentication cookies must be isolated per config entry.
    session = async_create_clientsession(hass)
    api = ILexClient(
        session=session,
        username=entry.data["username"],
        password=entry.data["password"],
    )

    _LOGGER.debug("Performing initial authentication")
    try:
        await api.login()
    except ILexAuthError as err:
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="auth_failed"
        ) from err
    except (aiohttp.ClientError, TimeoutError) as err:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": repr(err)},
        ) from err

    coordinator = ILexDataUpdateCoordinator(hass, api, entry)
    _LOGGER.debug("Starting first coordinator refresh")
    await coordinator.async_config_entry_first_refresh()
    _LOGGER.debug("First refresh completed, setting up platforms")
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)
    _LOGGER.debug("Syr Oceanic i-Lex Connect integration setup complete")

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ILexConfigEntry) -> bool:
    """Unload a config entry."""
    _LOGGER.debug("Unloading Syr Oceanic i-Lex Connect integration")
    return await hass.config_entries.async_unload_platforms(entry, _PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: ILexConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Allow removing a device that the API no longer reports."""
    return not any(
        identifier[0] == DOMAIN and identifier[1] in entry.runtime_data.data
        for identifier in device_entry.identifiers
    )
