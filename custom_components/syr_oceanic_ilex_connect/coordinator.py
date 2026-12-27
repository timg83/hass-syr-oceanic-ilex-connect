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
from homeassistant.util import dt as dt_util

from .api import ILexAuthError, ILexClient
from .const import (
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    STALE_AFTER,
    TOLERATED_FAILURES,
)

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
        self._failed_polls = 0

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch data from API endpoint."""
        _LOGGER.debug("Starting data update cycle")
        try:
            devices = await self.client.get_devices()
            _LOGGER.debug(
                "Retrieved %d device(s) from API", len(devices.get("results", []))
            )
        except ILexAuthError as err:
            # The credentials were rejected; server errors are not an
            # ILexAuthError and fall through to UpdateFailed below.
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except Exception as err:
            # No error log here: the coordinator logs the failure once and
            # again when it recovers.
            _LOGGER.debug("Error communicating with API: %s", err, exc_info=True)
            self._failed_polls += 1
            if self.data and self._failed_polls <= TOLERATED_FAILURES:
                return self.data
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": repr(err)},
            ) from err

        self._failed_polls = 0

        previous = self.data or {}
        data: dict[str, dict[str, Any]] = {}
        for device in devices["results"]:
            serial = device["serial"]
            last = previous.get(serial)
            _LOGGER.debug("Fetching live data for device %s", serial)
            try:
                live = await self.client.get_live_data(serial)
            except ILexAuthError as err:
                raise ConfigEntryAuthFailed(
                    translation_domain=DOMAIN, translation_key="auth_failed"
                ) from err
            except Exception as err:
                _LOGGER.debug(
                    "Failed to get live data for device %s", serial, exc_info=True
                )
                data[serial], reason = self._without_live(device, last, err)
            else:
                data[serial], reason = self._with_live(device, last, live)

            was_current = last["current"] if last else True
            if was_current and reason is not None:
                _LOGGER.info("Device %s is unavailable: %s", serial, reason)
            elif not was_current and reason is None:
                _LOGGER.info("Device %s is available again", serial)

        for serial in previous.keys() - data.keys():
            _LOGGER.info("Device %s is no longer reported by the API", serial)

        _LOGGER.debug(
            "Data update cycle completed. Retrieved data for %d device(s)", len(data)
        )
        return data

    @staticmethod
    def _with_live(
        meta: dict[str, Any], last: dict[str, Any] | None, live: dict[str, Any]
    ) -> tuple[dict[str, Any], str | None]:
        """Return the device's data, and why its values are not current if so."""
        now = dt_util.utcnow()
        status = live.get("status", "online")
        online = status == "online"
        # Compare the device's own clock (getDAT) with the previous poll only:
        # it can be set wrong, but it changes whenever the device reports.
        if online or last is None or live.get("getDAT") != last["live"].get("getDAT"):
            reported_at = now
        else:
            reported_at = last["reported_at"]

        reason: str | None = None
        if not online:
            # The cloud often says "connecting" while the device keeps reporting.
            if status != "connecting":
                reason = f"device reports status {status!r}"
            elif now - reported_at >= timedelta(seconds=STALE_AFTER):
                reason = "device is connecting and reports no new data"
        return {
            "meta": meta,
            "live": live,
            "online": online,
            "current": reason is None,
            "reported_at": reported_at,
            "failures": 0,
        }, reason

    @staticmethod
    def _without_live(
        meta: dict[str, Any], last: dict[str, Any] | None, err: Exception
    ) -> tuple[dict[str, Any], str | None]:
        """Return the device's data when its live data could not be fetched."""
        reason = f"failed to get live data: {err!r}"
        if last is None:
            return {
                "meta": meta,
                "live": {},
                "online": False,
                "current": False,
                "reported_at": dt_util.utcnow(),
                "failures": 1,
            }, reason
        # Keep the last known live data so the device and its entities stay.
        failures = last["failures"] + 1
        kept = {**last, "meta": meta, "failures": failures}
        if last["current"] and failures <= TOLERATED_FAILURES:
            return kept, None
        return {**kept, "online": False, "current": False}, reason
