"""Tests for MARO Model 1 Home Assistant Services (Local & Cloud) and WebSocket API."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.api import MaroApiError
from custom_components.maro_model_1.const import (
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_LOCAL_CERTIFICATE,
    DOMAIN,
)
from custom_components.maro_model_1.tls import KNOWN_MARO_CERTIFICATES

from .conftest import (
    SAMPLE_LOCAL_HOST,
    make_config_entry_data,
    make_hybrid_config_entry_data,
    make_local_config_entry_data,
)


async def _setup_entry(
    hass: HomeAssistant,
    mock_maro_api: MagicMock | None = None,
    mock_maro_local_api: MagicMock | None = None,
    *,
    mode: str = "cloud",
    options: dict[str, Any] | None = None,
) -> MockConfigEntry:
    if mode == "local":
        data = {**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]}
        unique_id = f"local_{SAMPLE_LOCAL_HOST}"
    elif mode == "hybrid":
        data = {**make_hybrid_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]}
        unique_id = "user-sub-001"
    else:
        data = make_config_entry_data()
        unique_id = "user-sub-001"

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=unique_id,
        data=data,
        options=options or {},
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
        patch(
            "custom_components.maro_model_1.MaroLocalApiClient",
            return_value=mock_maro_local_api,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_multiple_entries_require_an_explicit_target_during_reload(
    hass: HomeAssistant, mock_maro_local_api: MagicMock, hass_ws_client: MagicMock
) -> None:
    """Even a temporarily unloaded second entry makes the default ambiguous."""
    entry = await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    other = MockConfigEntry(domain=DOMAIN, unique_id="other", data=make_config_entry_data())
    other.add_to_hass(hass)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "sleep", {}, blocking=True, return_response=True)
    mock_maro_local_api.async_send_action.assert_not_awaited()
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/get_state"})
    assert not (await client.receive_json())["success"]
    await client.send_json({"id": 2, "type": f"{DOMAIN}/get_state", "entry_id": entry.entry_id})
    assert (await client.receive_json())["result"]["entry_id"] == entry.entry_id
    await hass.services.async_call(
        DOMAIN, "sleep", {"entry_id": entry.entry_id}, blocking=True, return_response=True
    )
    mock_maro_local_api.async_send_action.assert_awaited_once()


async def test_stats_calendar_and_range_validation(
    hass: HomeAssistant, mock_maro_api: MagicMock, hass_ws_client: MagicMock
) -> None:
    """Services and WS use HA dates and reject the same incomplete or invalid ranges."""
    await _setup_entry(hass, mock_maro_api)
    client = await hass_ws_client(hass)
    mock_maro_api.async_get_shot_stats.reset_mock()
    for i, payload in enumerate((
        {"start_date": "2026-01-01"},
        {"end_date": "2026-01-01", "days": 7},
        {"start_date": "2026-02-30", "end_date": "2026-03-02"},
        {"start_date": "9999-12-31", "end_date": "9999-12-31"},
        {"start_date": "2026-02-02", "end_date": "2026-02-01"},
        {"start_date": "2026-01-01", "end_date": "2026-04-11"},
    ), 1):
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(
                DOMAIN, "get_shot_stats", payload, blocking=True, return_response=True
            )
        await client.send_json({"id": i, "type": f"{DOMAIN}/shot_stats", **payload})
        assert not (await client.receive_json())["success"]
    mock_maro_api.async_get_shot_stats.assert_not_awaited()
    await client.send_json({"id": 7, "type": f"{DOMAIN}/shot_stats", "days": 100})
    result = (await client.receive_json())["result"]
    today = dt_util.now().date()
    assert date.fromisoformat(result["end_date"]) == today
    assert date.fromisoformat(result["start_date"]) == today - timedelta(days=99)


async def test_recipe_partial_success_refreshes_and_invalidates(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """The recipe PATCH persists even if the following share PATCH fails."""
    entry = await _setup_entry(hass, mock_maro_api, options={CONF_ENABLE_WRITE_ACTIONS: True})
    admin = await hass.auth.async_create_user("Barista", group_ids=[GROUP_ID_ADMIN])
    coord = entry.runtime_data
    await coord.async_get_shot_detail_cached("abcdefg")
    assert "abcdefg" in coord._shot_detail_cache
    mock_maro_api.async_set_shot_shared.side_effect = MaroApiError("sharing rejected")
    mock_maro_api.async_get_latest_shot.reset_mock()
    with pytest.raises(HomeAssistantError, match="marked as a recipe, but sharing failed"):
        await hass.services.async_call(
            DOMAIN, "mark_as_recipe",
            {"shot_id": "abcdefg", "mark_as_recipe": True, "auto_share": True},
            blocking=True, return_response=True, context=Context(user_id=admin.id),
        )
    mock_maro_api.async_set_shot_recipe.assert_awaited_once_with("abcdefg", True)
    mock_maro_api.async_get_latest_shot.assert_awaited_once()
    assert "abcdefg" not in coord._shot_detail_cache


async def test_local_services_and_cloud_guard(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """Verify local preheat/sleep/select_profile/get_local_profiles services & cloud-only guard."""
    await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")

    # 1. preheat & sleep
    res_sleep = await hass.services.async_call(
        DOMAIN, "sleep", {}, blocking=True, return_response=True
    )
    assert res_sleep == {"status": "sleeping"}

    res_preheat = await hass.services.async_call(
        DOMAIN, "preheat", {}, blocking=True, return_response=True
    )
    assert res_preheat == {"status": "preheating"}

    # 2. select_profile by ID and by formatted label
    res_prof = await hass.services.async_call(
        DOMAIN, "select_profile", {"profile_id": "0/1/2"}, blocking=True, return_response=True
    )
    assert res_prof["active"] == "0/1/2"
    assert res_prof["active_profile"]["name"] == "KARACHO"

    res_prof_label = await hass.services.async_call(
        DOMAIN,
        "select_profile",
        {"profile_id": "MARO · Startup Sip — Espresso (Extreme)"},
        blocking=True,
        return_response=True,
    )
    assert res_prof_label["active"] == "0/0/2"

    # Invalid profile_id raises ServiceValidationError
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "select_profile", {"profile_id": "nonexistent"}, blocking=True, return_response=True
        )

    # 3. get_local_profiles
    profiles = await hass.services.async_call(
        DOMAIN, "get_local_profiles", {"refresh": True}, blocking=True, return_response=True
    )
    assert profiles["status"] == "preheating"
    assert profiles["active"] == "0/0/2"
    assert len(profiles["profiles"]) == 5

    # 4. Cloud services fail cleanly with ServiceValidationError in Local-only mode
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "list_shots", {}, blocking=True, return_response=True
        )


async def test_local_services_fail_on_cloud_only_entry(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify local services raise ServiceValidationError when local API is not configured."""
    await _setup_entry(hass, mock_maro_api=mock_maro_api, mode="cloud")
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "preheat", {}, blocking=True, return_response=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "select_profile", {"profile_id": "0/0/0"}, blocking=True, return_response=True
        )


