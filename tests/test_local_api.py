"""Tests for MaroLocalApiClient (MARO Model 1 Firmware 2.2+ Local REST API)."""

from __future__ import annotations

import errno
import logging
import ssl

import aiohttp
from aioresponses import aioresponses
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.const import (
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_HOST,
    CONF_LOCAL_MAC,
    CONF_LOCAL_VERIFY_SSL,
    DOMAIN,
)
from custom_components.maro_model_1.coordinator import (
    MaroDataUpdateCoordinator,
    MaroLocalCoordinator,
)
from custom_components.maro_model_1.diagnostics import async_get_config_entry_diagnostics
from custom_components.maro_model_1.local_api import (
    LocalProfile,
    LocalProfilesResponse,
    MaroLocalApiClient,
    MaroLocalApiError,
    MaroLocalAuthError,
    MaroLocalBadRequestError,
    MaroLocalBusyError,
    MaroLocalCertificateError,
    MaroLocalConnectionError,
    MaroLocalNotFoundError,
    build_local_base_url,
    normalize_local_host,
)

BASE = "https://172.23.10.157"
PROFILES_PAYLOAD = {
    "active": "0/0/0",
    "profiles": [
        {"id": "0/0/0", "name": "Espresso", "coffee": "Startup Sip", "roaster": "MARO", "mode": "explorer"},
        {"id": "0/0/1", "name": "Espresso", "coffee": "Startup Sip", "roaster": "MARO", "mode": "expert"},
        {"id": "0/1/2", "name": "KARACHO", "coffee": "MIX MIX", "roaster": "MARO", "mode": "expert"},
    ],
}


def test_normalize_local_host_and_url_builder() -> None:
    """Verify IP, hostname, port, and URL normalization."""
    assert normalize_local_host("172.23.10.157") == "172.23.10.157"
    assert normalize_local_host(" https://172.23.10.157/api/status ") == "172.23.10.157"
    assert normalize_local_host("http://mm1.local:8443/") == "mm1.local:8443"
    assert build_local_base_url("172.23.10.157") == BASE

    with pytest.raises(ValueError):
        normalize_local_host("   ")
    with pytest.raises(ValueError):
        normalize_local_host("https:///nohost")
    with pytest.raises(ValueError):
        normalize_local_host("192.168.1.5:abc")
    with pytest.raises(ValueError):
        normalize_local_host("[::1")


def test_profiles_label_map_disambiguates_collisions() -> None:
    """Verify duplicate roaster/coffee/name/mode labels get [id] disambiguation."""
    resp = LocalProfilesResponse(
        active="0/0/1",
        profiles=[
            LocalProfile(id="0/0/0", name="Espresso", coffee="Startup Sip", roaster="MARO", mode="expert"),
            LocalProfile(id="0/0/1", name="Espresso", coffee="Startup Sip", roaster="MARO", mode="expert"),
            LocalProfile(id="0/1/2", name="KARACHO", coffee="MIX MIX", roaster="MARO", mode="expert"),
        ],
    )
    lmap = resp.label_map()
    assert "MARO · Startup Sip — Espresso (Expert) [0/0/0]" in lmap
    assert "MARO · Startup Sip — Espresso (Expert) [0/0/1]" in lmap
    assert "MARO · MIX MIX — KARACHO (Expert)" in lmap
    assert resp.active_profile is not None and resp.active_profile.id == "0/0/1"


async def test_local_api_status_profiles_and_actions() -> None:
    """Verify all 4 Firmware 2.2 REST API operations and Authorization header."""
    with aioresponses() as mocked:
        mocked.get(f"{BASE}/api/status", payload={"status": "idle"})
        mocked.get(f"{BASE}/api/profiles", payload=PROFILES_PAYLOAD)
        mocked.post(f"{BASE}/api/action", payload={"status": "preheating"})
        mocked.post(f"{BASE}/api/action", payload={"status": "sleeping"})
        mocked.post(
            f"{BASE}/api/profiles",
            payload={**PROFILES_PAYLOAD, "active": "0/1/2"},
        )

        async with aiohttp.ClientSession() as session:
            client = MaroLocalApiClient(session, "172.23.10.157", "secret-token")
            status, profiles = await client.async_test_connection()
            assert status == "idle"
            assert profiles.active == "0/0/0"
            assert len(profiles.profiles) == 3
            assert profiles.active_profile is not None
            assert profiles.active_profile.coffee == "Startup Sip"

            assert await client.async_preheat() == "preheating"
            assert await client.async_sleep() == "sleeping"

            switched = await client.async_select_profile("0/1/2")
            assert switched.active == "0/1/2"
            assert switched.active_profile is not None
            assert switched.active_profile.name == "KARACHO"

            # Verify Bearer header was sent
            status_calls = [
                call
                for key, calls in mocked.requests.items()
                if str(key[1]).endswith("/api/status")
                for call in calls
            ]
            assert status_calls[0].kwargs["headers"]["Authorization"] == "Bearer secret-token"

            # Client-side validation rejects invalid actions and profile IDs
            with pytest.raises(ValueError):
                await client.async_send_action("brew")
            with pytest.raises(ValueError):
                await client.async_select_profile("not-a-valid-id")


