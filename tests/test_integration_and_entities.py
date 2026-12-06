"""End-to-end integration setup, entity, coordinator, and event tests for MARO Model 1."""

from __future__ import annotations

import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import ATTR_DEVICE_CLASS, ATTR_UNIT_OF_MEASUREMENT, STATE_OFF, STATE_ON
from homeassistant.core import Context, Event, HomeAssistant
from homeassistant.exceptions import Unauthorized
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.const import (
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_SMART_PLUG_SWITCH,
    DOMAIN,
    EVENT_NEW_SHOT,
    SMART_PLUG_OFF_GRACE_SECONDS,
)

from .conftest import SAMPLE_SHOTS_LIST, build_sample_shot, make_config_entry_data


async def _setup_integration(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    *,
    options: dict[str, Any] | None = None,
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        title="MARO Model 1 (Barista Test)",
        data=make_config_entry_data(),
        options=options or {},
    )
    entry.add_to_hass(hass)

    with patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_setup_entities_values_and_energy_water_classes(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify all 8 platforms register cleanly with correct values, units, and Energy/Water classes."""
    entry = await _setup_integration(hass, mock_maro_api)

    # Machine sensors (Energy & Water Dashboard compatible)
    energy = hass.states.get("sensor.maro_model_1_total_energy_used")
    assert energy is not None
    assert float(energy.state) == 1.0
    assert energy.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.ENERGY
    assert energy.attributes["state_class"] == SensorStateClass.TOTAL_INCREASING
    assert energy.attributes[ATTR_UNIT_OF_MEASUREMENT] == "kWh"

    water = hass.states.get("sensor.maro_model_1_total_water_used")
    assert water is not None
    assert float(water.state) == 2.467
    assert water.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.WATER
    assert water.attributes["state_class"] == SensorStateClass.TOTAL_INCREASING
    assert water.attributes[ATTR_UNIT_OF_MEASUREMENT] == "L"

    on_time = hass.states.get("sensor.maro_model_1_total_on_time")
    assert on_time is not None and float(on_time.state) == 10.0

    shots_total = hass.states.get("sensor.maro_model_1_total_shots")
    assert shots_total is not None and int(shots_total.state) == 124

    # Latest shot & analytics sensors
    last_shot = hass.states.get("sensor.maro_model_1_last_shot")
    assert last_shot is not None
    assert last_shot.state == "MARO – Startup Sip"
    assert last_shot.attributes["shot_id"] == "geiwacu"

    ratio = hass.states.get("sensor.maro_model_1_last_shot_brew_ratio")
    assert ratio is not None and float(ratio.state) == 1.95

    grind_fb = hass.states.get("sensor.maro_model_1_last_shot_grind_feedback")
    assert grind_fb is not None and grind_fb.state == "perfect"

    shots_today = hass.states.get("sensor.maro_model_1_shots_today")
    assert shots_today is not None and int(shots_today.state) == 2

    fav_coffee = hass.states.get("sensor.maro_model_1_favorite_coffee_30_days")
    assert fav_coffee is not None and fav_coffee.state == "Startup Sip"

    # Binary sensors
    assert hass.states.get("binary_sensor.maro_model_1_backflush_due").state == STATE_OFF
    assert hass.states.get("binary_sensor.maro_model_1_descale_due").state == STATE_OFF
    assert hass.states.get("binary_sensor.maro_model_1_last_shot_channeling_suspected").state == STATE_OFF

    # Update entity (2.1.37 vs changelog 2.1 -> up to date -> off)
    upd = hass.states.get("update.maro_model_1_firmware")
    assert upd is not None
    assert upd.state == STATE_OFF
    assert upd.attributes["installed_version"] == "2.1.37"

    # Read-only by default: write switches & display_name text entity MUST NOT be created
    assert hass.states.get("switch.maro_model_1_share_latest_shot") is None
    assert hass.states.get("switch.maro_model_1_mark_latest_shot_as_recipe") is None
    assert hass.states.get("text.maro_model_1_account_display_name") is None

    # Verify every active entity ID referenced in dashboards/maro_model_1_dashboard.yaml exists!
    import pathlib
    import re

    dash_path = pathlib.Path("dashboards/maro_model_1_dashboard.yaml")
    dash_yaml = await hass.async_add_executor_job(dash_path.read_text, "utf-8")
    active_lines = "\n".join(
        line for line in dash_yaml.splitlines() if not line.lstrip().startswith("#")
    )
    referenced = set(
        re.findall(
            r"(?:sensor|binary_sensor|switch|button|text|number|select|update)\.maro_model_1_[a-z0-9_]+",
            active_lines,
        )
    )
    missing = [eid for eid in sorted(referenced) if hass.states.get(eid) is None]
    assert missing == [], f"Dashboard references unknown entity IDs: {missing}"

    # Unload cleanly
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_write_entities_opt_in_admin_only_and_controls(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify opt-in write entities block non-admin users and work for admins."""
    await _setup_integration(hass, mock_maro_api, options={CONF_ENABLE_WRITE_ACTIONS: True})

    admin_user = await hass.auth.async_create_user("Admin Barista", group_ids=[GROUP_ID_ADMIN])
    guest_user = await hass.auth.async_create_user("Guest User", group_ids=[GROUP_ID_USER])
    admin_ctx = Context(user_id=admin_user.id)
    guest_ctx = Context(user_id=guest_user.id)

    # Non-admin user MUST be denied on write switches and text entity
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "switch",
            "turn_on",
            {"entity_id": "switch.maro_model_1_share_latest_shot"},
            blocking=True,
            context=guest_ctx,
        )
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            "text",
            "set_value",
            {"entity_id": "text.maro_model_1_account_display_name", "value": "Hijacked"},
            blocking=True,
            context=guest_ctx,
        )
    mock_maro_api.async_set_shot_shared.assert_not_awaited()
    mock_maro_api.async_change_display_name.assert_not_awaited()

    # 1. Share latest shot switch (admin succeeds)
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.maro_model_1_share_latest_shot"},
        blocking=True,
        context=admin_ctx,
    )
    mock_maro_api.async_set_shot_shared.assert_awaited_with("geiwacu", True)

    # 2. Mark latest shot as recipe switch (admin succeeds, auto-shares)
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.maro_model_1_mark_latest_shot_as_recipe"},
        blocking=True,
        context=admin_ctx,
    )
    mock_maro_api.async_set_shot_recipe.assert_awaited_with("geiwacu", True)

    # 3. Account display name text entity (admin succeeds)
    await hass.services.async_call(
        "text",
        "set_value",
        {"entity_id": "text.maro_model_1_account_display_name", "value": "Espresso Pro"},
        blocking=True,
        context=admin_ctx,
    )
    mock_maro_api.async_change_display_name.assert_awaited_with("Espresso Pro")
    assert hass.states.get("text.maro_model_1_account_display_name").state == "Espresso Pro"

    # 4. Maintenance threshold number lowers threshold -> backflush_due turns ON!
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.maro_model_1_backflush_reminder_interval", "value": 10},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.maro_model_1_backflush_due").state == STATE_ON

    # 5. Force refresh button
    calls_before = mock_maro_api.async_get_latest_shot.await_count
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.maro_model_1_force_refresh"},
        blocking=True,
    )
    assert mock_maro_api.async_get_latest_shot.await_count > calls_before

    # 6. Inspected shot select
    sel = hass.states.get("select.maro_model_1_inspected_shot")
    assert sel is not None and len(sel.attributes["options"]) == 2
    second_option = sel.attributes["options"][1]
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.maro_model_1_inspected_shot", "option": second_option},
        blocking=True,
    )
    assert hass.states.get("select.maro_model_1_inspected_shot").attributes["selected_shot_id"] == "abcdefg"


