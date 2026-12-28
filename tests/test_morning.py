"""A real HA entry, synthetic times and a mock LAN machine. No physical commands."""

import asyncio
from datetime import date, datetime, timedelta
from pathlib import Path
import shutil
import subprocess
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from homeassistant.config_entries import SOURCE_DHCP
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
import pytest
import voluptuous as vol

from custom_components.maro_model_1.config_flow import DhcpServiceInfo
from custom_components.maro_model_1.const import CONF_SMART_PLUG_SWITCH, DOMAIN
from custom_components.maro_model_1.local_api import MaroLocalConnectionError
from custom_components.maro_model_1.morning import (
    DEFAULTS,
    MorningPlan,
    predict,
    validate_settings,
)

from .test_services_and_ws import _setup_entry

MONDAY = datetime(2026, 12, 14, 7, 15, tzinfo=ZoneInfo("Europe/Zurich"))


@pytest.fixture
async def plan(hass, mock_maro_local_api):
    mock_maro_local_api._state["status"] = "sleeping"
    entry = await _setup_entry(hass, mock_maro_local_api=mock_maro_local_api, mode="local")
    return entry.runtime_data.morning


async def configure(plan, action, **settings):
    await plan.configure(
        action, plan.data["revision"], {**DEFAULTS, **settings} if action == "save" else None
    )


async def tick(plan, when=MONDAY):
    with patch.object(dt_util, "now", return_value=when):
        await plan._tick(when)


async def test_off_by_default_and_no_late_catchup(plan, mock_maro_local_api):
    assert not plan.data["enabled"] and not plan.data["settings"]["learn"]
    await tick(plan)
    await configure(plan, "enable")
    await tick(plan, MONDAY + timedelta(minutes=1))
    await tick(plan, MONDAY - timedelta(days=1))
    assert plan.data["last"]["result"] == "day_off"
    await configure(plan, "save", days=[6])
    assert not plan.data["enabled"]
    await tick(plan, MONDAY + timedelta(days=6))
    mock_maro_local_api.async_send_action.assert_not_called()
    await configure(plan, "enable")
    await tick(plan, MONDAY + timedelta(days=6))
    mock_maro_local_api.async_send_action.assert_awaited_once_with("preheat")


async def test_one_attempt_even_after_race_rearm_and_reload(plan, mock_maro_local_api):
    await configure(plan, "enable")
    with patch.object(dt_util, "now", return_value=MONDAY):
        await asyncio.gather(plan._tick(MONDAY), plan._tick(MONDAY))
    assert plan.data["last"]["result"] == "sent"
    mock_maro_local_api._state["status"] = "sleeping"
    await plan.local.async_refresh()
    await configure(plan, "disable")
    await configure(plan, "enable")
    restored = MorningPlan(plan.hub)
    await restored.async_setup()
    assert restored.data == plan.data
    await tick(restored)
    mock_maro_local_api.async_send_action.assert_awaited_once_with("preheat")


@pytest.mark.parametrize(
    ("changes", "entity", "state", "reason"),
    [
        ({"holiday": "calendar.region"}, "calendar.region", "on", "holiday"),
        ({"holiday": "binary_sensor.workday"}, "binary_sensor.workday", "off", "holiday"),
        ({"holiday": "calendar.region"}, "calendar.region", "unavailable", "unknown"),
        ({"away": "calendar.holiday"}, "calendar.holiday", "on", "vacation"),
        ({"away": "input_boolean.vacation"}, None, None, "unknown"),
        ({"vacation": True}, None, None, "vacation"),
        ({"from_date": "2026-12-12", "through_date": "2026-12-14"}, None, None, "vacation"),
        ({"presence": "person.tester"}, "person.tester", "not_home", "absent"),
        ({"presence": "person.tester"}, "person.tester", "unknown", "unknown"),
    ],
)
async def test_guards_skip_without_retry(
    hass, plan, mock_maro_local_api, changes, entity, state, reason
):
    if entity:
        hass.states.async_set(entity, state)
    await configure(plan, "save", **changes)
    await configure(plan, "enable")
    await tick(plan)
    assert plan.data["last"]["result"] == reason
    if entity:
        hass.states.async_set(entity, "off")
    await tick(plan)
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_guards_allow_and_vacation_expires(hass, plan, mock_maro_local_api):
    for entity, value in [
        ("calendar.regional", "off"),
        ("person.tester", "home"),
        ("input_boolean.vacation", "off"),
    ]:
        hass.states.async_set(entity, value)
    await configure(
        plan,
        "save",
        holiday="calendar.regional",
        presence="person.tester",
        away="input_boolean.vacation",
        from_date="2026-12-01",
        through_date="2026-12-13",
    )
    await configure(plan, "enable")
    await tick(plan)
    mock_maro_local_api.async_send_action.assert_awaited_once_with("preheat")


