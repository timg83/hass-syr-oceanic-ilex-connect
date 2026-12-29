"""Tests for the config flow."""

from unittest.mock import AsyncMock, patch

import aiohttp
import pytest
import voluptuous as vol
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import TextSelector, TextSelectorType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
)

from custom_components.syr_oceanic_ilex_connect.api import ILexAuthError, ILexClient
from custom_components.syr_oceanic_ilex_connect.config_flow import (
    CannotConnect,
    InvalidAuth,
    validate_input,
)
from custom_components.syr_oceanic_ilex_connect.const import DOMAIN

from .conftest import LOGIN_URL, USER_INPUT, mock_api

pytestmark = pytest.mark.usefixtures("mock_setup_entry")


async def test_user_flow(hass: HomeAssistant, api: AiohttpClientMocker) -> None:
    """Test a successful setup through the user step."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {}
    assert_password_selector(result["data_schema"])

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Syr Oceanic i-Lex Connect"
    assert result["data"] == USER_INPUT
    assert result["result"].unique_id == "user@example.com"


@pytest.mark.parametrize(
    ("login_kwargs", "error"),
    [
        ({"status": 403, "json": "invalid_login_passowrd_info_text"}, "invalid_auth"),
        ({"status": 401}, "invalid_auth"),
        ({"status": 200, "json": {"error": "nope"}}, "invalid_auth"),
        ({"status": 500}, "cannot_connect"),
        ({"exc": aiohttp.ClientConnectionError()}, "cannot_connect"),
        ({"exc": TimeoutError()}, "cannot_connect"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    login_kwargs: dict,
    error: str,
) -> None:
    """Test errors in the user step, and recovering from them."""
    aioclient_mock.post(LOGIN_URL, **login_kwargs)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_unknown_error(hass: HomeAssistant) -> None:
    """Test an unexpected exception shows the unknown error."""
    with patch(
        "custom_components.syr_oceanic_ilex_connect.config_flow.ILexClient.login",
        AsyncMock(side_effect=ValueError),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}, data=USER_INPUT
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}


async def test_user_flow_already_configured(
    hass: HomeAssistant, api: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    """Test the same account cannot be added twice."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_USER},
        data={**USER_INPUT, CONF_USERNAME: "user@example.COM"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_flow(
    hass: HomeAssistant, api: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    """Test entering a new password through reauthentication."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert_password_selector(result["data_schema"])

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-secret"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data == {**USER_INPUT, CONF_PASSWORD: "new-secret"}


async def test_reauth_flow_invalid_auth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a rejected password in reauthentication, and recovering from it."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)

    mock_api(aioclient_mock, login_status=403)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "wrong"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}

    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-secret"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"


@pytest.mark.parametrize(
    ("login_kwargs", "error"),
    [
        ({"status": 500}, "cannot_connect"),
        ({"exc": aiohttp.ClientConnectionError()}, "cannot_connect"),
        ({"exc": ValueError()}, "unknown"),
    ],
)
async def test_reauth_flow_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    login_kwargs: dict,
    error: str,
) -> None:
    """Test connection and unexpected errors in reauthentication."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)

    aioclient_mock.post(LOGIN_URL, **login_kwargs)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-secret"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_reconfigure_flow(
    hass: HomeAssistant, api: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    """Test changing the credentials of the same account."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    assert_password_selector(result["data_schema"])

    new_input = {CONF_USERNAME: "user@example.com", CONF_PASSWORD: "new-secret"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], new_input
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data == new_input


async def test_reconfigure_flow_wrong_account(
    hass: HomeAssistant, api: AiohttpClientMocker, mock_config_entry: MockConfigEntry
) -> None:
    """Test reconfiguring cannot switch to another account."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_USERNAME: "other@example.com", CONF_PASSWORD: "x"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert mock_config_entry.data == USER_INPUT


@pytest.mark.parametrize(
    ("login_kwargs", "error"),
    [
        ({"status": 403}, "invalid_auth"),
        ({"status": 500}, "cannot_connect"),
        ({"exc": ValueError()}, "unknown"),
    ],
)
async def test_reconfigure_flow_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
    login_kwargs: dict,
    error: str,
) -> None:
    """Test errors while reconfiguring, and recovering from them."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)

    aioclient_mock.post(LOGIN_URL, **login_kwargs)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"


def assert_password_selector(data_schema: vol.Schema) -> None:
    """Assert the password input is hidden by the Home Assistant frontend."""
    selector = data_schema.schema[CONF_PASSWORD]
    assert isinstance(selector, TextSelector)
    assert selector.config["type"] == TextSelectorType.PASSWORD


@pytest.mark.parametrize(
    ("login_error", "expected_error"),
    [
        (None, None),
        (ILexAuthError, InvalidAuth),
        (aiohttp.ClientConnectionError, CannotConnect),
        (TimeoutError, CannotConnect),
        (ValueError, ValueError),
    ],
)
async def test_validation_detaches_session(
    hass: HomeAssistant,
    login_error: type[Exception] | None,
    expected_error: type[Exception] | None,
) -> None:
    """Temporary validation sessions must be detached on all login outcomes."""
    sessions: list[aiohttp.ClientSession] = []
    connectors = []

    async def login(client: ILexClient) -> None:
        sessions.append(client._session)
        connectors.append(client._session.connector)
        if login_error is not None:
            raise login_error()

    with patch.object(ILexClient, "login", login):
        if expected_error is None:
            await validate_input(hass, USER_INPUT)
        else:
            with pytest.raises(expected_error):
                await validate_input(hass, USER_INPUT)
    assert len(sessions) == 1
    assert sessions[0].closed
    assert connectors[0] is not None
    assert not connectors[0].closed