async def test_local_api_error_status_mapping() -> None:
    """Verify OpenAPI status codes (400, 401, 404, 409, 500, connection error)."""
    with aioresponses() as mocked:
        mocked.get(f"{BASE}/api/status", status=401, body="")
        mocked.post(f"{BASE}/api/action", status=400, body="bad action")
        mocked.post(f"{BASE}/api/profiles", status=404, body="no such profile")
        mocked.post(f"{BASE}/api/action", status=409, body="brewing")
        mocked.get(f"{BASE}/api/status", status=500, body="oops")
        mocked.get(f"{BASE}/api/status", exception=aiohttp.ClientConnectionError("offline"))
        mocked.get(f"{BASE}/api/status", exception=ssl.SSLError("tls alert"))
        mocked.get(
            f"{BASE}/api/status",
            exception=ssl.SSLCertVerificationError(1, "cert mismatch"),
        )

        async with aiohttp.ClientSession() as session:
            client = MaroLocalApiClient(session, "172.23.10.157", "bad-token")

            with pytest.raises(MaroLocalAuthError):
                await client.async_get_status()
            with pytest.raises(MaroLocalBadRequestError):
                await client.async_preheat()
            with pytest.raises(MaroLocalNotFoundError):
                await client.async_select_profile("9/9/9")
            with pytest.raises(MaroLocalBusyError):
                await client.async_sleep()
            with pytest.raises(MaroLocalApiError):
                await client.async_get_status()
            with pytest.raises(MaroLocalConnectionError):
                await client.async_get_status()
            # Generic ssl.SSLError -> MaroLocalConnectionError (NOT MaroLocalCertificateError!)
            with pytest.raises(MaroLocalConnectionError) as exc_info:
                await client.async_get_status()
            assert not isinstance(exc_info.value, MaroLocalCertificateError)
            # Real cert verification error -> MaroLocalCertificateError
            with pytest.raises(MaroLocalCertificateError):
                await client.async_get_status()


@pytest.mark.asyncio
async def test_local_api_sends_connection_close_and_retries_get_only() -> None:
    """Verify Connection: close header and single retry for GET (never POST) on transport reset."""
    from unittest.mock import AsyncMock, patch

    async with aiohttp.ClientSession() as session:
        client = MaroLocalApiClient(
            session, "192.168.1.90", "tok-123", verify_ssl=True
        )
        with aioresponses() as mocked:
            mocked.get(
                "https://192.168.1.90/api/status",
                exception=aiohttp.ServerDisconnectedError("server closed"),
            )
            mocked.get(
                "https://192.168.1.90/api/status",
                payload={"status": "idle"},
            )
            with patch(
                "custom_components.maro_model_1.local_api.asyncio.sleep",
                new=AsyncMock(),
            ):
                status = await client.async_get_status()
            assert status == "idle"
            # Verify Connection: close header on the recorded request
            calls = list(mocked.requests.values())[0]
            assert len(calls) == 2
            assert calls[0].kwargs["headers"]["Connection"] == "close"

        # POST actions must NEVER be retried on ServerDisconnectedError
        with aioresponses() as mocked:
            mocked.post(
                "https://192.168.1.90/api/action",
                exception=aiohttp.ServerDisconnectedError("closed after send"),
            )
            mocked.post(
                "https://192.168.1.90/api/action",
                payload={"status": "preheating"},
            )
            with pytest.raises(MaroLocalConnectionError):
                await client.async_preheat()
            calls = list(mocked.requests.values())[0]
            assert len(calls) == 1


@pytest.mark.asyncio
async def test_dhcp_matches_dot_local_hostname_and_links_mac(hass) -> None:
    """Verify DHCP discovery matches existing mm1-*.local entries and links their MAC."""
    from unittest.mock import patch

    from homeassistant import config_entries
    from homeassistant.data_entry_flow import FlowResultType

    from custom_components.maro_model_1.config_flow import DhcpServiceInfo

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="manual-local-entry",
        data={
            CONF_LOCAL_HOST: "mm1-abc123.local",
            CONF_LOCAL_API_TOKEN: "tok-123",
        },
    )
    entry.add_to_hass(hass)

    with patch.object(hass.config_entries, "async_schedule_reload") as mock_reload:
        res = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_DHCP},
            data=DhcpServiceInfo(
                ip="192.168.1.77",
                hostname="mm1-abc123",
                macaddress="aabbccddeeff",
            ),
        )
    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "already_configured"
    assert entry.data[CONF_LOCAL_MAC] == "aa:bb:cc:dd:ee:ff"
    mock_reload.assert_called_once_with(entry.entry_id)