@pytest.mark.parametrize(
    "status", ["idle", "panic", "water_empty", "brewing", "preheating", "offline", "unexpected"]
)
async def test_fresh_status_under_lock_required(plan, mock_maro_local_api, status):
    await configure(plan, "enable")
    mock_maro_local_api._state["status"] = status
    assert plan.local.data.status == "sleeping"
    await tick(plan)
    assert plan.data["last"]["result"] == "skipped"
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_failed_status_is_not_retried(plan, mock_maro_local_api):
    await configure(plan, "enable")
    mock_maro_local_api._state["status_error"] = MaroLocalConnectionError("offline")
    await tick(plan)
    assert plan.data["last"]["result"] == "failed"
    mock_maro_local_api._state["status_error"] = None
    await tick(plan)
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_disable_during_fresh_check(plan, mock_maro_local_api):
    async def disable():
        await configure(plan, "disable")
        return "sleeping"

    mock_maro_local_api.async_get_status.side_effect = disable
    await configure(plan, "enable")
    await tick(plan)
    assert not plan.data["enabled"]
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_storage_failure_prevents_automatic_start(plan, mock_maro_local_api):
    await configure(plan, "enable")
    with patch.object(plan.store, "async_save", new=AsyncMock()), pytest.raises(HomeAssistantError):
        await tick(plan)
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_switch_off_does_not_power_the_plug(hass, mock_maro_local_api):
    mock_maro_local_api._state["status"] = "sleeping"
    entry = await _setup_entry(
        hass,
        mock_maro_local_api=mock_maro_local_api,
        mode="local",
        options={CONF_SMART_PLUG_SWITCH: "switch.espresso"},
    )
    hass.states.async_set("switch.espresso", "off")
    plan = entry.runtime_data.morning
    await configure(plan, "enable")
    await tick(plan)
    assert plan.data["last"]["result"] == "plug"
    mock_maro_local_api.async_send_action.assert_not_called()


def test_prediction_robust_same_day_weekend_and_noisy_history():
    today = MONDAY.date()
    samples = {
        "2026-12-07": 450,
        "2026-11-30": 452,
        "2026-11-23": 700,
        "2026-12-12": 600,
        "2026-12-13": 615,
        "2026-12-06": 610,
        "2026-01-01": 300,
        "2026-12-14": 390,
    }
    monday = predict(today, samples, today)
    assert (monday["group"], monday["median"], monday["spread"], monday["count"]) == (
        "same",
        "07:32",
        2,
        3,
    )
    saturday = predict(today + timedelta(days=5), samples, today)
    assert (saturday["count"], saturday["median"], saturday["reason"]) == (1, "10:00", "few")
    assert (
        predict(today, {"2026-12-07": 300, "2026-11-30": 450, "2026-11-23": 610}, today)["reason"]
        == "irregular"
    )
    assert (
        predict(today, {"2026-11-02": 401, "2026-11-09": 402, "2026-11-16": 403}, today)["reason"]
        == "stale"
    )


async def test_local_learning_is_independent_and_explained(hass, plan, mock_maro_local_api):
    await configure(plan, "save", learn=True)
    for days in (21, 14, 7):
        start = MONDAY - timedelta(days=days) + timedelta(minutes=15)
        with patch.object(dt_util, "now", return_value=start):
            plan.local._emit_brew_event("brew_started", {})
            plan.local._emit_brew_event("brew_completed", {"duration_s": 25})
            await hass.async_block_till_done()
        await plan._record(start + timedelta(hours=1))
    with patch.object(dt_util, "now", return_value=MONDAY):
        data = plan.view()
    assert data["days"][0]["time"] == "07:15"
    assert len(data["days"][0]["samples"]) == 3
    assert data["days"][0]["samples"][0] == {"day": "2026-12-07", "time": "07:30"}
    await tick(plan)
    mock_maro_local_api.async_send_action.assert_not_called()
    await configure(plan, "enable")
    await tick(plan)
    mock_maro_local_api.async_send_action.assert_awaited_once_with("preheat")
    await configure(plan, "reset")
    assert not plan.data["enabled"] and not plan.data["samples"]


