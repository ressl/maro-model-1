"""Shared pytest fixtures and realistic MARO Model 1 API payloads."""

from __future__ import annotations

import base64
import inspect
import json
import sys
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import aioresponses.core
from homeassistant.util import dt as dt_util
import pytest

from custom_components.maro_model_1.const import (
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_SUB,
    CONF_DISPLAY_NAME,
    CONF_EMAIL,
    CONF_EXPIRES_AT,
    CONF_ID_TOKEN,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_HOST,
    CONF_LOCAL_VERIFY_SSL,
    CONF_MACHINE_IDS,
    CONF_REFRESH_TOKEN,
)
from custom_components.maro_model_1.local_api import (
    LocalProfile,
    LocalProfilesResponse,
)


@pytest.fixture(scope="session", autouse=True)
def initialize_legacy_dns_worker() -> None:
    """Start pycares' shared cleanup worker before HA 2024.12 tracks per-test threads."""
    if sys.version_info[:2] == (3, 12):
        import pycares

        # Closing a channel releases it but keeps the process-wide worker for later channels.
        pycares.Channel().close()


@pytest.fixture(autouse=True)
def response_writer_compat(monkeypatch):
    """Give aioresponses' in-memory responses the writer required by aiohttp 3.14."""
    if "stream_writer" not in inspect.signature(aiohttp.ClientResponse).parameters:
        return

    class TestResponse(aiohttp.ClientResponse):
        def __init__(self, *args, **kwargs):
            kwargs.setdefault("stream_writer", MagicMock(output_size=0))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(aioresponses.core, "ClientResponse", TestResponse)


