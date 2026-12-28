"""Tests for MARO Model 1 Config Flow (Local-First, Hybrid, Cloud), Reconfigure, Reauth, and Options."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from homeassistant.config_entries import SOURCE_DHCP, SOURCE_REAUTH, SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.auth import (
    MaroAuthError,
    MaroAuthInvalidCredentialsError,
    TokenData,
)
from custom_components.maro_model_1.config_flow import DhcpServiceInfo
from custom_components.maro_model_1.const import (
    AUTH_METHOD_CREDENTIALS,
    CONF_ADD_CLOUD,
    CONF_AUTH_METHOD,
    CONF_BACKFLUSH_THRESHOLD,
    CONF_CALLBACK_URL,
    CONF_DESCALE_THRESHOLD,
    CONF_EMAIL,
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    CONF_LOCAL_MAC,
    CONF_LOCAL_SCAN_INTERVAL,
    CONF_MACHINE_IDS,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_SESSION_COOKIES,
    CONF_SMART_PLUG_POWER,
    CONF_SMART_PLUG_SWITCH,
    CONF_STATS_SCAN_INTERVAL,
    DOMAIN,
)
from custom_components.maro_model_1.local_api import (
    MaroLocalAuthError,
    MaroLocalConnectionError,
)
from custom_components.maro_model_1.tls import KNOWN_MARO_CERTIFICATES

from .conftest import (
    SAMPLE_ACCESS_TOKEN,
    SAMPLE_ID_TOKEN,
    SAMPLE_LOCAL_HOST,
    SAMPLE_LOCAL_PROFILES,
    SAMPLE_LOCAL_TOKEN,
    SAMPLE_MACHINE_ID,
    SAMPLE_STATS,
    make_config_entry_data,
    make_hybrid_config_entry_data,
    make_jwt,
    make_local_config_entry_data,
)


async def test_user_config_flow_local_only_success_and_errors(hass: HomeAssistant) -> None:
    """Test primary Local API (Firmware 2.2+) setup flow and validation errors."""
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"] == ["local", "pkce", "credentials"]

    form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "local"

    # Invalid host & invalid port
    err_host = await hass.config_entries.flow.async_configure(
        form["flow_id"],
        {CONF_LOCAL_HOST: "   ", CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN},
    )
    assert err_host["errors"] == {"base": "invalid_host"}

    err_port = await hass.config_entries.flow.async_configure(
        form["flow_id"],
        {CONF_LOCAL_HOST: "192.168.1.5:abc", CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN},
    )
    assert err_port["errors"] == {"base": "invalid_host"}

    # Invalid Bearer token (401)
    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(side_effect=MaroLocalAuthError("401", status=401)),
        ),
    ):
        err_tok = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST, CONF_LOCAL_API_TOKEN: "wrong"},
        )
    assert err_tok["errors"] == {"base": "invalid_token"}

    # Cannot connect (during TLS handshake)
    with patch(
        "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
        new=AsyncMock(side_effect=TimeoutError("timeout")),
    ):
        err_conn = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST, CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN},
        )
    assert err_conn["errors"] == {"base": "cannot_connect"}

    # Cannot connect (during API probe after cert fetch)
    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(side_effect=MaroLocalConnectionError("refused")),
        ),
    ):
        err_conn2 = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST, CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN},
        )
    assert err_conn2["errors"] == {"base": "cannot_connect"}

    # Success (Local-only with auto-pinned known MARO certificate)
    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
        patch(
            "custom_components.maro_model_1.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        res = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {
                CONF_LOCAL_HOST: f"https://{SAMPLE_LOCAL_HOST}/",
                CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
                CONF_ADD_CLOUD: False,
            },
        )
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["title"] == f"MARO Model 1 ({SAMPLE_LOCAL_HOST})"
    assert res["data"][CONF_LOCAL_HOST] == SAMPLE_LOCAL_HOST
    assert res["data"][CONF_LOCAL_API_TOKEN] == SAMPLE_LOCAL_TOKEN
    assert res["data"][CONF_LOCAL_CERTIFICATE] == KNOWN_MARO_CERTIFICATES[0]
    assert CONF_EMAIL not in res["data"]


async def test_user_config_flow_local_plus_cloud_hybrid(hass: HomeAssistant) -> None:
    """Test Local-First flow with optional MARO Home Cloud enabled (creates Hybrid entry)."""
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )

    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
    ):
        cloud_menu = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {
                CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST,
                CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
                CONF_ADD_CLOUD: True,
            },
        )

    assert cloud_menu["type"] is FlowResultType.MENU
    assert cloud_menu["step_id"] == "cloud_menu"

    creds_form = await hass.config_entries.flow.async_configure(
        cloud_menu["flow_id"], {"next_step_id": "credentials"}
    )
    token = TokenData(
        access_token=SAMPLE_ACCESS_TOKEN,
        refresh_token="rt-hybrid",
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
            creds_form["flow_id"],
            {CONF_EMAIL: "barista@example.com", CONF_PASSWORD: "secret"},
        )

    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["data"][CONF_LOCAL_HOST] == SAMPLE_LOCAL_HOST
    assert res["data"][CONF_LOCAL_API_TOKEN] == SAMPLE_LOCAL_TOKEN
    assert res["data"][CONF_MACHINE_IDS] == [SAMPLE_MACHINE_ID]
    assert res["data"]["refresh_token"] == "rt-hybrid"


async def test_user_config_flow_credentials_success(hass: HomeAssistant) -> None:
    """Test Cloud-only Email+Password config flow with automatic 24h renewal."""
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"] == ["local", "pkce", "credentials"]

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
        form["flow_id"], {CONF_CALLBACK_URL: "https://home.maro.coffee/redirect.html?foo=bar"}
    )
    assert bad_res["errors"] == {"base": "invalid_callback"}

    stale_res = await hass.config_entries.flow.async_configure(
        form["flow_id"],
        {CONF_CALLBACK_URL: "https://home.maro.coffee/redirect.html?code=0.AbMA_stale&state=wrong"},
    )
    assert stale_res["errors"] == {"base": "state_mismatch"}

    with patch(
        "custom_components.maro_model_1.config_flow.MaroAuthClient.async_exchange_code",
        new=AsyncMock(side_effect=MaroAuthError("expired code")),
    ):
        ex_err = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_CALLBACK_URL: f"https://home.maro.coffee/redirect.html?code=0.AbMA_exp&state={state}"},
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
            {CONF_CALLBACK_URL: f"https://home.maro.coffee/redirect.html?code=0.AbMA_ok&state={new_state}"},
        )
    assert ok["type"] is FlowResultType.CREATE_ENTRY
    assert ok["data"]["refresh_token"] == "rt-pkce"


async def test_reconfigure_cloud_to_hybrid_and_disconnect(hass: HomeAssistant) -> None:
    """Test upgrading existing Cloud-only entry to Hybrid via Reconfigure and disconnecting Cloud."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_config_entry_data(),
    )
    entry.add_to_hass(hass)

    # 1. Cloud-only -> add Local API -> becomes Hybrid
    menu = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"] == ["local", "cloud_menu"]

    local_form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )
    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        res = await hass.config_entries.flow.async_configure(
            local_form["flow_id"],
            {
                CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST,
                CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
            },
        )
    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "reconfigure_successful"
    assert entry.data[CONF_LOCAL_HOST] == SAMPLE_LOCAL_HOST
    assert entry.data[CONF_EMAIL] == "barista@example.com"

    # 2. Hybrid -> disconnect Cloud -> becomes Local-only
    menu2 = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    assert "disconnect_cloud" in menu2["menu_options"]
    assert "disconnect_local" in menu2["menu_options"]

    confirm_form = await hass.config_entries.flow.async_configure(
        menu2["flow_id"], {"next_step_id": "disconnect_cloud"}
    )
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)):
        res2 = await hass.config_entries.flow.async_configure(confirm_form["flow_id"], {})
    assert res2["type"] is FlowResultType.ABORT
    assert res2["reason"] == "reconfigure_successful"
    assert CONF_LOCAL_HOST in entry.data
    assert CONF_EMAIL not in entry.data
    assert "access_token" not in entry.data