async def test_no_fallback_on_insufficient_samples_or_after_brew(plan, mock_maro_local_api):
    await configure(plan, "save", learn=True)
    await configure(plan, "enable")
    await tick(plan)
    assert plan.data["last"] is None
    await configure(plan, "save")
    await configure(plan, "enable")
    await plan._record(MONDAY - timedelta(minutes=8))
    await tick(plan)
    assert plan.data["last"]["result"] == "brewed"
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_hybrid_seeds_only_one_machine(hass, mock_maro_api, mock_maro_local_api):
    entry = await _setup_entry(hass, mock_maro_api, mock_maro_local_api, mode="hybrid")
    plan = entry.runtime_data.morning
    data = entry.runtime_data.data
    data.machine_ids = ["own"]
    data.recent_shots = [
        {"machineId": mid, "date": timestamp}
        for mid, timestamp in [
            ("own", "2026-12-10T09:00:00+01:00"),
            ("own", "2026-12-10T08:30:00+01:00"),
            ("own", "2026-12-09T09:15:00+01:00"),
            ("other", "2026-12-08T09:00:00+01:00"),
        ]
    ]
    data.total_shots_library = 40
    with patch.object(
        dt_util, "as_local", side_effect=lambda t: t.astimezone(ZoneInfo("Europe/Zurich"))
    ):
        assert plan._seed(date(2026, 12, 14)) == {"2026-12-10": 510}
        data.machine_ids.append("other")
        assert plan._seed(date(2026, 12, 14)) == {}


@pytest.mark.parametrize(
    "invalid",
    [
        {"days": []},
        {"days": [1, 1]},
        {"days": [False]},
        {"time": "02:30"},
        {"time": "9:00"},
        {"learn": "yes"},
        {"lead": True},
        {"lead": 61},
        {"holiday": "light.coffee"},
        {"from_date": "2026-12-12"},
        {"from_date": "2026-12-02", "through_date": "2026-12-01"},
    ],
)
def test_settings_validation(invalid):
    with pytest.raises((ValueError, vol.Invalid)):
        validate_settings({**DEFAULTS, **invalid})


async def test_morning_admin_only_explicit_entry_and_revision(
    hass, plan, hass_ws_client, hass_read_only_access_token
):
    entry = plan.entry.entry_id
    read_only = await hass_ws_client(hass, access_token=hass_read_only_access_token)
    client = await hass_ws_client(hass)

    async def request(ws, i, action, **kw):
        await ws.send_json(
            {"id": i, "type": f"{DOMAIN}/morning", "entry_id": entry, "action": action, **kw}
        )
        return await ws.receive_json()

    assert not (await request(read_only, 1, "read"))["success"]
    assert not (await request(read_only, 2, "enable", revision=plan.data["revision"]))["success"]
    assert not (await request(client, 1, "read", entry_id=""))["success"]
    revision = (await request(client, 2, "read"))["result"]["revision"]
    saved = (
        await request(client, 3, "save", revision=revision, settings={**DEFAULTS, "learn": True})
    )["result"]
    assert saved["settings"]["learn"] and not saved["enabled"]
    assert not (await request(client, 4, "enable", revision=revision))["success"]
    assert (await request(client, 5, "enable", revision=saved["revision"]))["result"]["enabled"]
    assert not (await request(client, 6, "disable"))["result"]["enabled"]


async def test_cloud_only_has_no_scheduler(hass, mock_maro_api, hass_ws_client):
    entry = await _setup_entry(hass, mock_maro_api)
    assert entry.runtime_data.morning is None
    ws = await hass_ws_client(hass)
    await ws.send_json(
        {"id": 1, "type": f"{DOMAIN}/morning", "action": "read", "entry_id": entry.entry_id}
    )
    assert not (await ws.receive_json())["success"]


