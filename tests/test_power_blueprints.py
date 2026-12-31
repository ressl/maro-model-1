"""The power scripts press the button only when ping and status agree, and the schedule calls them."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
from typing import Any

from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

SCRIPTS = Path(__file__).parents[1] / "blueprints/script/maro_model_1"
AUTOMATIONS = Path(__file__).parents[1] / "blueprints/automation/maro_model_1"
PING = "binary_sensor.machine_ping"
STATUS = "sensor.machine_status"
LAST_PRESS = "input_datetime.last_press"
PRESSER = "switch.presser"
INPUTS = {
    "presser_switch": PRESSER,
    "ping_sensor": PING,
    "status_sensor": STATUS,
    "last_press": LAST_PRESS,
    "notify_service": "notify.test",
}


class Machine:
    """Entities and services around a script made from one of the blueprints."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.presses = 0
        self.ping_after_press: str | None = None
        self.notifications = async_mock_service(hass, "notify", "test")
        self.api_presses = async_mock_service(hass, "button", "press")
        self.stamps = async_mock_service(hass, "input_datetime", "set_datetime")
        async_mock_service(hass, "homeassistant", "update_entity")
        hass.services.async_register("switch", "toggle", self._press)

    async def _press(self, call: ServiceCall) -> None:
        assert call.data["entity_id"] == [PRESSER]
        self.presses += 1
        if self.ping_after_press:
            self.hass.states.async_set(PING, self.ping_after_press)

    def set(self, ping: str, status: str, seconds_since_press: float = 3600) -> None:
        self.hass.states.async_set(PING, ping)
        self.hass.states.async_set(STATUS, status)
        stamp = dt_util.utcnow().timestamp() - seconds_since_press
        self.hass.states.async_set(LAST_PRESS, "set", {"timestamp": stamp})

    async def add_script(self, name: str, **inputs: Any) -> None:
        path = SCRIPTS / f"{name}.yaml"
        blueprint = Blueprint(
            load_yaml(str(path)), expected_domain="script", path=str(path), schema=BLUEPRINT_SCHEMA
        )
        use = {"use_blueprint": {"path": str(path), "input": {**INPUTS, **inputs}}}
        filled = BlueprintInputs(blueprint, use)
        filled.validate()
        config = filled.async_substitute()
        assert await async_setup_component(self.hass, "script", {"script": {"power": config}})

    async def start(self) -> None:
        """Start the script and let it run up to its first wait."""
        await self.hass.services.async_call("script", "turn_on", {"entity_id": "script.power"})
        await self.settle()

    async def settle(self) -> None:
        for _ in range(50):
            await asyncio.sleep(0)

    async def advance(self, wait: timedelta) -> None:
        """End the current wait or delay."""
        async_fire_time_changed(self.hass, dt_util.utcnow() + wait)
        await self.settle()

    async def run(self, *waits: timedelta) -> None:
        """Run the script to its end, passing the given waits on the way."""
        await self.start()
        for wait in waits:
            await self.advance(wait)
        await self.hass.async_block_till_done()


@pytest.fixture
def machine(hass: HomeAssistant) -> Machine:
    return Machine(hass)


@pytest.mark.parametrize("name", ["bot_power_on", "bot_power_on_de"])
async def test_power_on_presses_once_when_both_signals_report_off(
    machine: Machine, name: str
) -> None:
    await machine.add_script(name, preheat_button="button.preheat")
    machine.set(ping="off", status="offline")
    machine.ping_after_press = "on"
    await machine.run()
    assert machine.presses == 1
    assert len(machine.stamps) == 1
    assert not machine.notifications
    assert not machine.api_presses


async def test_power_on_wakes_a_sleeping_machine_without_a_press(machine: Machine) -> None:
    await machine.add_script("bot_power_on", preheat_button="button.preheat")
    machine.set(ping="on", status="sleeping")
    await machine.run()
    assert machine.presses == 0
    assert [call.data["entity_id"] for call in machine.api_presses] == [["button.preheat"]]


async def test_power_on_can_leave_a_sleeping_machine_asleep(machine: Machine) -> None:
    await machine.add_script(
        "bot_power_on", preheat_button="button.preheat", wake_from_sleep=False
    )
    machine.set(ping="on", status="sleeping")
    await machine.run()
    assert machine.presses == 0
    assert not machine.api_presses
    assert not machine.notifications


async def test_power_on_reports_disagreeing_signals_instead_of_pressing(machine: Machine) -> None:
    await machine.add_script("bot_power_on", preheat_button="button.preheat")
    machine.set(ping="off", status="sleeping")
    await machine.run(timedelta(minutes=3))
    assert machine.presses == 0
    assert len(machine.notifications) == 1
    assert "sleeping" in machine.notifications[0].data["message"]


@pytest.mark.parametrize("name", ["bot_power_on", "bot_power_off"])
async def test_no_press_shortly_after_the_last_one(machine: Machine, name: str) -> None:
    button = "preheat_button" if name == "bot_power_on" else "sleep_button"
    await machine.add_script(name, lockout_seconds=60, **{button: "button.api"})
    if name == "bot_power_on":
        machine.set(ping="off", status="offline", seconds_since_press=10)
    else:
        machine.set(ping="on", status="sleeping", seconds_since_press=10)
    await machine.run()
    assert machine.presses == 0
    assert not machine.stamps
    assert len(machine.notifications) == 1
    assert "60 s" in machine.notifications[0].data["message"]