async def test_two_stage_polling_smart_plug_idle_and_new_shot_probe(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify unchanged polls skip heavy /shots/latest, smart plug OFF throttles, and new shots fire event."""
    hass.states.async_set("switch.maro_plug", STATE_ON)
    entry = await _setup_integration(
        hass,
        mock_maro_api,
        options={CONF_SMART_PLUG_SWITCH: "switch.maro_plug"},
    )
    coordinator = entry.runtime_data

    # 1. Unchanged scheduled poll -> ONLY 1 lightweight shots_list(pageSize=1) call; NO /shots/latest!
    mock_maro_api.async_get_latest_shot.reset_mock()
    mock_maro_api.async_get_stats.reset_mock()
    mock_maro_api.async_get_shots_list.reset_mock()
    mock_maro_api.async_get_shot_stats.reset_mock()

    await coordinator.async_refresh()
    assert mock_maro_api.async_get_shots_list.await_count == 1
    assert mock_maro_api.async_get_shots_list.await_args.kwargs["page_size"] == 1
    assert mock_maro_api.async_get_shots_list.await_args.kwargs["force_refresh"] is False
    mock_maro_api.async_get_latest_shot.assert_not_awaited()
    mock_maro_api.async_get_stats.assert_not_awaited()
    mock_maro_api.async_get_shot_stats.assert_not_awaited()

    # 2. Smart Plug OFF past grace window -> ZERO API calls on scheduled poll
    hass.states.async_set("switch.maro_plug", STATE_OFF)
    coordinator._smart_plug_off_since = time.monotonic() - SMART_PLUG_OFF_GRACE_SECONDS - 10
    mock_maro_api.async_get_shots_list.reset_mock()
    await coordinator.async_refresh()
    mock_maro_api.async_get_shots_list.assert_not_awaited()

    # 3. Turn Smart Plug back ON and verify lightweight GbS probe detects new shot & fires event
    hass.states.async_set("switch.maro_plug", STATE_ON)
    received: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_SHOT, received.append)

    # Probe with unchanged shot -> returns False, no heavy fetch
    assert await coordinator.async_check_for_new_shot() is False
    mock_maro_api.async_get_latest_shot.assert_not_awaited()

    # Now a new shot appears in /shots/list and /shots/latest
    new_list = {
        **SAMPLE_SHOTS_LIST,
        "shots": [
            {**SAMPLE_SHOTS_LIST["shots"][0], "shotId": "newshot"},
            *SAMPLE_SHOTS_LIST["shots"],
        ],
        "totalCount": 22,
    }
    mock_maro_api.async_get_shots_list = AsyncMock(return_value=new_list)
    mock_maro_api.async_get_latest_shot = AsyncMock(
        return_value=build_sample_shot(shot_id="newshot", feedback_grind=1.43, channeling=True)
    )
    assert await coordinator.async_check_for_new_shot() is True
    await hass.async_block_till_done()

    assert len(received) == 1
    ev_data = received[0].data
    assert ev_data["shot_id"] == "newshot"
    assert ev_data["grind_feedback"] == "finer"
    assert ev_data["channeling_suspected"] is True
    assert ev_data["brew_ratio"] == 1.95