async def test_read_only_default_blocks_writes_and_omits_destructive_services(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify destructive services do not exist and cloud write services are blocked in read-only mode."""
    await _setup_entry(hass, mock_maro_api)

    # Destructive services MUST NOT be registered
    assert not hass.services.has_service(DOMAIN, "delete_shot")
    assert not hass.services.has_service(DOMAIN, "register_machine")
    assert not hass.services.has_service(DOMAIN, "remove_machine")

    # Write services MUST fail in default read-only mode
    for service, payload in (
        ("share_shot", {"shot_id": "geiwacu", "shared": True}),
        ("mark_as_recipe", {"shot_id": "geiwacu", "mark_as_recipe": True}),
        ("create_coffee", {"name": "Kenya AA"}),
        ("change_display_name", {"new_name": "Coffee Nerd"}),
    ):
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(
                DOMAIN, service, payload, blocking=True, return_response=True
            )

    # Read/query services still work in read-only mode
    detail = await hass.services.async_call(
        DOMAIN, "get_shot_detail", {"shot_id": "abcdefg", "include_curves": False}, blocking=True, return_response=True
    )
    assert "pressure" not in detail["shot"]
    assert detail["analytics"]["brew_ratio"] == 1.95


async def test_write_and_query_services_require_opt_in_and_admin(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Test opt-in MARO Model 1 cloud write services enforce HA admin role and query services work."""
    entry = await _setup_entry(hass, mock_maro_api, options={CONF_ENABLE_WRITE_ACTIONS: True})
    entry.runtime_data.auth.async_get_valid_access_token = AsyncMock(return_value="tok")

    admin_user = await hass.auth.async_create_user("Admin Barista", group_ids=[GROUP_ID_ADMIN])
    guest_user = await hass.auth.async_create_user("Guest User", group_ids=[GROUP_ID_USER])
    admin_ctx = Context(user_id=admin_user.id)
    guest_ctx = Context(user_id=guest_user.id)

    # Non-admin MUST be rejected with Unauthorized even when write actions are enabled
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "share_shot",
            {"shot_id": "geiwacu", "shared": True},
            blocking=True,
            return_response=True,
            context=guest_ctx,
        )

    # share_shot (admin)
    res = await hass.services.async_call(
        DOMAIN,
        "share_shot",
        {"shot_id": "geiwacu", "shared": True},
        blocking=True,
        return_response=True,
        context=admin_ctx,
    )
    assert res["share_url"] == "https://share.maro.coffee/geiwacu"

    # mark_as_recipe (admin)
    res = await hass.services.async_call(
        DOMAIN,
        "mark_as_recipe",
        {"shot_id": "geiwacu", "mark_as_recipe": True},
        blocking=True,
        return_response=True,
        context=admin_ctx,
    )
    assert res["marked_as_recipe"] is True

    # create_coffee (admin)
    res = await hass.services.async_call(
        DOMAIN,
        "create_coffee",
        {"name": "Kenya AA", "roaster": "MARO", "origin": "Nyeri"},
        blocking=True,
        return_response=True,
        context=admin_ctx,
    )
    assert res["coffee"]["name"] == "Kenya AA"

    # change_display_name (admin)
    res = await hass.services.async_call(
        DOMAIN,
        "change_display_name",
        {"new_name": "Coffee Nerd"},
        blocking=True,
        return_response=True,
        context=admin_ctx,
    )
    assert res["display_name"] == "Coffee Nerd"

    # Query services (SupportsResponse.ONLY)
    detail = await hass.services.async_call(
        DOMAIN, "get_shot_detail", {"shot_id": "abcdefg", "include_curves": False}, blocking=True, return_response=True
    )
    assert "pressure" not in detail["shot"]
    assert detail["analytics"]["brew_ratio"] == 1.95

    listed = await hass.services.async_call(
        DOMAIN, "list_shots", {"page": 1, "page_size": 5}, blocking=True, return_response=True
    )
    assert listed["totalCount"] == 21

    stats = await hass.services.async_call(
        DOMAIN, "get_shot_stats", {"days": 30}, blocking=True, return_response=True
    )
    assert "daily" in stats["stats"]

    prof = await hass.services.async_call(
        DOMAIN, "get_profile_template", {"shot_id": "geiwacu"}, blocking=True, return_response=True
    )
    assert prof["profile"]["name"] == "Espresso geiwacu"

    found = await hass.services.async_call(
        DOMAIN, "search_profiles", {"query": "MARO", "recipes_only": True}, blocking=True, return_response=True
    )
    assert len(found["shots"]) == 2

    coffees = await hass.services.async_call(
        DOMAIN, "search_coffees", {"query": "MIX"}, blocking=True, return_response=True
    )
    assert len(coffees["coffees"]) == 1


