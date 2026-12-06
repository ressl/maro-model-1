"""Tests for MARO Model 1 Config Flow (Email+Password & Manual PKCE), Reauth, and Options."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.auth import (
    MaroAuthError,
    MaroAuthInvalidCredentialsError,
    TokenData,
)
from custom_components.maro_model_1.const import (
    AUTH_METHOD_CREDENTIALS,
    CONF_AUTH_METHOD,
    CONF_BACKFLUSH_THRESHOLD,
    CONF_CALLBACK_URL,
    CONF_DESCALE_THRESHOLD,
    CONF_EMAIL,
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_MACHINE_IDS,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_SMART_PLUG_POWER,
    CONF_SMART_PLUG_SWITCH,
    CONF_STATS_SCAN_INTERVAL,
    DOMAIN,
)

from .conftest import (
    SAMPLE_ACCESS_TOKEN,
    SAMPLE_ID_TOKEN,
    SAMPLE_MACHINE_ID,
    SAMPLE_STATS,
    make_config_entry_data,
)


async def test_user_config_flow_credentials_success(hass: HomeAssistant) -> None:
    """Test primary Email+Password config flow with automatic 24h renewal."""
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"] == ["pkce", "credentials"]

    form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "credentials"}
    )
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "credentials"

    token = TokenData(
        access_token=SAMPLE_ACCESS_TOKEN,
        refresh_token="rt-creds",
        id_token=SAMPLE_ID_TOKEN,
        expires_at=9999999999.0,
        auth_method=AUTH_METHOD_CREDENTIALS,
    )

    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_login_with_credentials",
            new=AsyncMock(return_value=token),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ),
        patch(
            "custom_components.maro_model_1.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        res = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_EMAIL: "barista@example.com", CONF_PASSWORD: "my-secret-password"},
        )

    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["title"] == "MARO Model 1 (Barista Test)"
    assert res["data"][CONF_MACHINE_IDS] == [SAMPLE_MACHINE_ID]
    assert res["data"][CONF_EMAIL] == "barista@example.com"
    assert res["data"][CONF_PASSWORD] == "my-secret-password"
    assert res["data"][CONF_AUTH_METHOD] == AUTH_METHOD_CREDENTIALS


async def test_user_config_flow_credentials_error_shows_detail(hass: HomeAssistant) -> None:
    """Test invalid credentials show error and detail in form."""
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "credentials"}
    )

    with patch(
        "custom_components.maro_model_1.config_flow.MaroAuthClient.async_login_with_credentials",
        new=AsyncMock(side_effect=MaroAuthInvalidCredentialsError("Wrong password")),
    ):
        err_res = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_EMAIL: "barista@example.com", CONF_PASSWORD: "bad"},
        )

    assert err_res["type"] is FlowResultType.FORM
    assert err_res["errors"] == {"base": "invalid_credentials"}
    assert "Wrong password" in err_res["description_placeholders"]["error_detail"]


async def test_user_config_flow_manual_pkce_and_errors(hass: HomeAssistant) -> None:
    """Test fallback manual browser PKCE config flow and error handling."""
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "pkce"}
    )
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "pkce"
    auth_url = form["description_placeholders"]["auth_url"]
    state = parse_qs(urlparse(auth_url).query)["state"][0]

    bad_res = await hass.config_entries.flow.async_configure(
        form["flow_id"], {CONF_CALLBACK_URL: "http://localhost:4200/?foo=bar"}
    )
    assert bad_res["errors"] == {"base": "invalid_callback"}

    stale_res = await hass.config_entries.flow.async_configure(
        form["flow_id"],
        {CONF_CALLBACK_URL: "http://localhost:4200/?code=0.AbMA_stale&state=wrong"},
    )
    assert stale_res["errors"] == {"base": "state_mismatch"}

    with patch(
        "custom_components.maro_model_1.config_flow.MaroAuthClient.async_exchange_code",
        new=AsyncMock(side_effect=MaroAuthError("expired code")),
    ):
        ex_err = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_CALLBACK_URL: f"http://localhost:4200/?code=0.AbMA_exp&state={state}"},
        )
    assert ex_err["errors"] == {"base": "invalid_auth"}

    new_state = parse_qs(urlparse(ex_err["description_placeholders"]["auth_url"]).query)["state"][0]
    token = TokenData(
        access_token=SAMPLE_ACCESS_TOKEN,
        refresh_token="rt-pkce",
        id_token=SAMPLE_ID_TOKEN,
        expires_at=9999999999.0,
    )
    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_exchange_code",
            new=AsyncMock(return_value=token),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ),
        patch(
            "custom_components.maro_model_1.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        ok = await hass.config_entries.flow.async_configure(
            ex_err["flow_id"],
            {CONF_CALLBACK_URL: f"http://localhost:4200/?code=0.AbMA_ok&state={new_state}"},
        )
    assert ok["type"] is FlowResultType.CREATE_ENTRY
    assert ok["data"]["refresh_token"] == "rt-pkce"


async def test_reauth_flow_upgrades_to_credentials(hass: HomeAssistant) -> None:
    """Test reauth flow upgrades legacy SPA entry to auto-renewing credentials."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_config_entry_data(),
    )
    entry.add_to_hass(hass)

    menu = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "reauth_confirm"

    form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "credentials"}
    )
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "credentials"

    new_token = TokenData(
        access_token="new-access",
        refresh_token="rt-reauthed",
        id_token=SAMPLE_ID_TOKEN,
        expires_at=9999999999.0,
        auth_method=AUTH_METHOD_CREDENTIALS,
    )
    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_login_with_credentials",
            new=AsyncMock(return_value=new_token),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        res = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_EMAIL: "barista@example.com", CONF_PASSWORD: "new-password"},
        )

    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "reauth_successful"
    assert entry.data["refresh_token"] == "rt-reauthed"
    assert entry.data[CONF_PASSWORD] == "new-password"
    assert entry.data[CONF_AUTH_METHOD] == AUTH_METHOD_CREDENTIALS


async def test_options_flow_with_smart_plug(hass: HomeAssistant) -> None:
    """Test configuring polling intervals, maintenance thresholds, and optional Smart Plug."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_config_entry_data(),
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    res2 = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            CONF_ENABLE_WRITE_ACTIONS: True,
            CONF_SCAN_INTERVAL: 120,
            CONF_STATS_SCAN_INTERVAL: 1800,
            CONF_BACKFLUSH_THRESHOLD: 80,
            CONF_DESCALE_THRESHOLD: 400,
            CONF_SMART_PLUG_SWITCH: "switch.maro_plug",
            CONF_SMART_PLUG_POWER: "sensor.maro_plug_power",
        },
    )
    assert res2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_ENABLE_WRITE_ACTIONS] is True
    assert entry.options[CONF_SCAN_INTERVAL] == 120
    assert entry.options[CONF_STATS_SCAN_INTERVAL] == 1800
    assert entry.options[CONF_BACKFLUSH_THRESHOLD] == 80
    assert entry.options[CONF_SMART_PLUG_SWITCH] == "switch.maro_plug"
    assert entry.options[CONF_SMART_PLUG_POWER] == "sensor.maro_plug_power"