async def test_reauth_local_only_updates_token(hass: HomeAssistant) -> None:
    """Test reauth flow for Local-only entry goes straight to local token update."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"local_{SAMPLE_LOCAL_HOST}",
        data=make_local_config_entry_data(),
    )
    entry.add_to_hass(hass)

    form = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "local"

    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        res = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {
                CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST,
                CONF_LOCAL_API_TOKEN: "rotated-local-token",
            },
        )
    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "reauth_successful"
    assert entry.data[CONF_LOCAL_API_TOKEN] == "rotated-local-token"


async def test_duplicate_credentials_preserve_flow_abort(hass: HomeAssistant) -> None:
    """HA should receive already_configured rather than an unknown login error."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-sub-001", data=make_config_entry_data())
    entry.add_to_hass(hass)
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "credentials"}
    )
    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_login_with_credentials",
            new=AsyncMock(return_value=TokenData(
                access_token=SAMPLE_ACCESS_TOKEN, refresh_token="rt", id_token=SAMPLE_ID_TOKEN,
                expires_at=9999999999.0, auth_method=AUTH_METHOD_CREDENTIALS,
            )),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], {CONF_EMAIL: "barista@example.com", CONF_PASSWORD: "password"}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_flow_upgrades_to_credentials(hass: HomeAssistant) -> None:
    """Test reauth flow upgrades legacy SPA entry to auto-renewing credentials."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data={
            **make_config_entry_data(),
            CONF_EMAIL: "previous@example.com",
            CONF_SESSION_COOKIES: {"old": "session"},
        },
    )
    entry.add_to_hass(hass)

    menu = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "reauth_confirm"
    assert menu["menu_options"] == ["pkce", "credentials"]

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
    assert CONF_SESSION_COOKIES not in entry.data


async def test_reauth_hybrid_menu_offers_local_and_cloud(hass: HomeAssistant) -> None:
    """Test Hybrid reauth offers updating local token, PKCE, or credentials."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_hybrid_config_entry_data(),
    )
    entry.add_to_hass(hass)

    menu = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert menu["type"] is FlowResultType.MENU
    assert menu["menu_options"] == ["local", "pkce", "credentials"]


