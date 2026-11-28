"""Tests for MARO Model 1 Config Flow, Reauth Flow, and Options Flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.auth import MaroAuthError, TokenData
from custom_components.maro_model_1.const import (
    CONF_BACKFLUSH_THRESHOLD,
    CONF_CALLBACK_URL,
    CONF_DESCALE_THRESHOLD,
    CONF_MACHINE_IDS,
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


async def test_user_config_flow_success(hass: HomeAssistant) -> None:
    """Test complete OAuth 2.0 PKCE user config flow."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    auth_url = result["description_placeholders"]["auth_url"]
    state = parse_qs(urlparse(auth_url).query)["state"][0]

    token = TokenData(
        access_token=SAMPLE_ACCESS_TOKEN,
        refresh_token="rt-fresh",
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
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CALLBACK_URL: f"http://localhost:4200/?code=0.AbMA_code_ok&state={state}"},
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "MARO Model 1 (Barista Test)"
    assert result2["data"][CONF_MACHINE_IDS] == [SAMPLE_MACHINE_ID]
    assert result2["data"]["refresh_token"] == "rt-fresh"


async def test_user_config_flow_invalid_callback_and_auth_error(hass: HomeAssistant) -> None:
    """Test error handling when callback URL is malformed or code exchange fails."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    auth_url = result["description_placeholders"]["auth_url"]
    state = parse_qs(urlparse(auth_url).query)["state"][0]

    # Malformed URL without code
    bad_res = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CALLBACK_URL: "http://localhost:4200/?foo=bar"},
    )
    assert bad_res["type"] is FlowResultType.FORM
    assert bad_res["errors"] == {"base": "invalid_callback"}

    # Stale login tab -> state_mismatch
    stale_res = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_CALLBACK_URL: "http://localhost:4200/?code=0.AbMA_stale&state=wrong_state"},
    )
    assert stale_res["type"] is FlowResultType.FORM
    assert stale_res["errors"] == {"base": "state_mismatch"}

    # Token exchange fails
    with patch(
        "custom_components.maro_model_1.config_flow.MaroAuthClient.async_exchange_code",
        new=AsyncMock(side_effect=MaroAuthError("expired code")),
    ):
        err_res = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CALLBACK_URL: f"http://localhost:4200/?code=0.AbMA_expired&state={state}"},
        )
    assert err_res["type"] is FlowResultType.FORM
    assert err_res["errors"] == {"base": "invalid_auth"}


async def test_reauth_flow_updates_tokens(hass: HomeAssistant) -> None:
    """Test reauth flow updates existing entry tokens and reloads."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_config_entry_data(),
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    auth_url = result["description_placeholders"]["auth_url"]
    state = parse_qs(urlparse(auth_url).query)["state"][0]

    new_token = TokenData(
        access_token="new-access",
        refresh_token="rt-reauthed",
        id_token=SAMPLE_ID_TOKEN,
        expires_at=9999999999.0,
    )

    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_exchange_code",
            new=AsyncMock(return_value=new_token),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        res2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_CALLBACK_URL: f"http://localhost:4200/?code=0.AbMA_reauth&state={state}"},
        )

    assert res2["type"] is FlowResultType.ABORT
    assert res2["reason"] == "reauth_successful"
    assert entry.data["refresh_token"] == "rt-reauthed"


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
            CONF_SCAN_INTERVAL: 30,
            CONF_STATS_SCAN_INTERVAL: 600,
            CONF_BACKFLUSH_THRESHOLD: 80,
            CONF_DESCALE_THRESHOLD: 400,
            CONF_SMART_PLUG_SWITCH: "switch.maro_plug",
            CONF_SMART_PLUG_POWER: "sensor.maro_plug_power",
        },
    )
    assert res2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SCAN_INTERVAL] == 30
    assert entry.options[CONF_BACKFLUSH_THRESHOLD] == 80
    assert entry.options[CONF_SMART_PLUG_SWITCH] == "switch.maro_plug"
    assert entry.options[CONF_SMART_PLUG_POWER] == "sensor.maro_plug_power"