async def test_actual_listener_runs_without_a_dashboard_and_unloads(
    hass, plan, mock_maro_local_api
):
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    await configure(plan, "save", days=list(range(7)))
    await configure(plan, "enable")
    due = (dt_util.now() + timedelta(days=1)).replace(hour=7, minute=15, second=0, microsecond=0)
    with patch.object(dt_util, "now", return_value=due):
        async_fire_time_changed(hass, due)
        await hass.async_block_till_done(wait_background_tasks=True)
    mock_maro_local_api.async_send_action.assert_awaited_once_with("preheat")
    assert await hass.config_entries.async_unload(plan.entry.entry_id)
    assert not plan.active
    await tick(plan, due + timedelta(days=1))
    mock_maro_local_api.async_send_action.assert_awaited_once()


async def test_on_vacation_no_sample_pollutes_learning(hass, plan):
    await configure(plan, "save", learn=True, away="calendar.away")
    hass.states.async_set("calendar.away", "on")
    await plan._record(MONDAY)
    hass.states.async_set("calendar.away", "off")
    await plan._record(MONDAY + timedelta(hours=1))
    assert not plan.data["samples"]
    await plan._record(MONDAY + timedelta(days=1))
    assert plan.data["samples"] == {"2026-12-15": 435}


async def test_dashboard_privacy_and_active_machine(
    hass, plan, hass_ws_client, hass_read_only_access_token
):
    for user, permitted in [
        (await hass_ws_client(hass), True),
        (await hass_ws_client(hass, access_token=hass_read_only_access_token), False),
    ]:
        await user.send_json(
            {
                "type": f"{DOMAIN}/get_state",
                "id": 1,
                "include_morning": True,
                "entry_id": plan.entry.entry_id,
            }
        )
        info = (await user.receive_json())["result"]
        assert bool(info["morning"]) == permitted
        if permitted:
            assert not info["morning"]["enabled"]
            assert len(info["morning"]["days"]) == 8
            assert not info["morning"]["settings"]["learn"]


async def test_corrupt_saved_plan_never_arms(plan, mock_maro_local_api):
    await configure(plan, "enable")
    await plan.store.async_save({**plan.data, "last": {"result": "sent"}})
    recovered = MorningPlan(plan.hub)
    await recovered.async_setup()
    assert not recovered.view()["enabled"]
    await tick(recovered)
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_arming_is_revoked_when_machine_changes(plan):
    await configure(plan, "enable")
    await plan.store.async_save({**plan.data, "device": "other.local"})
    replacement = MorningPlan(plan.hub)
    await replacement.async_setup()
    assert not replacement.data["enabled"]
    assert not (await replacement.store.async_load())["enabled"]


async def test_early_prediction_is_blocked(plan, mock_maro_local_api):
    await configure(plan, "save", learn=True, lead=60)
    plan.data["samples"] = {"2026-12-07": 245, "2026-11-30": 250, "2026-11-23": 255}
    await configure(plan, "enable")
    with patch.object(dt_util, "now", return_value=MONDAY):
        today = plan.view()["days"][0]
    assert today["reason"] == "early" and today["time"] is None
    await tick(plan, MONDAY.replace(hour=3, minute=10))
    mock_maro_local_api.async_send_action.assert_not_called()


def test_excluded_sundays_and_known_vacation_days_do_not_train_saturday():
    today = MONDAY.date()
    saturday = today + timedelta(days=5)
    samples = {
        "2026-12-12": 455,
        "2026-12-05": 460,
        "2026-11-28": 650,
        "2026-12-13": 720,
        "2026-12-06": 710,
    }
    cfg = {**DEFAULTS, "from_date": "2026-11-27", "through_date": "2026-11-29"}
    estimate = predict(saturday, samples, today, cfg)
    assert estimate["count"] == 2
    assert estimate["reason"] == "few"
    assert predict(saturday, samples, today, DEFAULTS)["count"] == 3


def test_do_not_round_a_large_deviation_down_to_the_limit():
    today = MONDAY.date()
    samples = {"2026-12-07": 420, "2026-11-30": 425, "2026-11-23": 481, "2026-11-16": 488}
    estimate = predict(today, samples, today)
    assert estimate["spread"] == 30.5
    assert estimate["reason"] == "irregular"