async def test_local_api_empty_message_errors_include_exception_name() -> None:
    """TimeoutError / empty ServerDisconnectedError include class name (never trailing ':')."""
    async with aiohttp.ClientSession() as session:
        client = MaroLocalApiClient(session, "192.168.178.96", "tok-123")
        with aioresponses() as mocked:
            mocked.get("https://192.168.178.96/api/status", exception=TimeoutError())
            with pytest.raises(MaroLocalConnectionError) as exc_info:
                await client.async_get_status()
            msg = str(exc_info.value)
            assert "TimeoutError" in msg
            assert not msg.rstrip().endswith(":")

        with aioresponses() as mocked:
            mocked.get("https://192.168.178.96/api/status", exception=aiohttp.ServerDisconnectedError())
            mocked.get("https://192.168.178.96/api/status", exception=aiohttp.ServerDisconnectedError())
            with pytest.raises(MaroLocalConnectionError) as exc_info2:
                await client.async_get_status()
            msg2 = str(exc_info2.value)
            assert "ServerDisconnectedError" in msg2
            assert not msg2.rstrip().endswith(":")

        conn_key = aiohttp.client_reqrep.ConnectionKey(
            host="192.168.178.185",
            port=443,
            is_ssl=True,
            ssl=True,
            proxy=None,
            proxy_auth=None,
            proxy_headers_hash=None,
        )
        for err_code, expected_sym in (
            (errno.ECONNREFUSED, "ECONNREFUSED"),
            (errno.EHOSTUNREACH, "EHOSTUNREACH"),
        ):
            exc = aiohttp.ClientConnectorError(
                conn_key, OSError(err_code, "Connect call failed ('192.168.178.185', 443)")
            )
            with aioresponses() as mocked:
                mocked.get("https://192.168.178.96/api/status", exception=exc, repeat=True)
                with pytest.raises(MaroLocalConnectionError) as exc_info3:
                    await client.async_get_status()
                msg3 = str(exc_info3.value)
                assert "ClientConnectorError" in msg3
                assert f"errno {err_code}/{expected_sym}" in msg3


