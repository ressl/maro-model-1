"""End-to-end integration setup, entity, coordinator, and event tests for MARO Model 1."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import ATTR_DEVICE_CLASS, ATTR_UNIT_OF_MEASUREMENT, STATE_OFF, STATE_ON
from homeassistant.core import Event, HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.const import DOMAIN, EVENT_NEW_SHOT

from .conftest import build_sample_shot, make_config_entry_data


async def _setup_integration(hass: HomeAssistant, mock_maro_api: MagicMock) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="user-sub-001",
        title="MARO Model 1 (Barista Test)",
        data=make_config_entry_data(),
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

    # Verify every entity ID referenced in dashboards/maro_model_1_dashboard.yaml actually exists!
    import pathlib
    import re

    dash_path = pathlib.Path("dashboards/maro_model_1_dashboard.yaml")
    dash_yaml = await hass.async_add_executor_job(dash_path.read_text, "utf-8")
    referenced = set(
        re.findall(
            r"(?:sensor|binary_sensor|switch|button|text|number|select|update)\.maro_model_1_[a-z0-9_]+",
            dash_yaml,
        )
    )
    missing = [eid for eid in sorted(referenced) if hass.states.get(eid) is None]
    assert missing == [], f"Dashboard references unknown entity IDs: {missing}"

    # Unload cleanly
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_write_entities_switch_text_number_button_select(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify all interactive write entities call MARO APIs and update HA state."""
    await _setup_integration(hass, mock_maro_api)

    # 1. Share latest shot switch
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.maro_model_1_share_latest_shot"},
        blocking=True,
    )
    mock_maro_api.async_set_shot_shared.assert_awaited_with("geiwacu", True)

    # 2. Mark latest shot as recipe switch (auto-shares as in MARO Home UI)
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": "switch.maro_model_1_mark_latest_shot_as_recipe"},
        blocking=True,
    )
    mock_maro_api.async_set_shot_recipe.assert_awaited_with("geiwacu", True)

    # 3. Account display name text entity
    await hass.services.async_call(
        "text",
        "set_value",
        {"entity_id": "text.maro_model_1_account_display_name", "value": "Espresso Pro"},
        blocking=True,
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


async def test_new_shot_event_fires_on_new_shot_id(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify maro_model_1_new_shot event fires with analytics when a new shot arrives."""
    entry = await _setup_integration(hass, mock_maro_api)
    coordinator = entry.runtime_data

    received: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_SHOT, received.append)

    mock_maro_api.async_get_latest_shot = AsyncMock(
        return_value=build_sample_shot(shot_id="newshot", feedback_grind=1.43, channeling=True)
    )
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert len(received) == 1
    ev_data = received[0].data
    assert ev_data["shot_id"] == "newshot"
    assert ev_data["grind_feedback"] == "finer"
    assert ev_data["channeling_suspected"] is True
    assert ev_data["brew_ratio"] == 1.95
