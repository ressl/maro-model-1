"""Tests for MARO Model 1 Config Flow (Device Code Flow), Reauth Flow, and Options Flow."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.auth import (
    DeviceCodeResponse,
    MaroAuthDeniedError,
    MaroAuthDeviceExpiredError,
    MaroAuthError,
    TokenData,
)
from custom_components.maro_model_1.const import (
    AUTH_METHOD_DEVICE_CODE,
    CONF_AUTH_METHOD,
    CONF_BACKFLUSH_THRESHOLD,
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

SAMPLE_DEVICE_CODE = DeviceCodeResponse(
    device_code="dev-code-123",
    user_code="ABCD-1234",
    verification_uri="https://maroverse.ciamlogin.com/device",
    expires_in=900,
    interval=1,
)


async def test_user_config_flow_device_code_success(hass: HomeAssistant) -> None:
    """Test complete OAuth 2.0 Device Code user config flow."""
    token = TokenData(
        access_token=SAMPLE_ACCESS_TOKEN,
        refresh_token="rt-device-90d",
        id_token=SAMPLE_ID_TOKEN,
        expires_at=9999999999.0,
        auth_method=AUTH_METHOD_DEVICE_CODE,
    )
    release = asyncio.Event()

    async def slow_poll(*args, **kwargs) -> TokenData:
        await release.wait()
        return token

    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_request_device_code",
            new=AsyncMock(return_value=SAMPLE_DEVICE_CODE),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_poll_device_code",
            new=slow_poll,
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
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        assert result["step_id"] == "device_auth"
        assert result["progress_action"] == "wait_for_device_auth"
        assert result["description_placeholders"]["user_code"] == "ABCD-1234"
        assert (
            result["description_placeholders"]["verification_uri"]
            == "https://maroverse.ciamlogin.com/device"
        )

        # Simulate user completing sign-in in browser
        release.set()
        await hass.async_block_till_done()

        result2 = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "MARO Model 1 (Barista Test)"
    assert result2["data"][CONF_MACHINE_IDS] == [SAMPLE_MACHINE_ID]
    assert result2["data"]["refresh_token"] == "rt-device-90d"
    assert result2["data"][CONF_AUTH_METHOD] == AUTH_METHOD_DEVICE_CODE


async def test_user_config_flow_device_code_errors(hass: HomeAssistant) -> None:
    """Test Device Code request failure, expiration, and denial aborts."""
    # Network error requesting device code
    with patch(
        "custom_components.maro_model_1.config_flow.MaroAuthClient.async_request_device_code",
        new=AsyncMock(side_effect=MaroAuthError("network down")),
    ):
        res = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "cannot_connect"

    # Expired code during polling
    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_request_device_code",
            new=AsyncMock(return_value=SAMPLE_DEVICE_CODE),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_poll_device_code",
            new=AsyncMock(side_effect=MaroAuthDeviceExpiredError("expired")),
        ),
    ):
        res = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        await hass.async_block_till_done()
        res2 = await hass.config_entries.flow.async_configure(res["flow_id"])
    assert res2["type"] is FlowResultType.ABORT
    assert res2["reason"] == "device_code_expired"

    # Denied by user
    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_request_device_code",
            new=AsyncMock(return_value=SAMPLE_DEVICE_CODE),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_poll_device_code",
            new=AsyncMock(side_effect=MaroAuthDeniedError("declined")),
        ),
    ):
        res = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        await hass.async_block_till_done()
        res2 = await hass.config_entries.flow.async_configure(res["flow_id"])
    assert res2["type"] is FlowResultType.ABORT
    assert res2["reason"] == "access_denied"


async def test_reauth_flow_updates_tokens_via_device_code(hass: HomeAssistant) -> None:
    """Test reauth upgrades legacy SPA entry to Device Code tokens and reloads."""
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

    new_token = TokenData(
        access_token="new-access",
        refresh_token="rt-reauthed-device",
        id_token=SAMPLE_ID_TOKEN,
        expires_at=9999999999.0,
        auth_method=AUTH_METHOD_DEVICE_CODE,
    )

    release = asyncio.Event()

    async def slow_poll(*args, **kwargs) -> TokenData:
        await release.wait()
        return new_token

    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_request_device_code",
            new=AsyncMock(return_value=SAMPLE_DEVICE_CODE),
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroAuthClient.async_poll_device_code",
            new=slow_poll,
        ),
        patch(
            "custom_components.maro_model_1.config_flow.MaroApiClient.async_get_stats",
            new=AsyncMock(return_value=SAMPLE_STATS),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        res_prog = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert res_prog["type"] is FlowResultType.SHOW_PROGRESS
        release.set()
        await hass.async_block_till_done()
        res2 = await hass.config_entries.flow.async_configure(res_prog["flow_id"])

    assert res2["type"] is FlowResultType.ABORT
    assert res2["reason"] == "reauth_successful"
    assert entry.data["refresh_token"] == "rt-reauthed-device"
    assert entry.data[CONF_AUTH_METHOD] == AUTH_METHOD_DEVICE_CODE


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