def make_jwt(claims: dict[str, Any]) -> str:
    """Create an unsigned JWT string with valid base64url segments for testing."""
    header = base64.urlsafe_b64encode(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"{header}.{payload}.sig"


SAMPLE_MACHINE_ID = "12345678"
SAMPLE_LOCAL_HOST = "172.23.10.157"
SAMPLE_LOCAL_TOKEN = "test-local-bearer-token-32chars"

SAMPLE_LOCAL_PROFILES_LIST: list[LocalProfile] = [
    LocalProfile(id="0/0/0", name="Espresso", coffee="Startup Sip", roaster="MARO", mode="explorer"),
    LocalProfile(id="0/0/1", name="Espresso", coffee="Startup Sip", roaster="MARO", mode="expert"),
    LocalProfile(id="0/0/2", name="Espresso", coffee="Startup Sip", roaster="MARO", mode="extreme"),
    LocalProfile(id="0/1/1", name="KURZ UND KNACKIG", coffee="MIX MIX", roaster="MARO", mode="expert"),
    LocalProfile(id="0/1/2", name="KARACHO", coffee="MIX MIX", roaster="MARO", mode="expert"),
]

SAMPLE_LOCAL_PROFILES = LocalProfilesResponse(
    active="0/0/0",
    profiles=list(SAMPLE_LOCAL_PROFILES_LIST),
)

SAMPLE_ID_TOKEN = make_jwt(
    {
        "sub": "user-sub-001",
        "name": "Barista Test",
        "preferred_username": "barista@example.com",
        "equipment": SAMPLE_MACHINE_ID,
    }
)

SAMPLE_ACCESS_TOKEN = make_jwt(
    {
        "sub": "user-sub-001",
        "scp": "Shots.Read",
        "equipment": SAMPLE_MACHINE_ID,
    }
)

SAMPLE_STATS: list[dict[str, Any]] = [
    {
        "machineId": SAMPLE_MACHINE_ID,
        "version": "2.1.37",
        "shots_since_reset": 124,
        "shots_since_backflush": 10,
        "shots_since_descale": 24,
        "water_used_since_reset": 2467.25,
        "water_used_since_descale": 2467.25,
        "energy_used_since_reset": 3_600_000.0,  # exactly 1.0 kWh
        "on_time_since_reset": 36_000.0,  # exactly 10.0 hours
    }
]


def build_sample_shot(
    *,
    shot_id: str = "geiwacu",
    shared: bool = False,
    marked_as_recipe: bool = False,
    feedback_grind: float = 1.02,
    channeling: bool = False,
) -> dict[str, Any]:
    """Build a realistic 10 Hz MARO shot payload matching live API responses."""
    times = [round(i * 0.5, 2) for i in range(60)]  # 0..29.5 s
    if channeling:
        pressure = [9.0 + (1.8 if i % 2 == 0 else -1.8) for i in range(60)]
        flow = [2.2 + (1.2 if i % 2 == 0 else -1.0) for i in range(60)]
    else:
        pressure = [0.0, 0.5, 1.5, 3.0, 5.5, 7.8] + [8.9] * 48 + [8.2, 7.0, 5.5, 4.0, 3.8, 3.6]
        flow = [6.0, 5.5, 4.2, 2.5, 1.6, 1.4] + [1.5] * 48 + [1.4, 1.3, 1.2, 1.1, 1.1, 1.0]
    p_target = [0.0, 0.5, 2.0, 4.0, 6.0, 8.0] + [9.0] * 54
    f_target = [6.0] * 6 + [1.5] * 54
    weight = [0.0] * 6 + [round((i - 5) * 0.65, 2) for i in range(6, 60)]
    volume = [0.0] * 5 + [round((i - 4) * 0.68, 2) for i in range(5, 60)]

    return {
        "shotId": shot_id,
        "machineId": SAMPLE_MACHINE_ID,
        "diaryId": 1795769604,
        "version": "2.1.37",
        "brew_temp": 92,
        "coffee": {"name": "Startup Sip"},
        "roaster": {"name": "MARO"},
        "profile": {"name": "Espresso"},
        "pressure": pressure,
        "flow": flow,
        "pressure_target": p_target,
        "flow_target": f_target,
        "time": times,
        "volume": volume,
        "weight": weight,
        "date": "27.11.26 09:53",
        "dose": 18,
        "yield": 35.1,
        "grind_size": 95,
        "feedback_grind": feedback_grind,
        "ui_mode": 0,
        "duration": 29.5,
        "shared": shared,
        "markedAsRecipe": marked_as_recipe,
        "stage_times": [0, 2.5],
        "stage_types": [0, 1],
        "stage_targets": [[6, 6], [9, 9]],
        "stage_limit": [0, 0],
    }


def build_sample_shot_stats() -> dict[str, Any]:
    """Build realistic /api/v1/shotStat payload with today's date included."""
    today = dt_util.now().date().isoformat()
    return {
        "daily": [
            {"date": "2026-11-17", "recordCount": 4, "totalDose": 72.0, "totalOutput": 144.0},
            {"date": today, "recordCount": 2, "totalDose": 36.0, "totalOutput": 71.5},
        ],
        "coffee": [
            {
                "roasterCounts": [{"_id": "MARO", "usageCount": 6}],
                "coffeeCounts": [
                    {"_id": "Startup Sip", "usageCount": 4, "totalDose": 72.0},
                    {"_id": "MIX MIX", "usageCount": 2, "totalDose": 36.0},
                ],
                "profileCounts": [
                    {"_id": "Espresso", "usageCount": 5},
                    {"_id": "Blooming Shot", "usageCount": 1},
                ],
            }
        ],
    }


SAMPLE_SHOTS_LIST: dict[str, Any] = {
    "shots": [
        {
            "shotId": "geiwacu",
            "diaryId": 1795769604,
            "machineId": SAMPLE_MACHINE_ID,
            "brew_temp": 92,
            "coffee": {"name": "Startup Sip"},
            "roaster": {"name": "MARO"},
            "profile": {"name": "Espresso"},
            "date": "27.11.26 09:53",
            "dose": 18,
            "yield": 35.1,
            "duration": 29.5,
            "shared": False,
            "markedAsRecipe": False,
        },
        {
            "shotId": "abcdefg",
            "diaryId": 1795760000,
            "machineId": SAMPLE_MACHINE_ID,
            "brew_temp": 93,
            "coffee": {"name": "MIX MIX"},
            "roaster": {"name": "MARO"},
            "profile": {"name": "Blooming Shot"},
            "date": "26.11.26 08:15",
            "dose": 16,
            "yield": 40.0,
            "duration": 42.0,
            "shared": True,
            "markedAsRecipe": True,
        },
    ],
    "page": 1,
    "pageSize": 20,
    "totalCount": 21,
    "totalPages": 2,
}

SAMPLE_PROFILE_TEMPLATE: dict[str, Any] = {
    "id": 4,
    "name": "Espresso geiwacu",
    "roaster_name": "MARO",
    "coffee_name": "Startup Sip",
    "brew_temp": 92,
    "dose": 18,
    "yield": 36,
    "stop_active": True,
    "stop_time": 32,
    "stop_volume": 50.65,
    "grind_size": 95,
    "ui_mode": 0,
    "stages": [
        {
            "flow_target": [[0, 6], [0, 6]],
            "pressure_target": [[0, -1], [0, -1]],
            "exit_pressure": [1, 0.1],
            "exit_time": [0, -1],
            "exit_volume": [0, -1],
            "exit_flow": [0, -1],
        }
    ],
}

SAMPLE_COFFEES: list[dict[str, Any]] = [
    {
        "id": "d378f653-4a73-429d-9623-a9f22684b1bd",
        "name": "MIX MIX",
        "origin": "Brasilien, Indien, Kolumbien",
        "description": "Klassisch-Schokoladig",
        "roaster": {"id": "maro-leipzig-de", "name": "MARO", "place": "Leipzig DE"},
        "shotcodes": [{"name": "Kurz und Knackig", "code": "mixmixa"}],
        "url": "https://maro.coffee/products/maro-mix-mix",
    }
]

SAMPLE_ROASTERS: list[dict[str, Any]] = [
    {"id": "maro-leipzig-de", "name": "MARO", "place": "Leipzig DE", "url": "https://maro.coffee"}
]

SAMPLE_CHANGELOG: list[str] = [
    '<h1><a name="p-4478-changelog-version-21-1"></a>Changelog Version 2.1</h1><p>New Bluetooth scales.</p>'
]

SAMPLE_VIDEO: dict[str, Any] = {
    "videoId": "tekMsfDmRbs",
    "title": "MARO Filtersieb",
    "published": "2026-11-22T16:00:12+00:00",
    "link": "https://www.youtube.com/watch?v=tekMsfDmRbs",
}


def make_config_entry_data() -> dict[str, Any]:
    """Build valid cloud-only ConfigEntry.data for MARO Model 1."""
    return {
        CONF_ACCESS_TOKEN: SAMPLE_ACCESS_TOKEN,
        CONF_REFRESH_TOKEN: "refresh-token-valid",
        CONF_ID_TOKEN: SAMPLE_ID_TOKEN,
        CONF_EXPIRES_AT: time.time() + 3600,
        CONF_ACCOUNT_SUB: "user-sub-001",
        CONF_EMAIL: "barista@example.com",
        CONF_DISPLAY_NAME: "Barista Test",
        CONF_MACHINE_IDS: [SAMPLE_MACHINE_ID],
    }


def make_local_config_entry_data() -> dict[str, Any]:
    """Build valid local-only ConfigEntry.data for MARO Model 1 Firmware 2.2+."""
    return {
        CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST,
        CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
        CONF_LOCAL_VERIFY_SSL: False,
    }


def make_hybrid_config_entry_data() -> dict[str, Any]:
    """Build valid hybrid (Local + Cloud) ConfigEntry.data for MARO Model 1."""
    return {
        **make_local_config_entry_data(),
        **make_config_entry_data(),
    }


@pytest.fixture
def mock_maro_local_api() -> MagicMock:
    """Create a fully mocked MaroLocalApiClient returning live-verified Firmware 2.2 payloads."""
    state: dict[str, Any] = {
        "status": "idle",
        "active": "0/0/0",
        "profiles": list(SAMPLE_LOCAL_PROFILES_LIST),
        "status_error": None,
    }
    api = MagicMock()
    api.host = SAMPLE_LOCAL_HOST
    api.base_url = f"https://{SAMPLE_LOCAL_HOST}"
    api.verify_ssl = False

    async def _get_status() -> str:
        if state["status_error"] is not None:
            raise state["status_error"]
        return state["status"]

    async def _send_action(action: str) -> str:
        state["status"] = "preheating" if action == "preheat" else "sleeping"
        return state["status"]

    async def _get_profiles() -> LocalProfilesResponse:
        return LocalProfilesResponse(
            active=state["active"],
            profiles=list(state["profiles"]),
        )

    async def _select_profile(profile_id: str) -> LocalProfilesResponse:
        state["active"] = profile_id
        return LocalProfilesResponse(
            active=profile_id,
            profiles=list(state["profiles"]),
        )

    async def _preheat() -> str:
        return await _send_action("preheat")

    async def _sleep() -> str:
        return await _send_action("sleep")

    api._state = state
    api.async_get_status = AsyncMock(side_effect=_get_status)
    api.async_send_action = AsyncMock(side_effect=_send_action)
    api.async_preheat = AsyncMock(side_effect=_preheat)
    api.async_sleep = AsyncMock(side_effect=_sleep)
    api.async_get_profiles = AsyncMock(side_effect=_get_profiles)
    api.async_select_profile = AsyncMock(side_effect=_select_profile)
    api.async_test_connection = AsyncMock(
        side_effect=lambda: ("idle", SAMPLE_LOCAL_PROFILES)
    )
    return api


@pytest.fixture
def mock_maro_api() -> MagicMock:
    """Create a fully mocked MaroApiClient returning live-verified payloads."""
    api = MagicMock()
    api.rate_limited_remaining = 0.0
    api.build_share_url.side_effect = lambda sid: f"https://share.maro.coffee/{sid}"
    api.async_get_stats = AsyncMock(return_value=[dict(SAMPLE_STATS[0])])
    api.async_get_shot_stats = AsyncMock(return_value=build_sample_shot_stats())
    api.async_get_latest_shot = AsyncMock(return_value=build_sample_shot())
    api.async_get_shots_list = AsyncMock(return_value=dict(SAMPLE_SHOTS_LIST))
    api.async_get_shot_detail = AsyncMock(return_value=build_sample_shot(shot_id="abcdefg", shared=True))
    api.async_get_shared_shot = AsyncMock(return_value=build_sample_shot(shot_id="abcdefg", shared=True))
    api.async_get_profile_template = AsyncMock(return_value=dict(SAMPLE_PROFILE_TEMPLATE))
    api.async_search_profiles = AsyncMock(
        return_value={"shots": SAMPLE_SHOTS_LIST["shots"], "page": 1, "pageSize": 10, "totalCount": 2, "totalPages": 1}
    )
    api.async_get_maro_year = AsyncMock(return_value=None)
    api.async_get_coffees = AsyncMock(return_value=list(SAMPLE_COFFEES))
    api.async_search_coffees = AsyncMock(return_value=list(SAMPLE_COFFEES))
    api.async_get_roasters = AsyncMock(return_value=list(SAMPLE_ROASTERS))
    api.async_get_changelog = AsyncMock(return_value=list(SAMPLE_CHANGELOG))
    api.async_get_home_changelog = AsyncMock(return_value=[])
    api.async_get_events = AsyncMock(return_value=[])
    api.async_get_latest_video = AsyncMock(return_value=dict(SAMPLE_VIDEO))
    api.async_get_forum_posts = AsyncMock(return_value=[])
    api.async_set_shot_shared = AsyncMock(side_effect=lambda sid, shared: {"shotId": sid, "shared": shared})
    api.async_set_shot_recipe = AsyncMock(side_effect=lambda sid, mark: {"shotId": sid, "markedAsRecipe": mark})
    api.async_create_coffee = AsyncMock(side_effect=lambda data: {"id": "new-coffee-1", **data})
    api.async_change_display_name = AsyncMock(side_effect=lambda name: {"newName": name})
    return api


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: Any) -> None:
    """Enable custom integrations for all Home Assistant tests."""
    return None