async def test_power_on_does_not_press_a_second_time(machine: Machine) -> None:
    await machine.add_script("bot_power_on", preheat_button="button.preheat")
    machine.set(ping="off", status="offline")
    await machine.run(timedelta(minutes=4))
    assert machine.presses == 1
    assert len(machine.notifications) == 1


@pytest.mark.parametrize("name", ["bot_power_off", "bot_power_off_de"])
async def test_power_off_leaves_a_machine_that_is_off_alone(machine: Machine, name: str) -> None:
    await machine.add_script(name, sleep_button="button.sleep")
    machine.set(ping="off", status="offline")
    await machine.run()
    assert machine.presses == 0
    assert not machine.notifications
    assert not machine.api_presses


async def test_power_off_presses_once_when_the_machine_sleeps(machine: Machine) -> None:
    await machine.add_script("bot_power_off", sleep_button="button.sleep")
    machine.set(ping="on", status="sleeping")
    machine.ping_after_press = "off"
    await machine.start()
    assert machine.presses == 1
    assert len(machine.stamps) == 1
    assert not machine.api_presses
    await machine.advance(timedelta(seconds=46))
    await machine.advance(timedelta(minutes=2))
    await machine.hass.async_block_till_done()
    assert machine.presses == 1
    assert not machine.notifications


async def test_power_off_reports_a_machine_that_keeps_running(machine: Machine) -> None:
    await machine.add_script("bot_power_off", sleep_button="button.sleep")
    machine.set(ping="on", status="sleeping")
    await machine.start()
    for minutes in range(1, 12):
        await machine.advance(timedelta(minutes=minutes))
    await machine.hass.async_block_till_done()
    assert machine.presses == 1
    assert len(machine.notifications) == 1


async def test_power_off_sends_an_idle_machine_to_sleep_first(machine: Machine) -> None:
    await machine.add_script("bot_power_off", sleep_button="button.sleep")
    machine.set(ping="on", status="idle")
    machine.ping_after_press = "off"
    await machine.start()
    assert [call.data["entity_id"] for call in machine.api_presses] == [["button.sleep"]]
    assert machine.presses == 0
    machine.hass.states.async_set(STATUS, "sleeping")
    await machine.settle()
    assert machine.presses == 1
    await machine.advance(timedelta(seconds=46))
    await machine.advance(timedelta(minutes=2))
    await machine.hass.async_block_till_done()


async def test_power_off_waits_while_the_machine_is_busy(machine: Machine) -> None:
    await machine.add_script("bot_power_off", sleep_button="button.sleep")
    machine.set(ping="on", status="brewing")
    await machine.run(timedelta(minutes=21))
    assert machine.presses == 0
    assert not machine.api_presses
    assert len(machine.notifications) == 1
    assert "brewing" in machine.notifications[0].data["message"]


async def test_scripts_do_not_run_at_the_same_time(machine: Machine) -> None:
    await machine.add_script(
        "bot_power_on", preheat_button="button.preheat", other_script="script.other"
    )
    machine.set(ping="off", status="offline")
    machine.hass.states.async_set("script.other", "on")
    await machine.run()
    assert machine.presses == 0
    assert len(machine.notifications) == 1


@pytest.mark.parametrize(
    ("name", "now", "blocked", "expected"),
    [
        ("power_schedule", "2026-01-05 07:59:58", False, "script.power_on"),  # Monday
        ("power_schedule_de", "2026-01-05 07:59:58", False, "script.power_on"),
        ("power_schedule", "2026-01-05 07:59:58", True, None),
        ("power_schedule", "2026-01-05 09:59:58", False, None),
        ("power_schedule", "2026-01-03 07:59:58", False, None),  # Saturday
        ("power_schedule", "2026-01-03 09:59:58", False, "script.power_on"),
        ("power_schedule", "2026-01-03 09:59:58", True, None),
        ("power_schedule", "2026-01-05 23:59:58", True, "script.power_off"),
    ],
)
async def test_schedule_calls_the_right_script(
    hass: HomeAssistant, freezer, name: str, now: str, blocked: bool, expected: str | None
) -> None:
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to(f"{now}+00:00")
    calls = async_mock_service(hass, "script", "turn_on")
    hass.states.async_set("input_boolean.away", "on" if blocked else "off")
    hass.states.async_set("calendar.holidays", "off")
    path = AUTOMATIONS / f"{name}.yaml"
    blueprint = Blueprint(
        load_yaml(str(path)),
        expected_domain="automation",
        path=str(path),
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    inputs = {
        "power_on_script": "script.power_on",
        "power_off_script": "script.power_off",
        "block_entities": ["input_boolean.away", "calendar.holidays"],
    }
    filled = BlueprintInputs(blueprint, {"use_blueprint": {"path": str(path), "input": inputs}})
    filled.validate()
    config = {"id": "schedule", "alias": "Schedule", **filled.async_substitute()}
    assert await async_setup_component(hass, "automation", {"automation": [config]})
    await hass.async_block_till_done()

    freezer.tick(timedelta(seconds=4))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert [call.data["entity_id"] for call in calls] == ([[expected]] if expected else [])
    # Home Assistant 2024.12 keeps the time triggers until the automation is switched off.
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.schedule"}, blocking=True
    )
