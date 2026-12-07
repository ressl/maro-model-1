"""Tests for MaroLocalApiClient (MARO Model 1 Firmware 2.2+ Local REST API)."""

from __future__ import annotations

import ssl

import aiohttp
from aioresponses import aioresponses
import pytest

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
