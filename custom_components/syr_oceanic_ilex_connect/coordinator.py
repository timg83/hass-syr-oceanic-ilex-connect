"""Data coordinator for Syr Oceanic i-Lex Connect."""

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import (
    TimestampDataUpdateCoordinator,
    UpdateFailed,
)

from .api import ILexAuthError, ILexClient
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class ILexDataUpdateCoordinator(
    TimestampDataUpdateCoordinator[dict[str, dict[str, Any]]]
):
    """Class to manage fetching Syr Oceanic data."""

    def __init__(
        self, hass: HomeAssistant, client: ILexClient, config_entry: ConfigEntry
    ) -> None:
        """Initialize coordinator."""
        super().__init__(
            hass,
            logger=_LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
            config_entry=config_entry,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch data from API endpoint."""
        _LOGGER.debug("Starting data update cycle")
        try:
            devices = await self.client.get_devices()
            _LOGGER.debug(
                "Retrieved %d device(s) from API", len(devices.get("results", []))
            )
        except ILexAuthError as err:
            # If re-authentication failed, trigger reauth flow
            if "re-authentication failed" in str(err):
                _LOGGER.error("Re-authentication failed, triggering reauth flow")
                raise ConfigEntryAuthFailed(
                    "Authentication failed. Please re-authenticate."
                ) from err
            # Otherwise treat as temporary failure. No error log here: the
            # coordinator logs the failure once and again when it recovers.
            raise UpdateFailed(f"Authentication error: {err}") from err
        except Exception as err:
            _LOGGER.debug("Error communicating with API: %s", err, exc_info=True)
            raise UpdateFailed(f"Error communicating with API: {err}") from err

        previous = self.data or {}
        data: dict[str, dict[str, Any]] = {}
        for device in devices["results"]:
            serial = device["serial"]
            _LOGGER.debug("Fetching live data for device %s", serial)
            reason: str | None = None
            live: dict[str, Any] | None = None
            try:
                live = await self.client.get_live_data(serial)
            except ILexAuthError as err:
                if "re-authentication failed" in str(err):
                    _LOGGER.error("Re-authentication failed for device %s", serial)
                    raise ConfigEntryAuthFailed(
                        "Authentication failed. Please re-authenticate."
                    ) from err
                reason = f"failed to get live data: {err}"
            except Exception as err:
                _LOGGER.debug(
                    "Failed to get live data for device %s", serial, exc_info=True
                )
                reason = f"failed to get live data: {err!r}"
            else:
                _LOGGER.debug(
                    "Successfully retrieved live data for device %s. Sample data: %s",
                    serial,
                    {k: v for k, v in list(live.items())[:3]},  # Log first 3 items
                )
                status = live.get("status", "online")
                if status != "online":
                    reason = f"device reports status {status!r}"

            if live is None:
                # Keep the last known live data so the device and its
                # entities stay; the offline flag makes its measurements
                # unavailable instead of showing stale values.
                live = previous[serial]["live"] if serial in previous else {}
            data[serial] = {"meta": device, "live": live, "online": reason is None}

            was_online = previous[serial]["online"] if serial in previous else True
            if was_online and reason is not None:
                _LOGGER.info("Device %s is unavailable: %s", serial, reason)
            elif not was_online and reason is None:
                _LOGGER.info("Device %s is available again", serial)

        for serial in previous.keys() - data.keys():
            _LOGGER.info("Device %s is no longer reported by the API", serial)

        _LOGGER.debug(
            "Data update cycle completed. Retrieved data for %d device(s)", len(data)
        )
        return data