async def test_preview_distinguishes_current_from_final_exclusions(hass, plan, mock_maro_local_api):
    await configure(plan, "save", presence="person.tester")
    await configure(plan, "enable")
    hass.states.async_set("person.tester", "not_home")
    with patch.object(dt_util, "now", return_value=MONDAY - timedelta(minutes=5)):
        view = plan.view()["days"]
    assert view[0]["guard"] == "absent" and view[0]["block"] is None
    assert view[0]["time"] == "07:15"
    assert view[1]["guard"] is None and view[6]["block"] == "day_off"
    await tick(plan)
    hass.states.async_set("person.tester", "home")
    with patch.object(dt_util, "now", return_value=MONDAY + timedelta(minutes=5)):
        today = plan.view()["days"][0]
    assert today["guard"] is None and today["block"] == "absent"
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_failed_disable_still_stops_running_schedule(plan, mock_maro_local_api):
    await configure(plan, "enable")
    with patch.object(plan.store, "async_save", new=AsyncMock()), pytest.raises(HomeAssistantError):
        await configure(plan, "disable")
    assert not plan.data["enabled"]
    await tick(plan)
    mock_maro_local_api.async_send_action.assert_not_called()


async def test_reset_prevents_old_shots_returning_after_reload_and_cloud_reconnect(
    hass, mock_maro_api, mock_maro_local_api
):
    entry = await _setup_entry(hass, mock_maro_api, mock_maro_local_api, mode="hybrid")
    plan = entry.runtime_data.morning
    with patch.object(plan, "_seed", return_value={"2026-12-07": 417}):
        await configure(plan, "save", learn=True)
    assert plan.view()["sample_count"] == 1
    await configure(plan, "save", learn=False)
    await configure(plan, "enable")
    old_revision = plan.data["revision"]
    await configure(plan, "reset")
    assert plan.view()["sample_count"] == 0
    assert not plan.data["enabled"]
    await plan._record(MONDAY, old_revision)
    assert not plan.data["samples"]
    await plan.hub.async_set_cloud_enabled(False)
    await plan.hub.async_set_cloud_enabled(True)
    restored = MorningPlan(plan.hub)
    await restored.async_setup()
    with patch.object(restored, "_seed") as seed:
        await configure(restored, "save", learn=True)
        seed.assert_not_called()
    assert not restored.data["samples"]
    await restored._record(MONDAY)
    assert restored.data["samples"] == {"2026-12-14": 435}
    assert not restored.data["enabled"]
    mock_maro_local_api.async_send_action.assert_not_called()


@pytest.mark.parametrize("weekday", range(7))
async def test_every_weekday_requires_its_own_history(plan, mock_maro_local_api, weekday):
    target = MONDAY + timedelta(days=weekday)
    await configure(plan, "save", learn=True, days=list(range(7)))
    # Six other well-sampled days used to arm a day with no relevant history.
    samples = {(target.date() - timedelta(days=n)).isoformat(): 450 for n in range(1, 29) if n % 7}
    plan.data["samples"] = samples
    await configure(plan, "enable")
    for count in range(3):
        estimate = plan._plan(target.date(), target.date())
        assert estimate["count"] == count and estimate["reason"] == "few"
        assert estimate["time"] is None
        await tick(plan, target)
        mock_maro_local_api.async_send_action.assert_not_called()
        samples[(target.date() - timedelta(weeks=count + 1)).isoformat()] = 450 + weekday * 30
    result = plan._plan(target.date(), target.date())
    assert result["count"] == 3 and result["reason"] is None
    assert all(date.fromisoformat(s["day"]).weekday() == weekday for s in result["samples"])
    when = target + timedelta(minutes=weekday * 30)
    assert result["time"] == when.strftime("%H:%M")
    await tick(plan, when)
    mock_maro_local_api.async_send_action.assert_awaited_once_with("preheat")


async def test_sunday_learning_is_independent_of_start_permission(plan, mock_maro_local_api):
    sunday = MONDAY - timedelta(days=1)
    await configure(plan, "save", learn=True)
    for weeks in (2, 1, 0):
        await plan._record(sunday - timedelta(weeks=weeks) + timedelta(minutes=15))
    with patch.object(dt_util, "now", return_value=sunday + timedelta(hours=1)):
        view = plan.view()
    assert view["recorded_today"]
    assert view["days"][0]["count"] == 2
    assert view["days"][7]["count"] == 3
    assert view["days"][7]["block"] == "day_off"
    assert view["days"][6]["count"] == 0
    await configure(plan, "enable")
    await tick(plan, sunday + timedelta(weeks=1))
    mock_maro_local_api.async_send_action.assert_not_called()