async def test_options_flow_with_smart_plug(hass: HomeAssistant) -> None:
    """Test configuring cloud polling intervals, maintenance thresholds, and optional Smart Plug."""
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

    # Clearing smart plug fields in options removes them (omitted by HA frontend)
    res_clear_init = await hass.config_entries.options.async_init(entry.entry_id)
    res_clear = await hass.config_entries.options.async_configure(
        res_clear_init["flow_id"],
        {
            CONF_ENABLE_WRITE_ACTIONS: True,
            CONF_SCAN_INTERVAL: 120,
            CONF_STATS_SCAN_INTERVAL: 1800,
            CONF_BACKFLUSH_THRESHOLD: 80,
            CONF_DESCALE_THRESHOLD: 400,
        },
    )
    assert res_clear["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_SMART_PLUG_SWITCH not in entry.options
    assert CONF_SMART_PLUG_POWER not in entry.options


async def test_options_flow_local_only_and_hybrid(hass: HomeAssistant) -> None:
    """Test local_scan_interval option in Local-only and Hybrid modes."""
    local_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"local_{SAMPLE_LOCAL_HOST}",
        data=make_local_config_entry_data(),
    )
    local_entry.add_to_hass(hass)

    init_res = await hass.config_entries.options.async_init(local_entry.entry_id)
    assert init_res["type"] is FlowResultType.FORM
    res = await hass.config_entries.options.async_configure(
        init_res["flow_id"],
        {CONF_LOCAL_SCAN_INTERVAL: 5},
    )
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert local_entry.options[CONF_LOCAL_SCAN_INTERVAL] == 5

    hybrid_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_hybrid_config_entry_data(),
    )
    hybrid_entry.add_to_hass(hass)
    init_h = await hass.config_entries.options.async_init(hybrid_entry.entry_id)
    res_h = await hass.config_entries.options.async_configure(
        init_h["flow_id"],
        {
            CONF_LOCAL_SCAN_INTERVAL: 4,
            CONF_ENABLE_WRITE_ACTIONS: False,
            CONF_SCAN_INTERVAL: 300,
            CONF_STATS_SCAN_INTERVAL: 3600,
            CONF_BACKFLUSH_THRESHOLD: 100,
            CONF_DESCALE_THRESHOLD: 500,
        },
    )
    assert res_h["type"] is FlowResultType.CREATE_ENTRY
    assert hybrid_entry.options[CONF_LOCAL_SCAN_INTERVAL] == 4


