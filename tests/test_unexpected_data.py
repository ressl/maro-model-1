"""Unusual but possible answers must stay limited to the value they affect."""

from __future__ import annotations

from pathlib import Path

import aiohttp
from aioresponses import aioresponses
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.helpers.template import Template
from homeassistant.util.yaml import load_yaml
import pytest

from custom_components.maro_model_1.api import MaroApiAuthError, MaroApiClient
from custom_components.maro_model_1.auth import MaroAuthClient, TokenData
from custom_components.maro_model_1.const import DOMAIN, ENTRA_TOKEN_URL, EVENT_NEW_SHOT
from custom_components.maro_model_1.local_api import LocalProfile

from .conftest import SAMPLE_SHOTS_LIST, build_sample_shot
from .test_auth import AUTHORIZE_URL
from .test_services_and_ws import _setup_entry

BLUEPRINTS = Path(__file__).parents[1] / "blueprints/automation/maro_model_1"


def reauth_flows(hass):
    return [f for f in hass.config_entries.flow.async_progress() if f["context"]["source"] == SOURCE_REAUTH]


async def test_cloud_polling_survives_an_outage_at_the_daily_renewal(hass, mock_maro_api):
    """The session expires every 24 hours. A network failure then must not stop syncing."""
    entry = await _setup_entry(hass, mock_maro_api, mode="cloud")
    hub = entry.runtime_data
    async with aiohttp.ClientSession() as session:
        hub.api = MaroApiClient(
            session,
            MaroAuthClient(
                session,
                TokenData("old", "expired-rt", expires_at=0.0),
                email="barista@example.com",
                password="saved",
            ),
        )
        with aioresponses() as mocked:
            mocked.post(ENTRA_TOKEN_URL, status=400, payload={"error": "invalid_grant"})
            mocked.get(AUTHORIZE_URL, exception=aiohttp.ClientConnectionError("down"))
            await hub.async_refresh()
    await hass.async_block_till_done()

    assert not hub.last_update_success
    assert hub._unsub_refresh is not None  # The next poll is scheduled.
    assert not reauth_flows(hass)

    hub.api = mock_maro_api
    await hub.async_refresh()
    assert hub.last_update_success


async def test_unknown_profile_mode_only_affects_its_own_sensor(hass, mock_maro_local_api):
    entry = await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    state = mock_maro_local_api._state
    state["profiles"][0] = LocalProfile("0/0/0", "New", "Blend", "MARO", "ultra")
    state["status"] = "water_empty"
    await entry.runtime_data.local_coordinator.async_refresh_all()

    assert hass.states.get("sensor.maro_model_1_active_mode").state == "unknown"
    assert hass.states.get("binary_sensor.maro_model_1_water_tank_empty").state == "on"
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "water_empty"


@pytest.mark.parametrize(
    ("ui_mode", "label"), [(None, "explorer"), ("extreme?", "explorer"), (2, "extreme"), ("1", "expert")]
)
async def test_new_shot_is_announced_whatever_its_mode(hass, mock_maro_api, ui_mode, label):
    entry = await _setup_entry(hass, mock_maro_api, mode="cloud")
    events = []
    hass.bus.async_listen(EVENT_NEW_SHOT, events.append)
    mock_maro_api.async_get_latest_shot.return_value = {
        **build_sample_shot(shot_id="newshot"),
        "ui_mode": ui_mode,
    }
    first = {**SAMPLE_SHOTS_LIST["shots"][0], "shotId": "newshot"}
    mock_maro_api.async_get_shots_list.return_value = {
        **SAMPLE_SHOTS_LIST,
        "totalCount": 22,
        "shots": [first, *SAMPLE_SHOTS_LIST["shots"]],
    }
    for _ in range(2):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert entry.runtime_data.last_update_success
    assert [e.data["ui_mode"] for e in events] == [label]
    assert hass.states.get("sensor.maro_model_1_last_shot_mode").state == label


@pytest.mark.parametrize("action", ["sleep", "preheat"])
async def test_action_right_after_a_brew_still_counts_the_brew(hass, mock_maro_local_api, action):
    """The answer to an action can be the first status after the brew."""
    entry = await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    local = entry.runtime_data.local_coordinator
    events = []
    local.add_brew_event_listener(lambda event, data: events.append((event, data)))
    mock_maro_local_api._state["status"] = "brewing"
    await local.async_refresh()
    await local.async_send_action(action)
    await hass.async_block_till_done()
    await local.async_refresh()
    await hass.async_block_till_done()

    assert [name for name, _ in events] == ["brew_started", "brew_completed"]
    assert local.data.session_brew_count == 1
    assert events[1][1]["duration_s"] is not None
    assert local.data.last_brew_duration == events[1][1]["duration_s"]


async def test_rejected_login_in_the_post_brew_check_starts_reauth(
    hass, mock_maro_api, mock_maro_local_api
):
    """Nothing handles an exception raised from the post-brew timer."""
    entry = await _setup_entry(hass, mock_maro_api, mock_maro_local_api, mode="hybrid")
    mock_maro_api.async_get_shots_list.side_effect = MaroApiAuthError("rejected", status=401)
    assert await entry.runtime_data.async_check_for_new_shot() is False
    await hass.async_block_till_done()
    assert [f["handler"] for f in reauth_flows(hass)] == [DOMAIN]
    assert entry.runtime_data.local_coordinator.last_update_success


@pytest.mark.parametrize("suffix", ["", "_en"])
def test_notifications_show_a_placeholder_for_missing_values(hass, suffix):
    """A key that is present but null is not covered by a plain default()."""
    coach = load_yaml(str(BLUEPRINTS / f"barista_coach_notification{suffix}.yaml"))
    shot = dict.fromkeys(("dose_g", "yield_g", "brew_ratio", "duration_s"))
    body = coach["action"][0]["variables"]["body_txt"]
    text = Template(body, hass).async_render({"d": shot, "summary": ""})
    assert text.strip() == "?g → ?g (1:?) · ?s"
    text = Template(body, hass).async_render(
        {"d": {"dose_g": 18, "yield_g": 36.5, "brew_ratio": 2.0, "duration_s": 28}, "summary": ""}
    )
    assert text.strip() == "18g → 36.5g (1:2.0) · 28s"

    reminder = load_yaml(str(BLUEPRINTS / f"maintenance_reminder{suffix}.yaml"))
    variables = reminder["action"][0]["variables"]
    for key in ("bf_shots", "ds_shots"):
        missing = {"bf_entity": "sensor.missing", "ds_entity": "sensor.missing"}
        assert Template(variables[key], hass).async_render(missing) == "?"
