"""Switching MARO Home sync does not change local machine control or delete the login."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.maro_model_1.api import MaroApiClient, MaroApiError
from custom_components.maro_model_1.const import (
    CONF_CLOUD_PAUSED,
    CONF_ENABLE_WRITE_ACTIONS,
    DOMAIN,
)

from .test_services_and_ws import _setup_entry

STATUS = "binary_sensor.maro_model_1_cloud_available"


async def send(ws, entry, num, enabled, **extra):
    await ws.send_json(
        {
            "id": num,
            "type": f"{DOMAIN}/set_cloud",
            "entry_id": entry.entry_id,
            "enabled": enabled,
            **extra,
        }
    )
    return await ws.receive_json()


@pytest.mark.parametrize("mode", ["cloud", "hybrid"])
async def test_pause_resume_and_restore(
    hass, mock_maro_api, mock_maro_local_api, hass_ws_client, mode
):
    entry = await _setup_entry(
        hass,
        mock_maro_api,
        mock_maro_local_api,
        mode=mode,
        options={CONF_ENABLE_WRITE_ACTIONS: True},
    )
    client = await hass_ws_client(hass)
    data = dict(entry.data)
    hub = entry.runtime_data
    plan = hub.morning
    assert hass.states.is_state(STATUS, "on")
    if mode == "hybrid":
        hub.schedule_post_brew_cloud_sync()
        assert hub._post_brew_unsubs
    assert (await send(client, entry, 1, False))["result"] == {"enabled": False}
    assert (await send(client, entry, 2, False))["success"]
    await hass.async_block_till_done()
    assert hub is entry.runtime_data and hub.morning is plan
    assert hub.cloud_configured and not hub.cloud_enabled
    assert not hub._post_brew_unsubs and hub.update_interval is None
    assert dict(entry.data) == {**data, CONF_CLOUD_PAUSED: True}
    assert hass.states.is_state(STATUS, "off")
    assert hass.states.is_state("sensor.maro_model_1_total_shots", "unavailable")
    assert hass.states.is_state("sensor.maro_model_1_last_shot", "unavailable")
    await client.send_json({"id": 3, "type": f"{DOMAIN}/get_state", "entry_id": entry.entry_id})
    state = (await client.receive_json())["result"]
    assert (
        state["cloud_configured"]
        and not state["cloud_enabled"]
        and not state["write_actions_enabled"]
    )
    assert state["latest_shot"] is None and not state["machines"]
    if mode == "hybrid":
        assert hass.states.is_state("sensor.maro_model_1_machine_status", "idle")
        assert state["local"]["status"] == "idle" and plan.active
    mock_maro_api.reset_mock()
    hub.schedule_post_brew_cloud_sync()
    assert not hub._post_brew_unsubs
    await hub.async_force_refresh()
    await hub.async_refresh()
    assert not await hub.async_check_for_new_shot()
    await client.send_json(
        {"id": 4, "type": f"{DOMAIN}/shot_stats", "entry_id": entry.entry_id, "days": 7}
    )
    assert not (await client.receive_json())["success"]
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN,
            "get_shot_stats",
            {"entry_id": entry.entry_id},
            blocking=True,
            return_response=True,
        )
    with (
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
        patch(
            "custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api
        ),
    ):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert hass.states.is_state(STATUS, "off")
    assert not entry.runtime_data.cloud_enabled
    assert not mock_maro_api.mock_calls
    assert (await send(client, entry, 5, True))["result"] == {"enabled": True}
    assert (await send(client, entry, 6, True))["success"]
    await hass.async_block_till_done()
    assert entry.runtime_data.cloud_available and entry.runtime_data.update_interval
    assert hass.states.is_state(STATUS, "on")
    assert not hass.states.is_state("sensor.maro_model_1_total_shots", "unavailable")
    assert mock_maro_api.async_get_stats.await_count == 1
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_local_only_requires_account(hass, mock_maro_local_api, hass_ws_client):
    entry = await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    ws = await hass_ws_client(hass)
    assert not (await send(ws, entry, 1, True))["success"]
    assert not entry.runtime_data.cloud_configured
    assert hass.states.is_state(STATUS, "off")
    assert CONF_CLOUD_PAUSED not in entry.data


async def test_only_admin_with_explicit_entry_and_boolean(
    hass, mock_maro_api, hass_ws_client, hass_read_only_access_token
):
    entry = await _setup_entry(hass, mock_maro_api)
    reader = await hass_ws_client(hass, access_token=hass_read_only_access_token)
    admin = await hass_ws_client(hass)
    assert not (await send(reader, entry, 1, False))["success"]
    assert not (await send(admin, entry, 1, False, entry_id=""))["success"]
    assert not (await send(admin, entry, 2, False, entry_id="other"))["success"]
    assert not (await send(admin, entry, 3, "false"))["success"]
    assert entry.runtime_data.cloud_enabled and CONF_CLOUD_PAUSED not in entry.data


async def test_pause_overlapping_poll_does_not_republish_cloud_data(hass, mock_maro_api):
    entry = await _setup_entry(hass, mock_maro_api)
    hub = entry.runtime_data
    started, release = asyncio.Event(), asyncio.Event()

    async def wait_for_stats():
        started.set()
        await release.wait()
        return []

    mock_maro_api.async_get_stats.side_effect = wait_for_stats
    hub._force_next_refresh = True
    poll = hass.async_create_task(hub.async_refresh())
    await asyncio.wait_for(started.wait(), timeout=3)
    pause = hass.async_create_task(hub.async_set_cloud_enabled(False))
    release.set()
    await asyncio.gather(poll, pause)
    assert not hub.cloud_enabled and not hub.data.recent_shots and not hub.data.latest_shot


async def test_resume_while_cloud_down_leaves_local_available(
    hass, mock_maro_api, mock_maro_local_api
):
    entry = await _setup_entry(hass, mock_maro_api, mock_maro_local_api, mode="hybrid")
    hub = entry.runtime_data
    await hub.async_set_cloud_enabled(False)
    mock_maro_api.async_get_stats.side_effect = MaroApiError("offline")
    await hub.async_set_cloud_enabled(True)
    assert hub.cloud_enabled and not hub.cloud_available
    assert hass.states.is_state(STATUS, "off")
    assert hass.states.is_state("sensor.maro_model_1_machine_status", "idle")
    mock_maro_api.async_get_stats.side_effect = None
    await hub.async_refresh()
    assert hass.states.is_state(STATUS, "on")


async def test_pause_during_token_refresh_stops_outgoing_request():
    session = MagicMock()
    auth = MagicMock()
    api = MaroApiClient(session, auth)

    async def pause(**_kwargs):
        api.paused = True
        return "fixture"

    auth.async_get_valid_access_token = AsyncMock(side_effect=pause)
    with pytest.raises(MaroApiError, match="paused"):
        await api.async_get_stats()
    with pytest.raises(MaroApiError, match="paused"):
        await api.async_get_stats()
    auth.async_get_valid_access_token.assert_awaited_once()
    session.request.assert_not_called()


@pytest.mark.parametrize(
    "filename",
    [
        "maro_model_1_dashboard.yaml",
        "maro_model_1_local_dashboard.yaml",
        "maro_model_1_mobile.yaml",
        "maro_model_1_with_mahlkoenig_dashboard.yaml",
    ],
)
def test_dashboard_visibility_tracks_cloud_without_hiding_controls(filename):
    from pathlib import Path

    import yaml

    views = yaml.safe_load((Path(__file__).parents[1] / "dashboards" / filename).read_text())[
        "views"
    ]

    def shown(item, state):
        return all(
            c["state"] == state for c in item.get("visibility", []) if c.get("entity") == STATUS
        )

    def visible(state):
        return [
            card
            for view in views
            for section in view["sections"]
            if shown(section, state)
            for card in section["cards"]
            if shown(card, state)
        ]

    paused = visible("off")
    enabled = visible("on")
    cloud_cards = {"custom:maro-shot-card", "custom:maro-stats-card", "custom:maro-explore-card"}
    assert cloud_cards.issubset({c["type"] for c in enabled})
    assert not cloud_cards.intersection(c["type"] for c in paused)
    for cards in (paused, enabled):
        assert any(c["type"] == "custom:maro-maintenance-card" for c in cards)
        if "mahlkoenig" in filename:
            assert any(c.get("entity", "").endswith("_local_grinder_recipe") for c in cards)
    assert not any(
        c["type"] == "statistics-graph" or "auto_sync" in c.get("entity", "") for c in paused
    )