async def test_reconfigure_local_keeps_existing_token_when_left_blank(hass: HomeAssistant) -> None:
    """Updating only the IP/host during Reconfigure preserves the existing API token."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="aa:bb:cc:dd:ee:ff",
        data={**make_local_config_entry_data(), CONF_LOCAL_MAC: "aa:bb:cc:dd:ee:ff"},
    )
    entry.add_to_hass(hass)

    menu = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    local_form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )

    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        res = await hass.config_entries.flow.async_configure(
            local_form["flow_id"],
            {CONF_LOCAL_HOST: "192.168.1.99"},
        )
    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "reconfigure_successful"
    assert entry.data[CONF_LOCAL_HOST] == "192.168.1.99"
    assert entry.data[CONF_LOCAL_API_TOKEN] == SAMPLE_LOCAL_TOKEN
    assert entry.data[CONF_LOCAL_CERTIFICATE] == KNOWN_MARO_CERTIFICATES[0]
    assert CONF_LOCAL_MAC not in entry.data
    assert entry.unique_id == "local_192.168.1.99"
    discovery = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip="192.168.1.77", hostname="mm1-previous", macaddress="aabbccddeeff"
        ),
    )
    assert discovery["type"] is FlowResultType.FORM
    assert entry.data[CONF_LOCAL_HOST] == "192.168.1.99"
    hass.config_entries.flow.async_abort(discovery["flow_id"])


async def test_dhcp_discovery_prefills_host_and_deduplicates(hass: HomeAssistant) -> None:
    """DHCP discovery (`mm1-*`) pre-fills host, creates entry, and avoids duplicates."""
    discovery = DhcpServiceInfo(
        ip="192.168.1.77",
        hostname="MM1-EG-3-0574",
        macaddress="aabbccddeeff",
    )
    form = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=discovery,
    )
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "local"

    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
        patch(
            "custom_components.maro_model_1.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        created = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {
                CONF_LOCAL_HOST: "192.168.1.77",
                CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
            },
        )
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["title"] == "MARO Model 1 (MM1-EG-3-0574)"
    assert created["data"][CONF_LOCAL_HOST] == "192.168.1.77"

    # Re-discovering same IP/hostname aborts as already_configured
    dup = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=discovery,
    )
    assert dup["type"] is FlowResultType.ABORT
    assert dup["reason"] == "already_configured"

    # Same MAC with new IP updates existing entry host cleanly
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)):
        moved = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_DHCP},
            data=DhcpServiceInfo(
                ip="192.168.1.88",
                hostname="mm1-eg-3-0574",
                macaddress="aabbccddeeff",
            ),
        )
    assert moved["type"] is FlowResultType.ABORT
    assert moved["reason"] == "already_configured"
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.data[CONF_LOCAL_HOST] == "192.168.1.88"
    assert entry.data[CONF_LOCAL_MAC] == "aa:bb:cc:dd:ee:ff"


async def test_dhcp_links_mac_to_manual_and_tracks_hybrid_ip_change(hass: HomeAssistant, monkeypatch) -> None:
    """DHCP links MAC onto existing manual/hybrid entries and updates Hybrid IP on change."""
    manual_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_hybrid_config_entry_data(),
    )
    manual_entry.add_to_hass(hass)
    # Only check the configuration change. A reload would contact the fixture address.
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", lambda entry_id: None)

    # First DHCP match by IP links the MAC onto the existing Hybrid entry
    linked = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip=SAMPLE_LOCAL_HOST,
            hostname="mm1-eg-3-0574",
            macaddress="112233445566",
        ),
    )
    assert linked["type"] is FlowResultType.ABORT
    assert linked["reason"] == "already_configured"
    assert manual_entry.data[CONF_LOCAL_MAC] == "11:22:33:44:55:66"

    # Subsequent DHCP IP change updates the Hybrid entry's local_host by MAC!
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)):
        updated = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_DHCP},
            data=DhcpServiceInfo(
                ip="172.23.10.200",
                hostname="mm1-eg-3-0574",
                macaddress="112233445566",
            ),
        )
    assert updated["type"] is FlowResultType.ABORT
    assert updated["reason"] == "already_configured"
    assert manual_entry.data[CONF_LOCAL_HOST] == "172.23.10.200"

    # Duplicate host check fires BEFORE add_cloud branches to cloud_menu
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    local_form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )
    with (
        patch(
            "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
    ):
        dup = await hass.config_entries.flow.async_configure(
            local_form["flow_id"],
            {
                CONF_LOCAL_HOST: "172.23.10.200",
                CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
                CONF_ADD_CLOUD: True,
            },
        )
    assert dup["type"] is FlowResultType.ABORT
    assert dup["reason"] == "already_configured"


async def test_reauth_cloud_failure_shows_account_clarity_and_completes_email_otp(
    hass: HomeAssistant,
) -> None:
    """Hybrid Cloud failure clearly identifies Cloud account + unaffected Local IP and runs email_otp step."""
    from custom_components.maro_model_1.auth import (
        MaroAuthOtpRequiredError,
        PendingOtpChallenge,
        create_pkce_auth_request,
    )
    from custom_components.maro_model_1.const import CONF_OTP_CODE
    from custom_components.maro_model_1.coordinator import get_auth_failure, record_auth_failure

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_hybrid_config_entry_data(),
    )
    entry.add_to_hass(hass)

    record_auth_failure(
        hass,
        entry.entry_id,
        source="cloud",
        account="barista@example.com",
        host=SAMPLE_LOCAL_HOST,
        code="email_verification_required",
        reason="Microsoft Entra requested an email verification code (FabricAuthMethodCollection).",
    )

    menu = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert menu["type"] is FlowResultType.MENU
    assert menu["step_id"] == "reauth_confirm"
    assert menu["menu_options"] == ["credentials", "pkce", "local"]
    placeholders = menu["description_placeholders"]
    assert "barista@example.com" in placeholders["affected_summary"]
    assert SAMPLE_LOCAL_HOST in placeholders["unaffected_note"]
    assert "FabricAuthMethodCollection" in placeholders["problem_detail"]

    cred_form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "credentials"}
    )
    assert cred_form["type"] is FlowResultType.FORM
    assert cred_form["step_id"] == "credentials"

    pending_challenge = PendingOtpChallenge(
        pkce=create_pkce_auth_request(),
        email="barista@example.com",
        password="my-password",
        cookies={"fpc": "c1"},
        post_url="https://maroverse.ciamlogin.com/32828e10-8c3c-45ed-af58-2f28ae89214d/login",
        referer_url="https://maroverse.ciamlogin.com/",
        pgid="FabricAuthMethodCollection",
        step_cfg={"sFT": "ft-1"},
        masked_email="ba***@example.com",
    )
    verified_token = TokenData(
        access_token=SAMPLE_ACCESS_TOKEN,
        refresh_token="rt-verified-otp",
        id_token=SAMPLE_ID_TOKEN,
        expires_at=9999999999.0,
        auth_method=AUTH_METHOD_CREDENTIALS,
        session_cookies={"ESTSAUTHPERSISTENT": "saved-session-1"},
    )

    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_login_with_credentials",
            new=AsyncMock(side_effect=MaroAuthOtpRequiredError(pending_challenge)),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_submit_otp_code",
            new=AsyncMock(return_value=verified_token),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        otp_form = await hass.config_entries.flow.async_configure(
            cred_form["flow_id"],
            {CONF_EMAIL: "barista@example.com", CONF_PASSWORD: "my-password"},
        )
        assert otp_form["type"] is FlowResultType.FORM
        assert otp_form["step_id"] == "email_otp"
        assert otp_form["description_placeholders"]["masked_email"] == "ba***@example.com"

        done = await hass.config_entries.flow.async_configure(
            otp_form["flow_id"],
            {CONF_OTP_CODE: "12345678"},
        )

    assert done["type"] is FlowResultType.ABORT
    assert done["reason"] == "reauth_successful"
    assert entry.data["refresh_token"] == "rt-verified-otp"
    assert entry.data[CONF_SESSION_COOKIES] == {"ESTSAUTHPERSISTENT": "saved-session-1"}
    assert get_auth_failure(hass, entry.entry_id) is None


async def test_reauth_local_failure_on_hybrid_routes_directly_to_local(
    hass: HomeAssistant,
) -> None:
    """When Local API HTTP 401 triggered reauth on a Hybrid entry, jump straight to local token update."""
    from custom_components.maro_model_1.coordinator import record_auth_failure

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_hybrid_config_entry_data(),
    )
    entry.add_to_hass(hass)

    record_auth_failure(
        hass,
        entry.entry_id,
        source="local",
        account=SAMPLE_LOCAL_HOST,
        host=SAMPLE_LOCAL_HOST,
        code="local_invalid_token",
        reason=f"MARO Model 1 ({SAMPLE_LOCAL_HOST}) rejected the local Bearer API token (HTTP 401).",
    )

    step = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert step["type"] is FlowResultType.FORM
    assert step["step_id"] == "local"
    assert "HTTP 401" in step["description_placeholders"]["error_detail"]


async def test_diagnostics_redacts_session_cookies_and_auth_failure_account(
    hass: HomeAssistant,
) -> None:
    """Diagnostics must redact persisted Entra session cookies and auth failure account/host."""
    from unittest.mock import MagicMock

    from custom_components.maro_model_1.coordinator import record_auth_failure
    from custom_components.maro_model_1.diagnostics import async_get_config_entry_diagnostics

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data={
            **make_hybrid_config_entry_data(),
            CONF_SESSION_COOKIES: {"ESTSAUTHPERSISTENT": "super-secret-cookie"},
        },
    )
    entry.add_to_hass(hass)
    coord = MagicMock()
    coord.local_enabled = False
    coord.local_coordinator = None
    coord.cloud_enabled = False
    entry.runtime_data = coord

    record_auth_failure(
        hass,
        entry.entry_id,
        source="cloud",
        account="secret@example.com",
        host="172.23.10.157",
        code="email_verification_required",
        reason="Rejected credentials for secret@example.com at 172.23.10.157",
    )

    diag = await async_get_config_entry_diagnostics(hass, entry)
    raw = str(diag)
    assert "super-secret-cookie" not in raw
    assert "secret@example.com" not in raw
    assert "172.23.10.157" not in raw
    assert diag["last_auth_failure"]["code"] == "email_verification_required"
    assert set(diag["last_auth_failure"]) == {"source", "code", "timestamp"}


@pytest.mark.parametrize("source", [SOURCE_REAUTH, SOURCE_RECONFIGURE])
async def test_signing_in_with_another_account_keeps_the_entry(hass: HomeAssistant, source) -> None:
    """Shots and statistics of one account must never continue under another."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-sub-001", data=make_config_entry_data())
    entry.add_to_hass(hass)
    before = dict(entry.data)
    other = make_jwt({"sub": "user-sub-002", "preferred_username": "other@example.com"})

    step = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": source, "entry_id": entry.entry_id}, data=entry.data
    )
    if source == SOURCE_RECONFIGURE:
        step = await hass.config_entries.flow.async_configure(
            step["flow_id"], {"next_step_id": "cloud_menu"}
        )
    form = await hass.config_entries.flow.async_configure(
        step["flow_id"], {"next_step_id": "credentials"}
    )
    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_login_with_credentials",
            new=AsyncMock(return_value=TokenData(other, "rt-other", other, 9999999999.0)),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ) as probe,
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], {CONF_EMAIL: "other@example.com", CONF_PASSWORD: "password"}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert dict(entry.data) == before
    probe.assert_not_awaited()


@pytest.mark.parametrize("host", ["maro..local", ".local", f"{'m' * 64}.local"])
async def test_mistyped_hostname_is_a_form_error(hass: HomeAssistant, host) -> None:
    """A name the resolver cannot encode is a typo, not an unexpected failure."""
    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    form = await hass.config_entries.flow.async_configure(menu["flow_id"], {"next_step_id": "local"})
    with patch(
        "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
        new=AsyncMock(side_effect=UnicodeError("label empty or too long")),
    ) as connect:
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], {CONF_LOCAL_HOST: host, CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN}
        )
    assert result["errors"] == {"base": "invalid_host"}
    connect.assert_not_awaited()
