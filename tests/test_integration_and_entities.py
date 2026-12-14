"""End-to-end integration setup, entity, coordinator, and event tests for MARO Model 1."""

from __future__ import annotations

from datetime import timedelta
import pathlib
import re
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import Context, Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.maro_model_1.api import MaroApiError
from custom_components.maro_model_1.auth import TokenData
from custom_components.maro_model_1.const import (
    CONF_BACKFLUSH_THRESHOLD,
    CONF_DESCALE_THRESHOLD,
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_LOCAL_CERTIFICATE,
    CONF_SMART_PLUG_SWITCH,
    DOMAIN,
    EVENT_NEW_SHOT,
    EVENT_STATUS_CHANGED,
    LOCAL_MIN_OFFLINE_SECONDS,
    LOCAL_SLEEP_CLOUD_GRACE_SECONDS,
    POST_BREW_CLOUD_SYNC_DELAYS,
    SMART_PLUG_OFF_GRACE_SECONDS,
)
from custom_components.maro_model_1.coordinator import get_auth_failure
from custom_components.maro_model_1.entity import build_machine_device_info
from custom_components.maro_model_1.local_api import (
    LocalProfile,
    MaroLocalAuthError,
    MaroLocalBusyError,
    MaroLocalConnectionError,
    MaroLocalNotFoundError,
)
from custom_components.maro_model_1.select import MaroActiveBrewProfileSelect
from custom_components.maro_model_1.tls import KNOWN_MARO_CERTIFICATES

from .conftest import (
    SAMPLE_LOCAL_HOST,
    SAMPLE_SHOTS_LIST,
    build_sample_shot,
    make_config_entry_data,
    make_hybrid_config_entry_data,
    make_jwt,
    make_local_config_entry_data,
)


@pytest.mark.parametrize("version", ["2.2.1", 22, None])
def test_machine_version_is_supplied_when_building_device_info(version: str | int | None) -> None:
    """Avoid item assignment on Core's DeviceInfo dataclass and omit an unknown version."""
    coordinator = MagicMock(local_api=None)
    coordinator.config_entry.data = {}
    coordinator.data.machine_ids = ["machine-test"]
    coordinator.data.machine_stats = {"machine-test": {"version": version}}
    with patch("custom_components.maro_model_1.entity.DeviceInfo", wraps=dr.DeviceInfo) as create:
        build_machine_device_info(coordinator, "machine-test")
    metadata = create.call_args.kwargs
    assert metadata["identifiers"] == {(DOMAIN, "machine-test")}
    if version is None:
        assert "sw_version" not in metadata
    else:
        assert metadata["sw_version"] == str(version)


async def _setup_integration(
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
        title = f"MARO Model 1 ({SAMPLE_LOCAL_HOST})"
    elif mode == "hybrid":
        data = {**make_hybrid_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]}
        unique_id = "user-sub-001"
        title = "MARO Model 1 (Barista Test)"
    else:
        data = make_config_entry_data()
        unique_id = "user-sub-001"
        title = "MARO Model 1 (Barista Test)"

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=unique_id,
        title=title,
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


async def _assert_dashboard_entities_exist(hass: HomeAssistant, dash_file: str) -> None:
    """Assert every active entity ID referenced in a dashboard YAML exists in HA."""
    dash_path = pathlib.Path(dash_file)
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
    assert missing == [], f"{dash_file} references unknown entity IDs: {missing}"