async def test_websocket_commands_hybrid(
    hass: HomeAssistant,
    hass_ws_client: MagicMock,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Test all WebSocket API endpoints in Hybrid mode (local live state + cloud telemetry)."""
    await _setup_entry(
        hass,
        mock_maro_api=mock_maro_api,
        mock_maro_local_api=mock_maro_local_api,
        mode="hybrid",
    )
    client = await hass_ws_client(hass)

    # 1. get_state (includes both local and cloud payloads!)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/get_state"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert msg["result"]["ready"] is True
    assert msg["result"]["cloud_enabled"] is True
    assert msg["result"]["local_enabled"] is True
    assert msg["result"]["local"]["status"] == "idle"
    assert msg["result"]["local"]["active_profile_id"] == "0/0/0"
    assert len(msg["result"]["local"]["profiles"]) == 5
    assert msg["result"]["write_actions_enabled"] is False
    assert msg["result"]["latest_shot"]["shotId"] == "geiwacu"
    assert len(msg["result"]["latest_shot"]["pressure"]) == 60
    assert msg["result"]["machines"][0]["energy_kwh"] == 1.0

    # 2. shot_detail
    await client.send_json({"id": 2, "type": f"{DOMAIN}/shot_detail", "shot_id": "abcdefg"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert msg["result"]["shot"]["shotId"] == "abcdefg"
    assert msg["result"]["analytics"]["brew_ratio"] == 1.95

    # 3. shots_list
    await client.send_json({"id": 3, "type": f"{DOMAIN}/shots_list", "page": 1, "page_size": 10})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert msg["result"]["totalCount"] == 21

    # 4. shot_stats
    await client.send_json({"id": 4, "type": f"{DOMAIN}/shot_stats", "days": 7})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert "stats" in msg["result"]

    # 5. profile_template
    await client.send_json({"id": 5, "type": f"{DOMAIN}/profile_template", "shot_id": "geiwacu"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert msg["result"]["profile"]["name"] == "Espresso geiwacu"

    # 6. search_profiles
    await client.send_json({"id": 6, "type": f"{DOMAIN}/search_profiles", "query": "MARO"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert len(msg["result"]["shots"]) == 2

    # 7. coffees
    await client.send_json({"id": 7, "type": f"{DOMAIN}/coffees"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert len(msg["result"]["coffees"]) == 1

    # 8. maro_year
    await client.send_json({"id": 8, "type": f"{DOMAIN}/maro_year"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert msg["result"]["maro_year"] is None


async def test_websocket_local_only_mode(
    hass: HomeAssistant,
    hass_ws_client: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Verify WebSocket get_state works in Local-only mode and cloud commands fail cleanly."""
    await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    client = await hass_ws_client(hass)

    await client.send_json({"id": 1, "type": f"{DOMAIN}/get_state"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert msg["result"]["ready"] is True
    assert msg["result"]["local_enabled"] is True
    assert msg["result"]["cloud_enabled"] is False
    assert msg["result"]["local"]["status"] == "idle"
    assert msg["result"]["machines"] == []

    await client.send_json({"id": 2, "type": f"{DOMAIN}/shots_list"})
    err_msg = await client.receive_json()
    assert err_msg["success"] is False
    assert err_msg["error"]["code"] == "cloud_not_configured"
