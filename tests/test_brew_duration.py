"""Last completed local brew duration across restarts, upgrades and entry reloads."""

from unittest.mock import patch

from homeassistant.core import State
import pytest
from pytest_homeassistant_custom_component.common import mock_restore_cache_with_extra_data

from .test_services_and_ws import _setup_entry

DURATION = "sensor.maro_model_1_last_brew_duration"
COUNTER = "sensor.maro_model_1_local_shots_total"
BREW = "event.maro_model_1_brew"
BREW_TIME = "2026-01-12T08:15:00.000+00:00"


@pytest.mark.parametrize("mode", ["local", "hybrid"])
async def test_upgrade_from_completed_event_and_reload(
    hass, mock_maro_local_api, mock_maro_api, mode
):
    """A pre-upgrade event can seed the sensor without replaying a shot."""
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(BREW, BREW_TIME),
                {"last_event_type": "brew_completed", "last_event_attributes": {"duration_s": 32}},
            ),
            (State(COUNTER, "11"), {"native_value": 11, "native_unit_of_measurement": "shots"}),
        ],
    )
    entry = await _setup_entry(hass, mock_maro_api, mock_maro_local_api, mode=mode)
    hub = entry.runtime_data
    local = hub.local_coordinator
    assert float(hass.states.get(DURATION).state) == 32
    assert hass.states.get(DURATION).attributes["unit_of_measurement"] == "s"
    assert hass.states.is_state(COUNTER, "11")
    assert hass.states.is_state(BREW, BREW_TIME)
    assert local.data.session_brew_count == 0
    assert not hub._post_brew_unsubs
    assert not hub.morning.data["samples"]

    # The next real completion supersedes the restored value.
    mock_maro_local_api._state["status"] = "brewing"
    await local.async_refresh()
    assert float(hass.states.get(DURATION).state) == 32
    local._brew_started_mono -= 26.5
    mock_maro_local_api._state["status"] = "idle"
    await local.async_refresh()
    await hass.async_block_till_done()
    measured = hass.states.get(BREW).attributes["duration_s"]
    assert measured >= 26.5
    # A delayed platform restore cannot replace a live reading.
    local.restore_brew_duration(99)
    local.restore_brew_duration(101, from_event=True)
    assert local.data.last_brew_duration == measured
    assert float(hass.states.get(DURATION).state) == measured

    # An aborted shot leaves only brew_started on the event entity. The sensor
    # must restore its own native seconds even when the event cannot help.
    for status in ("brewing", "panic", "sleeping"):
        mock_maro_local_api._state["status"] = status
        await local.async_refresh()
        await hass.async_block_till_done()
    assert hass.states.get(BREW).attributes["event_type"] == "brew_started"
    with (
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
    ):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    await entry.runtime_data.local_coordinator.async_refresh()
    assert float(hass.states.get(DURATION).state) == measured
    assert hass.states.is_state(COUNTER, "12")
    mock_maro_local_api.async_send_action.assert_not_called()


@pytest.mark.parametrize(
    ("stored", "unit", "event_type", "event_duration", "expected"),
    [
        (28.4, "s", "brew_completed", 17, 28.4),
        (0, "s", "brew_started", None, 0),
        (12, "min", "brew_completed", 24, 24),
        (None, "s", "brew_started", 27, None),
        (-1, "s", "brew_completed", None, None),
        ("unknown", "s", "brew_completed", -3, None),
        (float("nan"), "s", "brew_completed", True, None),
    ],
)
async def test_restore_duration_sources(
    hass, mock_maro_local_api, stored, unit, event_type, event_duration, expected
):
    """Prefer native seconds and reject invalid values and unfinished events."""
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(DURATION, "unknown"),
                {"native_value": stored, "native_unit_of_measurement": unit},
            ),
            (
                State(BREW, BREW_TIME),
                {"last_event_type": event_type, "last_event_attributes": {"duration_s": event_duration}},
            ),
        ],
    )
    entry = await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    await entry.runtime_data.local_coordinator.async_refresh()
    state = hass.states.get(DURATION).state
    if expected is None:
        assert state == "unknown"
    else:
        assert float(state) == expected
    assert hass.states.is_state(COUNTER, "0")