async def test_local_only_setup_entities_controls_and_dashboard(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """Verify 100% local Firmware 2.2+ setup, controls, status transitions, and local dashboard."""
    entry = await _setup_integration(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    coordinator = entry.runtime_data
    assert coordinator.local_enabled is True
    assert coordinator.cloud_enabled is False

    # Local sensors
    status = hass.states.get("sensor.maro_model_1_machine_status")
    assert status is not None
    assert status.state == "idle"
    assert status.attributes["is_awake"] is True
    assert status.attributes["is_ready"] is True
    assert status.attributes["can_control"] is True
    assert status.attributes["host"] == SAMPLE_LOCAL_HOST

    assert hass.states.get("sensor.maro_model_1_active_profile").state == "Espresso"
    assert hass.states.get("sensor.maro_model_1_active_coffee").state == "Startup Sip"
    assert hass.states.get("sensor.maro_model_1_active_roaster").state == "MARO"
    assert hass.states.get("sensor.maro_model_1_active_mode").state == "explorer"

    # Local binary sensors
    assert hass.states.get("binary_sensor.maro_model_1_ready").state == STATE_ON
    assert hass.states.get("binary_sensor.maro_model_1_brewing").state == STATE_OFF
    assert hass.states.get("binary_sensor.maro_model_1_water_tank_empty").state == STATE_OFF
    assert hass.states.get("binary_sensor.maro_model_1_machine_fault").state == STATE_OFF

    # Cloud entities MUST NOT be registered in Local-only mode
    assert hass.states.get("sensor.maro_model_1_total_shots") is None
    assert hass.states.get("sensor.maro_model_1_last_shot") is None
    assert hass.states.get("update.maro_model_1_firmware") is None
    assert hass.states.get("number.maro_model_1_backflush_reminder_interval") is None
    assert hass.states.get("select.maro_model_1_inspected_shot") is None

    # Verify every entity ID in the local dashboard exists
    await _assert_dashboard_entities_exist(hass, "dashboards/maro_model_1_local_dashboard.yaml")

    # Listen for status change events
    status_events: list[Event] = []
    hass.bus.async_listen(EVENT_STATUS_CHANGED, status_events.append)

    # Power switch OFF -> POST /api/action {action: sleep}
    power = hass.states.get("switch.maro_model_1_power")
    assert power is not None and power.state == STATE_ON
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": "switch.maro_model_1_power"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("switch.maro_model_1_power").state == STATE_OFF
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "sleeping"
    assert len(status_events) == 1
    assert status_events[0].data["old_status"] == "idle"
    assert status_events[0].data["new_status"] == "sleeping"

    # Power switch ON -> POST /api/action {action: preheat}
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.maro_model_1_power"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get("switch.maro_model_1_power").state == STATE_ON
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "preheating"

    # Active brew profile select -> POST /api/profiles
    prof_sel = hass.states.get("select.maro_model_1_active_brew_profile")
    assert prof_sel is not None
    assert len(prof_sel.attributes["options"]) == 5
    target_opt = "MARO · MIX MIX — KARACHO (Expert)"
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.maro_model_1_active_brew_profile", "option": target_opt},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert hass.states.get("sensor.maro_model_1_active_profile").state == "KARACHO"
    assert hass.states.get("sensor.maro_model_1_active_coffee").state == "MIX MIX"
    assert hass.states.get("sensor.maro_model_1_active_mode").state == "expert"

    # Busy 409 translates to HomeAssistantError
    mock_maro_local_api.async_send_action.side_effect = MaroLocalBusyError("brewing", status=409)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": "button.maro_model_1_sleep"}, blocking=True
        )

    # Water empty & fault states flip binary sensors
    mock_maro_local_api._state["status"] = "water_empty"
    await coordinator.local_coordinator.async_refresh()
    assert hass.states.get("binary_sensor.maro_model_1_water_tank_empty").state == STATE_ON
    assert hass.states.get("binary_sensor.maro_model_1_ready").state == STATE_OFF

    mock_maro_local_api._state["status"] = "panic"
    await coordinator.local_coordinator.async_refresh()
    assert hass.states.get("binary_sensor.maro_model_1_machine_fault").state == STATE_ON

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_setup_entities_values_and_energy_water_classes(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify legacy Cloud-only setup registers cleanly with Energy/Water classes & no local entities."""
    entry = await _setup_integration(hass, mock_maro_api, mode="cloud")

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

    # Cloud-only entry MUST NOT create local entities or opt-in cloud write entities
    assert hass.states.get("sensor.maro_model_1_machine_status") is None
    assert hass.states.get("switch.maro_model_1_power") is None
    assert hass.states.get("switch.maro_model_1_share_latest_shot") is None
    assert hass.states.get("switch.maro_model_1_mark_latest_shot_as_recipe") is None
    assert hass.states.get("text.maro_model_1_account_display_name") is None

    # Unload cleanly
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_hybrid_setup_single_device_dashboard_post_brew_sync_and_sleep(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Verify Hybrid mode unifies local+cloud onto 1 device, syncs post-brew, and handles sleep/offline."""
    entry = await _setup_integration(
        hass,
        mock_maro_api=mock_maro_api,
        mock_maro_local_api=mock_maro_local_api,
        mode="hybrid",
    )
    coordinator = entry.runtime_data
    assert coordinator.local_enabled is True
    assert coordinator.cloud_enabled is True

    # Single unified HA device for all local & cloud entities
    dev_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
    assert len(devices) == 1
    assert devices[0].name == "MARO Model 1"

    # Verify every active entity ID in the Hybrid dashboards exists
    await _assert_dashboard_entities_exist(hass, "dashboards/maro_model_1_dashboard.yaml")
    await _assert_dashboard_entities_exist(
        hass, "dashboards/maro_model_1_with_mahlkoenig_dashboard.yaml"
    )

    # Local brewing -> idle transition schedules post-brew cloud shot sync
    mock_maro_local_api._state["status"] = "brewing"
    await coordinator.local_coordinator.async_refresh()
    assert hass.states.get("binary_sensor.maro_model_1_brewing").state == STATE_ON

    mock_maro_api.async_get_shots_list.reset_mock()
    mock_maro_local_api._state["status"] = "idle"
    await coordinator.local_coordinator.async_refresh()
    brew_finished = dt_util.utcnow()
    first_delay, retry_delay = POST_BREW_CLOUD_SYNC_DELAYS
    mock_maro_api.async_get_shots_list.assert_not_awaited()

    # Let Home Assistant dispatch the timers. The first probe still sees the old shot.
    async_fire_time_changed(hass, brew_finished + timedelta(seconds=first_delay))
    await hass.async_block_till_done()
    mock_maro_api.async_get_shots_list.assert_awaited_once_with(
        page=1, page_size=1, force_refresh=False
    )

    # The retry picks up the new shot before the next scheduled cloud poll.
    new_shot = build_sample_shot(shot_id="newshot")
    mock_maro_api.async_get_shots_list.return_value = {"shots": [new_shot]}
    mock_maro_api.async_get_latest_shot.return_value = new_shot
    async_fire_time_changed(hass, brew_finished + timedelta(seconds=retry_delay))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.maro_model_1_last_shot").attributes["shot_id"] == "newshot"

    # Sleep-aware cloud polling throttle: when sleeping past grace period, cloud poll skips API
    mock_maro_local_api._state["status"] = "sleeping"
    await coordinator.local_coordinator.async_refresh()
    coordinator._local_asleep_since = time.monotonic() - LOCAL_SLEEP_CLOUD_GRACE_SECONDS - 10
    mock_maro_api.async_get_shots_list.reset_mock()
    await coordinator.async_refresh()
    mock_maro_api.async_get_shots_list.assert_not_awaited()

    # Graceful offline & transient fault tolerance:
    # - 1st, 2nd & 3rd transient connection failures keep last known status (3 polls tolerated!)
    # - 4th failure past LOCAL_MIN_OFFLINE_SECONDS transitions cleanly to `offline` & fires event
    # - Cloud stays online and is NOT throttled by `offline` (only by `sleeping` / `shutting_down`)
    status_events: list[Event] = []
    hass.bus.async_listen(EVENT_STATUS_CHANGED, status_events.append)

    mock_maro_local_api._state["status_error"] = MaroLocalConnectionError("unplugged")
    for _ in range(3):
        await coordinator.local_coordinator.async_refresh()
        assert hass.states.get("sensor.maro_model_1_machine_status").state == "sleeping"

    coordinator.local_coordinator._unreachable_since = (
        time.monotonic() - LOCAL_MIN_OFFLINE_SECONDS - 1
    )
    await coordinator.local_coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "offline"
    assert hass.states.get("switch.maro_model_1_power").state == STATE_OFF
    assert hass.states.get("select.maro_model_1_active_brew_profile").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.maro_model_1_total_shots").state == "124"
    assert hass.states.get("sensor.maro_model_1_last_shot").state == "MARO – Startup Sip"
    assert any(ev.data["new_status"] == "offline" for ev in status_events)

    # `offline` MUST NOT throttle cloud polling (M12)
    mock_maro_api.async_get_shots_list.reset_mock()
    await coordinator.async_refresh()
    mock_maro_api.async_get_shots_list.assert_awaited()

    # Recovery when machine comes back online: status recovers, event fires, and profiles re-fetch
    mock_maro_local_api._state["status_error"] = None
    mock_maro_local_api._state["status"] = "idle"
    await coordinator.local_coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "idle"
    assert hass.states.get("switch.maro_model_1_power").state == STATE_ON
    assert hass.states.get("select.maro_model_1_active_brew_profile").state != STATE_UNAVAILABLE
    assert any(
        ev.data["old_status"] == "offline" and ev.data["new_status"] == "idle"
        for ev in status_events
    )

    # Recorder safety: large `profiles` attribute is excluded from Recorder DB (M14)
    assert "profiles" in MaroActiveBrewProfileSelect._unrecorded_attributes

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_hybrid_startup_succeeds_locally_when_cloud_outage(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """In Hybrid mode, a transient cloud outage at HA startup does not block local LAN controls."""
    mock_maro_api.async_get_stats.side_effect = MaroApiError("cloud outage")
    mock_maro_api.async_get_shots_list.side_effect = MaroApiError("cloud outage")
    mock_maro_api.async_get_latest_shot.side_effect = MaroApiError("cloud outage")

    entry = await _setup_integration(
        hass,
        mock_maro_api=mock_maro_api,
        mock_maro_local_api=mock_maro_local_api,
        mode="hybrid",
    )
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "idle"
    assert hass.states.get("switch.maro_model_1_power").state == STATE_ON
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_local_startup_when_machine_offline_and_recovery(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """Local-only integration starts cleanly in `offline` state when machine is powered off."""
    mock_maro_local_api._state["status_error"] = MaroLocalConnectionError("powered off")
    entry = await _setup_integration(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    coordinator = entry.runtime_data

    assert hass.states.get("sensor.maro_model_1_machine_status").state == "offline"
    assert hass.states.get("switch.maro_model_1_power").state == STATE_OFF
    assert hass.states.get("binary_sensor.maro_model_1_ready").state == STATE_OFF
    assert hass.states.get("select.maro_model_1_active_brew_profile").state == STATE_UNAVAILABLE
    mock_maro_local_api.async_get_profiles.assert_not_awaited()

    # Machine boots up -> automatically fetches profiles and transitions out of offline
    mock_maro_local_api._state["status_error"] = None
    mock_maro_local_api._state["status"] = "preheated"
    await coordinator.local_coordinator.async_refresh()
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "preheated"
    assert hass.states.get("binary_sensor.maro_model_1_ready").state == STATE_ON
    mock_maro_local_api.async_get_profiles.assert_awaited()
    assert hass.states.get("sensor.maro_model_1_active_profile").state == "Espresso"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_cascading_profile_selects_and_404_refresh(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """Cascading Roaster -> Coffee -> Brew Profile selects filter locally and handle 404."""
    profiles = [
        LocalProfile(id="0/0/0", name="Espresso", coffee="Startup Sip", roaster="MARO", mode="explorer"),
        LocalProfile(id="0/0/1", name="Espresso", coffee="Startup Sip", roaster="MARO", mode="expert"),
        LocalProfile(id="0/1/0", name="KARACHO", coffee="MIX MIX", roaster="MARO", mode="expert"),
        LocalProfile(id="1/0/0", name="Blooming", coffee="Kenya AA", roaster="Nordic", mode="extreme"),
    ]
    mock_maro_local_api._state["profiles"] = profiles
    mock_maro_local_api._state["active"] = "0/0/0"
    entry = await _setup_integration(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    coordinator = entry.runtime_data

    roaster_sel = hass.states.get("select.maro_model_1_brew_profile_roaster")
    coffee_sel = hass.states.get("select.maro_model_1_brew_profile_coffee")
    prof_sel = hass.states.get("select.maro_model_1_brew_profile")
    assert roaster_sel is not None and roaster_sel.state == "MARO"
    assert roaster_sel.attributes["options"] == ["MARO", "Nordic"]
    assert coffee_sel is not None and coffee_sel.state == "Startup Sip"
    assert coffee_sel.attributes["options"] == ["Startup Sip", "MIX MIX"]
    assert prof_sel is not None and prof_sel.state == "Espresso (Explorer)"
    assert prof_sel.attributes["options"] == ["Espresso (Explorer)", "Espresso (Expert)"]

    # Selecting Roaster filters locally without calling POST /api/profiles
    mock_maro_local_api.async_select_profile.reset_mock()
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.maro_model_1_brew_profile_roaster", "option": "Nordic"},
        blocking=True,
    )
    mock_maro_local_api.async_select_profile.assert_not_awaited()
    assert hass.states.get("select.maro_model_1_brew_profile_roaster").state == "Nordic"
    assert hass.states.get("select.maro_model_1_brew_profile_coffee").state == "Kenya AA"
    assert hass.states.get("select.maro_model_1_brew_profile").attributes["options"] == ["Blooming"]

    # Selecting Brew Profile sends POST /api/profiles
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": "select.maro_model_1_brew_profile", "option": "Blooming"},
        blocking=True,
    )
    mock_maro_local_api.async_select_profile.assert_awaited_once_with("1/0/0")
    assert hass.states.get("sensor.maro_model_1_active_roaster").state == "Nordic"
    assert hass.states.get("sensor.maro_model_1_active_profile").state == "Blooming"

    # External profile switch on machine touchscreen auto-syncs all 3 selects
    mock_maro_local_api._state["active"] = "0/1/0"
    await coordinator.local_coordinator.async_refresh_all()
    assert hass.states.get("select.maro_model_1_brew_profile_roaster").state == "MARO"
    assert hass.states.get("select.maro_model_1_brew_profile_coffee").state == "MIX MIX"
    assert hass.states.get("select.maro_model_1_brew_profile").state == "KARACHO"

    # HTTP 404 refreshes profile list and raises ServiceValidationError
    mock_maro_local_api.async_select_profile.side_effect = MaroLocalNotFoundError("deleted", status=404)
    mock_maro_local_api.async_get_profiles.reset_mock()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": "select.maro_model_1_brew_profile", "option": "KARACHO"},
            blocking=True,
        )
    mock_maro_local_api.async_get_profiles.assert_awaited()

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_write_entities_opt_in_admin_only_and_controls(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Verify opt-in cloud write entities block non-admin users and work for admins."""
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


async def test_first_shot_after_empty_library_and_deletion(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Empty startup establishes a baseline, and deleting a newer shot is not a brew."""
    received: list[Event] = []
    hass.bus.async_listen(EVENT_NEW_SHOT, received.append)
    mock_maro_api.async_get_shots_list.return_value = {"shots": [], "totalCount": 0}
    mock_maro_api.async_get_latest_shot.return_value = None
    entry = await _setup_integration(hass, mock_maro_api)
    coord = entry.runtime_data
    assert not received
    mock_maro_api.async_get_shot_stats.reset_mock()
    for ids in (["first"], ["first"], ["second", "first"], ["first"], [], ["third"]):
        mock_maro_api.async_get_shots_list.return_value = {
            "shots": [{"shotId": sid} for sid in ids], "totalCount": len(ids)
        }
        mock_maro_api.async_get_latest_shot.return_value = (
            build_sample_shot(shot_id=ids[0]) if ids else None
        )
        await coord.async_refresh()
        await hass.async_block_till_done()
    assert [e.data["shot_id"] for e in received] == ["first", "second", "third"]
    assert mock_maro_api.async_get_shot_stats.await_count == 5

    # /list can include the next shot one poll before /latest has its curves.
    mock_maro_api.async_get_shots_list.return_value = {
        "shots": [{"shotId": "fourth"}, {"shotId": "third"}], "totalCount": 2
    }
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert len(received) == 3
    mock_maro_api.async_get_latest_shot.return_value = build_sample_shot(shot_id="fourth")
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert [e.data["shot_id"] for e in received] == ["first", "second", "third", "fourth"]


async def test_stats_retry_rollover_and_window(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Unchanged probes retry failures after backoff and roll the 30-day window."""
    entry = await _setup_integration(hass, mock_maro_api)
    coord = entry.runtime_data
    today = dt_util.now().date()
    rows = [
        {"date": (today - timedelta(days=age)).isoformat(), "recordCount": 1}
        for age in (-1, 0, 29, 30)
    ]
    stats = mock_maro_api.async_get_shot_stats
    stats.reset_mock()
    stats.side_effect = [MaroApiError("temporary"), {"daily": rows}, {"daily": rows}]
    await coord.async_force_refresh()
    mock_maro_api.rate_limited_remaining = 20
    await coord.async_refresh()
    assert stats.await_count == 1
    mock_maro_api.rate_limited_remaining = 0
    await coord.async_refresh()
    assert stats.await_count == 2
    assert coord.get_30d_totals() == (2, 0.0, 0.0)
    coord._shot_stats_date = today - timedelta(days=1)
    await coord.async_refresh()
    assert stats.await_count == 3
    stats.assert_awaited_with(start_date=today - timedelta(days=29), end_date=today, force_refresh=False)


async def test_selecting_latest_resumes_following_new_shots(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """Returning to latest releases a selection even while the old shot is still listed."""
    entry = await _setup_integration(hass, mock_maro_api)
    coord = entry.runtime_data
    coord.set_selected_shot_id("abcdefg")
    coord.set_selected_shot_id("geiwacu")
    newest = build_sample_shot(shot_id="newbrew")
    mock_maro_api.async_get_latest_shot.return_value = newest
    mock_maro_api.async_get_shots_list.return_value = {
        "shots": [newest, *SAMPLE_SHOTS_LIST["shots"]],
        "totalCount": len(SAMPLE_SHOTS_LIST["shots"]) + 1,
    }
    await coord.async_refresh()
    assert coord.selected_shot_id == "newbrew"


async def test_shared_detail_and_expired_selection(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """An explicit shared request must bypass the private latest-shot shortcut."""
    entry = await _setup_integration(hass, mock_maro_api)
    coord = entry.runtime_data
    mock_maro_api.async_get_shared_shot.return_value = {"shotId": "geiwacu", "shared": True}
    assert (await coord.async_get_shot_detail_cached("geiwacu", shared=True))["shared"]
    mock_maro_api.async_get_shared_shot.assert_awaited_once_with("geiwacu")
    coord.set_selected_shot_id("abcdefg")
    assert coord.selected_shot_id == "abcdefg"
    mock_maro_api.async_get_shots_list.return_value = {
        "shots": SAMPLE_SHOTS_LIST["shots"][:1], "totalCount": 1
    }
    await coord.async_refresh()
    assert coord.selected_shot_id == "geiwacu"
    selected = hass.states.get("select.maro_model_1_inspected_shot")
    assert selected.attributes["selected_shot_id"] == "geiwacu"
    assert selected.state.startswith("geiwacu |")


async def test_switches_do_not_apply_old_shot_flags_to_new_shot(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """A poll publishes B while a write to A is awaiting its PATCH response."""
    entry = await _setup_integration(hass, mock_maro_api, options={CONF_ENABLE_WRITE_ACTIONS: True})
    coord = entry.runtime_data
    admin = await hass.auth.async_create_user("Barista", group_ids=[GROUP_ID_ADMIN])

    async def publish_next(shot_id: str, shared: bool) -> dict[str, Any]:
        assert shot_id == "geiwacu"
        coord.data.latest_shot = build_sample_shot(shot_id="new")
        return {"shared": shared}

    mock_maro_api.async_set_shot_shared.side_effect = publish_next
    with patch.object(coord, "async_force_refresh", new=AsyncMock()):
        for suffix in ("share_latest_shot", "mark_latest_shot_as_recipe"):
            coord.data.latest_shot = build_sample_shot()
            await hass.services.async_call(
                "switch", "turn_on", {"entity_id": f"switch.maro_model_1_{suffix}"},
                blocking=True, context=Context(user_id=admin.id),
            )
            assert coord.data.latest_shot["shotId"] == "new"
            assert not coord.data.latest_shot["shared"]
            assert not coord.data.latest_shot["markedAsRecipe"]


async def test_threshold_options_win_after_reload(hass: HomeAssistant, mock_maro_api: MagicMock) -> None:
    """Number writes persist, but subsequent options take priority over restored state."""
    entry = await _setup_integration(hass, mock_maro_api)
    coordinator = entry.runtime_data
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": "number.maro_model_1_backflush_reminder_interval", "value": 45},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_BACKFLUSH_THRESHOLD] == 45
    assert entry.runtime_data is coordinator
    assert coordinator.backflush_threshold == 45
    with patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api):
        hass.config_entries.async_update_entry(
            entry, options={CONF_BACKFLUSH_THRESHOLD: 65, CONF_DESCALE_THRESHOLD: 375}
        )
        await hass.async_block_till_done()
    assert entry.runtime_data.backflush_threshold == 65
    assert entry.runtime_data.descale_threshold == 375


async def test_refreshed_claims_replace_local_override(
    hass: HomeAssistant, mock_maro_api: MagicMock
) -> None:
    """A fresh name from Entra supersedes both stored and temporary display names."""
    entry = await _setup_integration(hass, mock_maro_api)
    coord = entry.runtime_data
    coord.set_display_name_local("Temporary")
    token = TokenData(
        access_token=coord.auth.token_data.access_token,
        id_token=make_jwt({"sub": "user-sub-001", "name": "Updated"}),
        expires_at=time.time() + 3600,
    )
    coord.auth._token_data = token
    await coord.auth._on_token_update(token)
    await coord.async_refresh()
    assert coord.data.display_name == "Updated"


@pytest.mark.parametrize("operation", ["async_send_action", "async_select_profile"])
async def test_manual_local_auth_failure_identifies_local_token(
    hass: HomeAssistant, mock_maro_api: MagicMock, mock_maro_local_api: MagicMock, operation: str
) -> None:
    """Both local POST endpoints must start reauth with the local failure recorded."""
    entry = await _setup_integration(hass, mock_maro_api, mock_maro_local_api, mode="hybrid")
    local = entry.runtime_data.local_coordinator
    getattr(mock_maro_local_api, operation).side_effect = MaroLocalAuthError("invalid", status=401)
    with (
        patch.object(type(entry), "async_start_reauth") as reauth,
        pytest.raises(MaroLocalAuthError),
    ):
        await getattr(local, operation)("preheat" if operation == "async_send_action" else "0/0/0")
    reauth.assert_called_once()
    failure = get_auth_failure(hass, entry.entry_id)
    assert failure["source"] == "local"
    assert failure["code"] == "local_invalid_token"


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


async def test_profile_browser_separates_same_named_roasters_and_coffees(hass, mock_maro_local_api):
    state = mock_maro_local_api._state
    state["active"] = "1/2/3"
    state["profiles"] = [
        LocalProfile("1/2/3", "Espresso", "Hausblend", "Bar", "expert"),
        LocalProfile("1/4/5", "Lungo", "Hausblend", "Bar", "expert"),
        LocalProfile("1/5/6", "Flat", "Hausblend [1/2]", "Bar", "expert"),
        LocalProfile("2/2/3", "Decaf", "Hausblend", "Bar", "expert"),
    ]
    entry = await _setup_integration(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    coord = entry.runtime_data.local_coordinator
    prefix = "select.maro_model_1_brew_profile"

    async def select(suffix, option):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": prefix + suffix, "option": option}, blocking=True
        )

    assert hass.states.get(prefix + "_roaster").attributes["options"] == ["Bar [1]", "Bar [2]"]
    assert hass.states.get(prefix + "_coffee").attributes["options"] == [
        "Hausblend [1/2] (2)", "Hausblend [1/4]", "Hausblend [1/2]"
    ]
    assert hass.states.get(prefix).attributes["options"] == ["Espresso"]
    await select("_coffee", "Hausblend [1/4]")
    assert hass.states.get(prefix).attributes["options"] == ["Lungo"]
    # Removing the other blend changes the displayed label, not the browsed ID.
    state["profiles"][0] = LocalProfile("1/2/3", "Espresso", "Other", "Bar", "expert")
    await coord.async_refresh_all()
    assert hass.states.get(prefix + "_coffee").state == "Hausblend"
    assert hass.states.get(prefix).attributes["options"] == ["Lungo"]
    mock_maro_local_api.async_select_profile.assert_not_awaited()
    await select("", "Lungo")
    mock_maro_local_api.async_select_profile.assert_awaited_once_with("1/4/5")
    state["active"] = "2/2/3"
    await coord.async_refresh_all()
    assert hass.states.get(prefix + "_roaster").state == "Bar [2]"
    assert hass.states.get(prefix).attributes["options"] == ["Decaf"]


async def test_unknown_status_pauses_automation_and_incomplete_brew(
    hass, mock_maro_local_api, mock_maro_api, caplog
):
    entry = await _setup_integration(
        hass, mock_maro_local_api=mock_maro_local_api, mock_maro_api=mock_maro_api, mode="hybrid"
    )
    hub = entry.runtime_data
    coord = hub.local_coordinator
    events = []
    coord.add_brew_event_listener(lambda event, data: events.append(event))
    for status in ("brewing", "future_phase", "future_phase"):
        mock_maro_local_api._state["status"] = status
        await coord.async_refresh()
    assert caplog.text.count("Unrecognized MARO machine status") == 1
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "unknown"
    assert hass.states.get("binary_sensor.maro_model_1_ready").state == "unknown"
    assert coord.data.is_awake is None and not coord.data.can_control
    assert await coord.async_send_action("preheat", morning_guard=lambda: True) is None
    with pytest.raises(MaroLocalBusyError):
        await coord.async_preheat()
    mock_maro_local_api.async_send_action.assert_not_awaited()
    mock_maro_local_api._state["status"] = "idle"
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert events == ["brew_started"]
    assert coord.data.session_brew_count == 0 and not hub._post_brew_unsubs
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "idle"