async def test_offline_poll_diagnostics_and_recovery(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Retain the socket error even when HA successfully publishes an offline snapshot."""
    caplog.set_level(logging.DEBUG, logger=f"custom_components.{DOMAIN}")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_LOCAL_VERIFY_SSL: True})
    entry.add_to_hass(hass)
    host = BASE.removeprefix("https://")
    key = aiohttp.client_reqrep.ConnectionKey(
        host=host,
        port=443,
        is_ssl=True,
        ssl=True,
        proxy=None,
        proxy_auth=None,
        proxy_headers_hash=None,
    )
    unreachable = aiohttp.ClientConnectorError(key, OSError(errno.EHOSTUNREACH, "unreachable"))
    refused = aiohttp.ClientConnectorError(key, OSError(errno.ECONNREFUSED, "refused"))
    async with aiohttp.ClientSession() as session:
        api = MaroLocalApiClient(session, host, "secret-token")
        local = MaroLocalCoordinator(hass, entry, api)
        entry.runtime_data = MaroDataUpdateCoordinator(hass, entry, None, None, local)
        with aioresponses() as mocked:
            mocked.get(f"{BASE}/api/status", exception=unreachable)
            mocked.get(f"{BASE}/api/status", exception=refused)
            await local.async_refresh()
            assert local.last_update_success and local.data.is_offline
            assert any("retrying" in msg and "EHOSTUNREACH" in msg for msg in caplog.messages)
            assert any("startup" in msg and "ECONNREFUSED" in msg for msg in caplog.messages)
            diag = await async_get_config_entry_diagnostics(hass, entry)
            assert diag["local"]["last_error_type"] == "ClientConnectorError"
            assert diag["local"]["last_error_errno"] == errno.ECONNREFUSED
            assert diag["local"]["connection_mode"] == "offline"
            outage = diag["local"]["last_outage"]
            assert outage["errno"] == errno.ECONNREFUSED and "recovered_at" not in outage

            mocked.get(f"{BASE}/api/status", exception=unreachable)
            mocked.get(f"{BASE}/api/status", exception=unreachable)
            await local.async_refresh()
            assert local.data.is_offline and local.consecutive_failures == 2
            assert any(
                "still offline" in msg and "EHOSTUNREACH" in msg for msg in caplog.messages
            )
            assert local.last_error_errno == errno.EHOSTUNREACH

            mocked.get(f"{BASE}/api/status", exception=aiohttp.ConnectionTimeoutError())
            await local.async_refresh()
            assert any(
                "still offline" in msg and "ConnectionTimeoutError" in msg for msg in caplog.messages
            )
            assert local.last_error_errno is None

            mocked.post(f"{BASE}/api/action", exception=unreachable)
            with pytest.raises(MaroLocalConnectionError):
                await local.async_preheat()
            assert any("preheat" in msg and "EHOSTUNREACH" in msg for msg in caplog.messages)
            assert "secret-token" not in caplog.text

            mocked.get(f"{BASE}/api/status", payload={"status": "sleeping"})
            mocked.get(f"{BASE}/api/profiles", payload=PROFILES_PAYLOAD)
            await local.async_refresh()
            assert local.data.status == "sleeping"
            assert local.consecutive_failures == 0
            assert local.last_error_type is None and local.last_error_errno is None
            recovered = (await async_get_config_entry_diagnostics(hass, entry))["local"]
            assert recovered["connection_mode"] == "polling"
            assert recovered["last_outage"]["started_at"] == outage["started_at"]
            assert recovered["last_outage"]["recovered_at"] == recovered["last_contact"]


async def test_local_coordinator_degrades_gracefully_when_initial_profiles_fail(hass) -> None:
    """If GET /api/status succeeds at startup but /api/profiles hits a connection error, start cleanly and retry."""
    from unittest.mock import AsyncMock, MagicMock

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="startup-profiles-resilience",
        data={
            CONF_LOCAL_HOST: "192.168.178.96",
            CONF_LOCAL_API_TOKEN: "tok-123",
            CONF_LOCAL_VERIFY_SSL: True,
        },
    )
    entry.add_to_hass(hass)

    local_api = MagicMock()
    local_api.host = "192.168.178.96"
    local_api.async_get_status = AsyncMock(return_value="idle")
    local_api.async_get_profiles = AsyncMock(
        side_effect=[
            MaroLocalConnectionError("Cannot connect to MARO Model 1 at https://192.168.178.96/api/profiles: TimeoutError"),
            LocalProfilesResponse(
                active="0/0/0",
                profiles=[LocalProfile(id="0/0/0", name="Espresso", coffee="House", roaster="MARO", mode="expert")],
            ),
        ]
    )

    coord = MaroLocalCoordinator(hass, entry, local_api)
    first = await coord._async_update_data()
    assert first.status == "idle"
    assert first.profiles == []
    coord.data = first

    # Retry on the next eligible poll, without hammering a failing diary.
    coord._retry_profiles_at = 0
    second = await coord._async_update_data()
    assert second.status == "idle"
    assert len(second.profiles) == 1
    assert second.active_profile_id == "0/0/0"


@pytest.mark.parametrize(
    ("failure", "attempts"),
    [
        (aiohttp.ClientPayloadError("cut off"), 2),
        (aiohttp.ServerDisconnectedError("closed"), 2),
        (TimeoutError(), 1),
    ],
    ids=["payload", "disconnect", "timeout"],
)
async def test_connection_lost_while_reading_the_answer(failure, attempts) -> None:
    """A dropped connection is an outage, not invalid JSON. Actions are never repeated."""
    from unittest.mock import AsyncMock, patch

    async with aiohttp.ClientSession() as session:
        client = MaroLocalApiClient(session, "192.168.1.90", "tok-123", verify_ssl=True)
        with (
            aioresponses() as mocked,
            patch("custom_components.maro_model_1.local_api.asyncio.sleep", new=AsyncMock()),
            patch.object(aiohttp.ClientResponse, "json", new=AsyncMock(side_effect=failure)),
        ):
            mocked.get("https://192.168.1.90/api/status", payload={"status": "idle"}, repeat=True)
            mocked.post("https://192.168.1.90/api/action", payload={"status": "idle"}, repeat=True)
            with pytest.raises(MaroLocalConnectionError):
                await client.async_get_status()
            with pytest.raises(MaroLocalConnectionError):
                await client.async_preheat()
            gets, posts = mocked.requests.values()
            assert (len(gets), len(posts)) == (attempts, 1)


async def test_invalid_json_is_not_an_outage() -> None:
    async with aiohttp.ClientSession() as session:
        client = MaroLocalApiClient(session, "192.168.1.90", "tok-123", verify_ssl=True)
        with aioresponses() as mocked:
            mocked.get("https://192.168.1.90/api/status", body="<html>")
            with pytest.raises(MaroLocalApiError, match="Invalid JSON") as err:
                await client.async_get_status()
    assert not isinstance(err.value, MaroLocalConnectionError)
