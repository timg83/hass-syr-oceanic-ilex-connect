"""API client for Syr Oceanic i-Lex Connect."""

import asyncio
import logging
from typing import Any

import aiohttp

from .const import BASE_URL, DEVICES_ENDPOINT, LOGIN_ENDPOINT, RETRY_DELAYS

_LOGGER = logging.getLogger(__name__)


class ILexAuthError(Exception):
    """Exception for authentication errors."""


class ILexClient:
    """Client for interacting with the i-Lex Connect API."""

    def __init__(
        self, session: aiohttp.ClientSession, username: str, password: str
    ) -> None:
        """Initialize the API client."""
        self._session = session
        self._username = username
        self._password = password
        self._authenticated = False

    async def _request(
        self,
        method: str,
        path: str,
        *,
        auth_statuses: tuple[int, ...] = (401,),
        **kwargs: Any,
    ) -> Any | None:
        """Send a request and return its JSON, or None if it is unauthorized.

        A dropped connection is retried. Timeouts are not: they already took
        long, and the next poll tries again.
        """
        for delay in (*RETRY_DELAYS, None):
            try:
                async with self._session.request(
                    method, f"{BASE_URL}{path}", **kwargs
                ) as resp:
                    if resp.status in auth_statuses:
                        return None
                    resp.raise_for_status()
                    return await resp.json()
            except (aiohttp.ClientConnectionError, aiohttp.ClientPayloadError) as err:
                if delay is None or isinstance(err, TimeoutError):
                    raise
                _LOGGER.debug("Connection dropped, retrying in %s s: %r", delay, err)
            await asyncio.sleep(delay)
        raise AssertionError("unreachable")

    async def _get(self, path: str, **kwargs: Any) -> dict[str, Any]:
        """Get data, logging in again once if the session expired."""
        data = await self._request("GET", path, **kwargs)
        if data is None:
            _LOGGER.debug("Received 401 for %s, logging in again", path)
            await self.login()
            data = await self._request("GET", path, **kwargs)
        if data is None:
            raise ILexAuthError("Session expired and re-authentication failed")
        return data

    async def login(self) -> None:
        """Authenticate with the API."""
        _LOGGER.debug("Attempting to authenticate with i-Lex Connect API")
        data = await self._request(
            "POST",
            LOGIN_ENDPOINT,
            auth_statuses=(401, 403),
            json={"username": self._username, "password": self._password},
        )
        if data is None:
            _LOGGER.error("Login failed: credentials rejected")
            raise ILexAuthError("Login failed")
        if "redirect" not in data:
            _LOGGER.error("Unexpected login response: %s", data)
            raise ILexAuthError("Unexpected login response")
        self._authenticated = True
        _LOGGER.debug("Authentication successful")

    async def get_devices(self) -> dict[str, Any]:
        """Get list of devices from the API."""
        # No "filterconnect" filter: an offline device must stay in the
        # result, otherwise its entities disappear until a reload.
        return await self._get(DEVICES_ENDPOINT, params={"filterproducent": "oceanic"})

    async def get_live_data(self, serial: str) -> dict[str, Any]:
        """Get live data for a specific device."""
        return await self._get(f"/api/devices/{serial}/live")
