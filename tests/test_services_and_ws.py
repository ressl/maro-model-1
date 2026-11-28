"""Tests for MARO Model 1 Home Assistant Services and WebSocket API."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.const import DOMAIN

from .conftest import make_config_entry_data


async def _setup_entry(hass: HomeAssistant, mock_maro_api: MagicMock) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        data=make_config_entry_data(),
    )
    entry.add_to_hass(hass)
    with patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_write_and_query_services(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Test all MARO Model 1 write and SupportsResponse query services."""
    entry = await _setup_entry(hass, mock_maro_api)
    entry.runtime_data.auth.async_get_valid_access_token = AsyncMock(return_value="tok")

    # share_shot
    res = await hass.services.async_call(
        DOMAIN, "share_shot", {"shot_id": "geiwacu", "shared": True}, blocking=True, return_response=True
    )
    assert res["share_url"] == "https://share.maro.coffee/geiwacu"

    # mark_as_recipe
    res = await hass.services.async_call(
        DOMAIN, "mark_as_recipe", {"shot_id": "geiwacu", "mark_as_recipe": True}, blocking=True, return_response=True
    )
    assert res["marked_as_recipe"] is True

    # delete_shot safety guard (confirm=False MUST fail)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "delete_shot", {"shot_id": "geiwacu", "confirm": False}, blocking=True, return_response=True
        )
    res = await hass.services.async_call(
        DOMAIN, "delete_shot", {"shot_id": "geiwacu", "confirm": True}, blocking=True, return_response=True
    )
    assert res["deleted"] is True

    # create_coffee
    res = await hass.services.async_call(
        DOMAIN,
        "create_coffee",
        {"name": "Kenya AA", "roaster": "MARO", "origin": "Nyeri"},
        blocking=True,
        return_response=True,
    )
    assert res["coffee"]["name"] == "Kenya AA"

    # change_display_name
    res = await hass.services.async_call(
        DOMAIN, "change_display_name", {"new_name": "Coffee Nerd"}, blocking=True, return_response=True
    )
    assert res["display_name"] == "Coffee Nerd"

    # register_machine validation + success
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "register_machine", {"serial_number": "bad"}, blocking=True, return_response=True
        )
    res = await hass.services.async_call(
        DOMAIN, "register_machine", {"serial_number": "87654321"}, blocking=True, return_response=True
    )
    assert res["registered"] is True

    # remove_machine guard + success
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "remove_machine", {"machine_id": "12345678", "confirm": False}, blocking=True, return_response=True
        )
    res = await hass.services.async_call(
        DOMAIN, "remove_machine", {"machine_id": "12345678", "confirm": True}, blocking=True, return_response=True
    )
    assert res["removed"] is True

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


async def test_websocket_commands(
    hass: HomeAssistant, hass_ws_client: MagicMock, mock_maro_api: MagicMock
) -> None:
    """Test all WebSocket API endpoints powering the custom Lovelace cards."""
    await _setup_entry(hass, mock_maro_api)
    client = await hass_ws_client(hass)

    # 1. get_state
    await client.send_json({"id": 1, "type": f"{DOMAIN}/get_state"})
    msg = await client.receive_json()
    assert msg["success"] is True
    assert msg["result"]["ready"] is True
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