def test_forecast_does_not_use_future_or_expired_samples():
    today = MONDAY.date()
    shots = {(today + timedelta(weeks=n)).isoformat(): 480 for n in (-9, -8, -7, 0, 1)}
    assert predict(today, shots, today)["count"] == 2
    future = predict(today + timedelta(weeks=1), shots, today)
    assert [sample["day"] for sample in future["samples"]] == [
        today.isoformat(),
        (today - timedelta(weeks=7)).isoformat(),
    ]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_morning_card_suggests_matching_conditions_and_preserves_existing_ones():
    card = Path(__file__).resolve().parents[1] / "custom_components/maro_model_1/frontend/maro-model-1-cards.js"
    script = r"""
const assert = require("node:assert/strict");
const code = require("node:fs").readFileSync(process.argv[1], "utf8");
const helper = code.slice(code.indexOf("function morningSources("), code.indexOf("function morningStrings("));
const sources = require("node:vm").runInNewContext(helper + "\nmorningSources");
const entity = (friendly_name, device_class) => ({attributes: {friendly_name, device_class}});
const states = {
  "calendar.meals": entity("Mealie"),
  "calendar.workouts": entity("Training"),
  "input_boolean.absent": entity("Nicht zu Hause"),
  "binary_sensor.front_door": entity("Eingang", "door"),
  "binary_sensor.living_room": entity("Wohnzimmer", "occupancy"),
  "device_tracker.router": entity("Router"),
};
for (let i=0; i<399; i++) states["binary_sensor.smoke_alarm_"+i]=entity("Smoke alarm "+i);
const hass = {states, entities: {
  "calendar.region": {platform:"holiday"},
  "binary_sensor.office": {platform:"workday"},
}};
const ids = key => Array.from(sources(hass, key, ""), v=>v.id).sort();
for (const key of ["holiday","away","presence"]) assert.deepEqual(ids(key), []);
Object.assign(states, {
  "person.user": entity("Person"),
  "binary_sensor.family": entity("Familie", "presence"),
  "input_boolean.home": entity("Jemand zu Hause"),
  "input_boolean.urlaubsmodus": entity("Urlaubsmodus"),
  "calendar.region": entity("Zürich"),
  "calendar.public": entity("Öffentliche Feiertage"),
  "binary_sensor.office": entity("Office"),
});
assert.deepEqual(ids("holiday"), ["binary_sensor.office","calendar.public","calendar.region"]);
assert.deepEqual(ids("away"), ["input_boolean.urlaubsmodus"]);
assert.deepEqual(ids("presence"), ["binary_sensor.family","input_boolean.home","person.user"]);
for (const old of ["device_tracker.router","person.missing"]) {
  const previous = sources(hass, "presence", old)[0];
  assert.equal(previous.id, old);
  assert.equal(previous.previous, true);
}
"""
    subprocess.run(["node", "-e", script, str(card)], check=True, timeout=10)


async def test_plan_survives_discovery_adding_the_mac(hass, plan, mock_maro_local_api):
    """Discovery completes the same machine. It must not cost the user the schedule."""
    await configure(plan, "save", learn=True, time="06:30")
    plan.data["samples"] = {"2026-12-14": 430}
    await configure(plan, "enable")
    expected = {k: v for k, v in plan.data.items() if k != "device"}

    async def discover(ip):
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_DHCP},
            data=DhcpServiceInfo(ip=ip, hostname="mm1-test", macaddress="112233445566"),
        )

    with (
        patch.object(hass.config_entries, "async_schedule_reload"),
        patch.object(hass.config_entries, "async_reload"),
    ):
        await discover(plan.entry.data["local_host"])
        assert plan.entry.data["local_mac"] == "11:22:33:44:55:66"
        # The running plan stays usable until the reload.
        await tick(plan, MONDAY.replace(hour=4))
        assert plan._blocked(MONDAY) is None

        restored = MorningPlan(plan.hub)
        await restored.async_setup()
        assert {k: v for k, v in restored.data.items() if k != "device"} == expected
        assert (await restored.store.async_load())["device"] == "11:22:33:44:55:66"

        # The plan now follows the MAC when the router assigns another address.
        await discover("172.23.10.200")
        assert plan.entry.data["local_host"] == "172.23.10.200"
        moved = MorningPlan(plan.hub)
        await moved.async_setup()
        assert {k: v for k, v in moved.data.items() if k != "device"} == expected
    mock_maro_local_api.async_send_action.assert_not_called()
