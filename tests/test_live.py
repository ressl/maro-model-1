"""Firmware 2.2, 2.2.1 and 2.2.2 on a loopback-only TLS simulator, including real SSE."""

import asyncio
from collections import Counter
from datetime import datetime
from ipaddress import ip_address
import json
import ssl
import sys
import tempfile
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_ZEROCONF
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.config_flow import DhcpServiceInfo, ZeroconfServiceInfo
from custom_components.maro_model_1.const import (
    CONF_CLOUD_PAUSED,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    DOMAIN,
)
from custom_components.maro_model_1.diagnostics import async_get_config_entry_diagnostics
from custom_components.maro_model_1.local_api import (
    MaroLocalApiClient,
    MaroLocalApiError,
    MaroLocalAuthError,
    MaroLocalBusyError,
    MaroLocalConnectionError,
    MaroLocalNotFoundError,
)
from custom_components.maro_model_1.morning import DEFAULTS
from custom_components.maro_model_1.tls import create_ssl_context

from .conftest import (
    SAMPLE_LOCAL_TOKEN,
    make_hybrid_config_entry_data,
    make_local_config_entry_data,
)
from .test_tls_diagnostics_repairs import _generate_test_cert

STREAM = pytest.mark.skipif(sys.version_info < (3, 13), reason="maro-api requires Python 3.13")


class Machine:
    def __init__(self):
        self.version = "2.2"
        self.calls = Counter()
        self.status = "sleeping"
        self.update = None
        self.cup_tray = 45
        self.preheat = None
        self.actions = []
        self.profile = {
            "id": "1/2/3",
            "name": "Test",
            "mode": "expert",
            "coffee": "Bean",
            "roaster": "Test",
        }
        self.streams = asyncio.Queue()
        self.stream_error = None
        self.location = None
        self.info_status = 200
        self.status_code = 200
        self.action_code = 200
        self.profile_code = 200

    def status_data(self):
        data = {"status": self.status, "update": self.update}
        if self.version == "2.2.2":
            data["machine"] = {
                "heater": {
                    "cup_tray_target": None if self.status == "sleeping" else self.cup_tray,
                    "preheat_percent": self.preheat,
                },
                "active_profile": self.profile["id"],
            }
        return data

    def profiles(self):
        return {"active": self.profile["id"], "profiles": [self.profile]}

    async def route(self, request):
        path = request.path
        op = path.rsplit("/", 1)[1]
        self.calls[request.method, path] += 1
        assert request.transport.get_extra_info("ssl_object").version() == "TLSv1.3"
        if request.headers.get("Authorization") != f"Bearer {SAMPLE_LOCAL_TOKEN}":
            return web.Response(status=401)
        if path.startswith("/api/v1/"):
            if self.version == "2.2":
                return web.Response(status=404)
        elif self.version != "2.2":
            if self.version == "only-v1":
                return web.Response(status=404)
            return web.Response(status=308, headers={"Location": self.location or "/api/v1/" + op})
        if op == "status":
            if self.status_code != 200:
                return web.Response(status=self.status_code)
            return web.json_response(
                {"status": self.status} if self.version == "2.2" else self.status_data()
            )
        if op == "profiles":
            if self.profile_code != 200:
                return web.Response(status=self.profile_code)
            if request.method == "POST" and (await request.json())["active"] != "1/2/3":
                return web.Response(status=404)
            return web.json_response(self.profiles())
        if op == "action":
            if self.action_code != 200:
                return web.Response(status=self.action_code)
            body = await request.json()
            self.actions.append(body)
            if body["action"] == "set_cup_tray" and self.version == "2.2.2":
                target = body["data"]["temperature"]
                self.cup_tray = target if target > 30 else 0
            else:
                self.status = {"preheat": "preheating", "sleep": "sleeping"}[body["action"]]
            return web.json_response(self.status_data())
        if op == "info":
            return web.json_response(
                {
                    "id": "MM1-FIXTURE-ONLY",
                    "model": "mm1",
                    "api_version": 1,
                    "app_version": self.version,
                    "os_version": "v2.2.1",
                },
                status=self.info_status,
            )
        if op == "events":
            if self.stream_error:
                return web.Response(status=self.stream_error)
            resp = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
            await resp.prepare(request)
            stream = asyncio.Queue()
            self.streams.put_nowait(stream)
            while (event := await stream.get()) is not None:
                kind, body = event
                data = f"event: {kind}\ndata: {json.dumps(body)}\n\n".encode()
                await resp.write(data[:5])
                await resp.write(data[5:])
            return resp
        return web.Response(status=404)


@pytest.fixture
async def machine(socket_enabled):
    simulator = Machine()
    app = web.Application()
    app.router.add_route("*", "/api/{path:.*}", simulator.route)
    cert, key = _generate_test_cert()
    simulator.pin = cert
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    with tempfile.NamedTemporaryFile("w") as crt, tempfile.NamedTemporaryFile("w") as pem:
        crt.write(cert)
        crt.flush()
        pem.write(key)
        pem.flush()
        context.load_cert_chain(crt.name, pem.name)
    runner = web.AppRunner(app, shutdown_timeout=0.1, handler_cancellation=True)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=context)
    await site.start()
    simulator.host = f"127.0.0.1:{runner.addresses[0][1]}"
    try:
        yield simulator
    finally:
        await runner.cleanup()


async def setup_local(hass, machine, *, paused_cloud=False):
    data = make_local_config_entry_data()
    if paused_cloud:
        data = {**make_hybrid_config_entry_data(), CONF_CLOUD_PAUSED: True}
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="test-local",
        data={
            **data,
            CONF_LOCAL_CERTIFICATE: machine.pin,
            CONF_LOCAL_HOST: machine.host,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def wait_until(coord, predicate):
    changed = asyncio.Event()
    remove = coord.async_add_listener(changed.set)
    try:
        async with asyncio.timeout(3):
            while not predicate():
                await changed.wait()
                changed.clear()
    finally:
        remove()


@pytest.mark.parametrize("version", ["2.2", "2.2.1", "2.2.2", "only-v1"])
async def test_transport_legacy_v1_and_rollback(machine, version):
    machine.version = version
    async with aiohttp.ClientSession() as session:
        client = MaroLocalApiClient(
            session, machine.host, SAMPLE_LOCAL_TOKEN, ssl_context=create_ssl_context(machine.pin)
        )
        assert (await client.async_test_connection())[0] == "sleeping"
        assert client.versioned == (version != "2.2")
        assert await client.async_preheat() == "preheating"
        assert await client.async_sleep() == "sleeping"
        assert (await client.async_select_profile("1/2/3")).active == "1/2/3"
        with pytest.raises(MaroLocalNotFoundError):
            await client.async_select_profile("2/3/4")
        machine.action_code = 409
        with pytest.raises(MaroLocalBusyError):
            await client.async_preheat()
        prefix = "/api" if version == "2.2" else "/api/v1"
        assert machine.calls["POST", prefix + "/action"] == 3
        assert machine.calls["POST", prefix + "/profiles"] == 2
        assert sum(n for (m, _), n in machine.calls.items() if m == "POST") == 5
        assert machine.calls["GET", "/api/status"] == 1
        if version == "2.2":
            assert not any("/v1/" in p for _, p in machine.calls)
        machine.version = "2.2"
        assert await client.async_get_status() == "sleeping"
        assert not client.versioned and not client.info
        machine.version = "2.2.1"
        machine.action_code = 200
        assert await client.async_preheat() == "preheating"
        assert client.versioned
        machine.status_code = 401
        with pytest.raises(MaroLocalAuthError):
            await client.async_get_status()


async def test_no_unrelated_redirect(machine):
    machine.version = "2.2.1"
    machine.location = "/api/v1/profiles"
    async with aiohttp.ClientSession() as session:
        client = MaroLocalApiClient(
            session, machine.host, SAMPLE_LOCAL_TOKEN, ssl_context=create_ssl_context(machine.pin)
        )
        with pytest.raises(MaroLocalApiError, match="redirect"):
            await client.async_get_status()
    assert list(machine.calls) == [("GET", "/api/status")]


@STREAM
async def test_old_machine_upgrades_while_connected(hass, machine, hass_ws_client):
    entry = await setup_local(hass, machine)
    hub = entry.runtime_data
    coord = hub.local_coordinator
    assert not hub.cloud_enabled and not hub.cloud_configured
    assert coord.connection_details["api_version"] == "legacy"
    assert coord.live.task is None
    assert coord.update_interval.total_seconds() == 30
    assert not any("/v1/" in path for _, path in machine.calls)
    plan = hub.morning
    await plan.configure("save", plan.data["revision"], {**DEFAULTS, "learn": True})
    machine.version = "2.2.1"
    await coord.async_refresh()
    stream = await asyncio.wait_for(machine.streams.get(), 3)
    assert coord.connection_details["connection_mode"] == "polling"
    stream.put_nowait(("future-event", {}))
    stream.put_nowait(("status", machine.status_data()))
    await wait_until(coord, lambda: coord.live.connected)
    assert coord.update_interval.total_seconds() == 90
    initial = machine.calls.copy()
    machine.profile["name"] = "New profile"
    stream.put_nowait(("profiles", machine.profiles()))
    await wait_until(coord, lambda: coord.data.active_profile.name == "New profile")
    captured = []
    coord.add_brew_event_listener(lambda event, payload: captured.append((event, payload)))
    now = datetime(2026, 12, 14, 7, 42, tzinfo=ZoneInfo("Europe/Zurich"))
    with patch.object(dt_util, "now", return_value=now):
        for status in ("brewing", "brewing", "idle", "idle"):
            stream.put_nowait(("status", {"status": status, "update": None}))
        await wait_until(coord, lambda: coord.data.session_brew_count == 1)
        await hass.async_block_till_done()
    assert [kind for kind, _ in captured] == ["brew_started", "brew_completed"]
    assert captured[-1][1]["profile"] == "New profile"
    assert plan.data["samples"] == {"2026-12-14": 462}
    assert not plan.data["enabled"]
    assert coord.data.session_brew_count == 1
    stream.put_nowait(("status", {"status": "idle", "update": "ready"}))
    await wait_until(coord, lambda: coord.data.firmware.get("update_state") == "ready")
    assert machine.calls == initial
    socket = await hass_ws_client(hass)
    await socket.send_json({"type": "maro_model_1/get_state", "id": 1, "entry_id": entry.entry_id})
    local = (await socket.receive_json())["result"]["local"]
    assert local["connection_mode"] == "sse" and local["api_version"] == 1
    assert local["update_state"] == "ready" and local["os_version"] == "v2.2.1"
    assert local["app_version"] == "2.2.1" and "MM1-FIXTURE" not in str(local)
    await hass.async_block_till_done()
    assert hass.states.is_state("sensor.maro_model_1_machine_update", "ready")
    assert hass.states.is_state("sensor.maro_model_1_machine_app_version", "2.2.1")
    machine.status = "idle"
    stream.put_nowait(None)
    await wait_until(coord, lambda: coord.live.disconnects == 1 and not coord.live.connected)
    await hass.async_block_till_done()
    assert coord.connection_details["connection_mode"] == "polling"
    assert coord.update_interval.total_seconds() == 10
    assert coord.data.session_brew_count == 1
    coord.live.retry_at = 0
    await coord.async_refresh()
    new_stream = await asyncio.wait_for(machine.streams.get(), 3)
    new_stream.put_nowait(("status", machine.status_data()))
    await wait_until(coord, lambda: coord.live.connected)
    assert coord.live.last_error is None
    await coord.async_refresh()
    assert machine.calls["GET", "/api/v1/events"] == 2
    assert not any(m == "POST" for m, _ in machine.calls)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert SAMPLE_LOCAL_TOKEN not in str(diag)
    assert "MM1-FIXTURE" not in str(diag)
    task = coord.live.task
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert task.done() and not coord.live.connected


@STREAM
async def test_profiles_recover_on_heartbeat_without_profile_change(hass, machine):
    machine.version = "2.2.1"
    with patch.object(
        MaroLocalApiClient, "async_get_profiles", side_effect=MaroLocalConnectionError("timeout")
    ):
        entry = await setup_local(hass, machine)
    coord = entry.runtime_data.local_coordinator
    assert not coord.data.profiles and coord._retry_profiles_at is not None
    stream = await asyncio.wait_for(machine.streams.get(), 3)
    coord._retry_profiles_at = 0
    stream.put_nowait(("status", machine.status_data()))
    await wait_until(coord, lambda: coord.data.active_profile is not None)
    assert coord.data.active_profile.name == "Test"
    assert coord.live.connected and coord._retry_profiles_at is None
    assert await hass.config_entries.async_unload(entry.entry_id)


@STREAM
async def test_busy_stream_and_missing_info_keep_polling(hass, machine):
    machine.version = "2.2.1"
    machine.stream_error = 503
    machine.info_status = 404
    entry = await setup_local(hass, machine)
    coord = entry.runtime_data.local_coordinator
    await wait_until(coord, lambda: coord.live.last_error == "http_503")
    await hass.async_block_till_done()
    machine.status = "idle"
    await coord.async_refresh()
    assert coord.data.status == "idle" and not coord.live.connected
    assert coord.connection_details["connection_mode"] == "polling"
    assert machine.calls["GET", "/api/v1/events"] == 1
    assert not coord.local_api.info
    assert await hass.config_entries.async_unload(entry.entry_id)


@STREAM
@pytest.mark.parametrize("already_updating", [False, True])
async def test_installing_and_disconnect_do_not_preheat(
    hass, machine, mock_maro_api, already_updating
):
    machine.version = "2.2.1"
    machine.update = "installing" if already_updating else None
    with patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api):
        entry = await setup_local(hass, machine, paused_cloud=True)
    hub = entry.runtime_data
    assert hub.cloud_configured and not hub.cloud_enabled
    coord, plan = hub.local_coordinator, hub.morning
    stream = await asyncio.wait_for(machine.streams.get(), 3)
    stream.put_nowait(("status", machine.status_data()))
    await wait_until(coord, lambda: coord.live.connected)
    await plan.configure("enable", plan.data["revision"], None)
    now = datetime(2026, 12, 14, 7, 15, tzinfo=ZoneInfo("Europe/Zurich"))
    # In the second case only the final GET before preheat sees the installation.
    machine.update = "installing"
    with patch.object(dt_util, "now", return_value=now):
        await plan._tick(now)
        assert plan.data["last"]["result"] == ("updating" if already_updating else "skipped")
        stream.put_nowait(None)
        await wait_until(coord, lambda: coord.live.disconnects == 1)
        await hass.async_block_till_done()
        machine.update = None
        await coord.async_refresh()
        await plan._tick(now)
    assert not any(method == "POST" for method, _ in machine.calls)
    mock_maro_api.async_get_stats.assert_not_awaited()
    assert await hass.config_entries.async_unload(entry.entry_id)


@STREAM
async def test_auto_sleep_confirms_current_state_and_rollback_stops_stream(hass, machine):
    machine.version = "2.2.1"
    machine.status = "idle"
    entry = await setup_local(hass, machine)
    coord = entry.runtime_data.local_coordinator
    stream = await asyncio.wait_for(machine.streams.get(), 3)
    stream.put_nowait(("status", machine.status_data()))
    await wait_until(coord, lambda: coord.live.connected)
    coord.set_auto_sleep_minutes(1)
    coord._idle_since_mono -= 61
    machine.status = "brewing"
    stream.put_nowait(("status", {"status": "idle", "update": None}))
    await wait_until(coord, lambda: coord.data.status == "brewing")
    assert not any(method == "POST" for method, _ in machine.calls)
    task = coord.live.task
    machine.version = "2.2"
    await coord.async_refresh()
    await hass.async_block_till_done()
    assert task.done() and not coord.live.connected and coord.live.task is None
    assert coord.connection_details["api_version"] == "legacy"
    assert coord.update_interval.total_seconds() == 2
    assert await hass.config_entries.async_unload(entry.entry_id)


def service(model="mm1", address="192.0.2.51"):
    ip = ip_address(address)
    return ZeroconfServiceInfo(
        ip_address=ip,
        ip_addresses=[ip],
        port=443,
        hostname="mm1-fixture.local.",
        name="MM1-Fixture._maro._tcp.local.",
        type="_maro._tcp.local.",
        properties={"model": model},
    )


async def test_zeroconf_setup_and_duplicates(hass):
    async def discover(info):
        return await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_ZEROCONF}, data=info
        )

    assert (await discover(service("different")))["reason"] == "unsupported_device"
    form = await discover(service())
    assert form["step_id"] == "local"
    assert form["description_placeholders"].get("error_detail") == ""
    assert (await discover(service()))["reason"] == "already_in_progress"
    dup = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(ip="192.0.2.51", hostname="mm1-fixture", macaddress="aabbccddeeff"),
    )
    assert dup["reason"] == "already_in_progress"
    hass.config_entries.flow.async_abort(form["flow_id"])
    manual = MockConfigEntry(
        domain=DOMAIN, unique_id="local_host", data={CONF_LOCAL_HOST: "mm1-fixture.local"}
    )
    manual.add_to_hass(hass)
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock()) as reload:
        assert (await discover(service()))["reason"] == "already_configured"
        assert manual.data[CONF_LOCAL_HOST] == "mm1-fixture.local"
        reload.assert_not_called()


@pytest.mark.parametrize("version", ["2.2", "2.2.1"])
async def test_status_survives_profile_error_and_recovers(hass, machine, version):
    """Both initial validation and ongoing control tolerate a broken diary."""
    machine.version = version
    machine.profile_code = 500
    async with aiohttp.ClientSession() as session:
        api = MaroLocalApiClient(
            session, machine.host, SAMPLE_LOCAL_TOKEN, ssl_context=create_ssl_context(machine.pin)
        )
        state, profiles = await api.async_test_connection()
        assert state == "sleeping" and profiles.profiles == []
        machine.profile_code = 401
        with pytest.raises(MaroLocalAuthError):
            await api.async_test_connection()
        machine.profile_code = 500

    entry = await setup_local(hass, machine)
    coord = entry.runtime_data.local_coordinator
    try:
        assert coord.last_update_success and coord.data.status == "sleeping"
        assert not coord.connection_details["profiles_available"]
        assert await coord.async_preheat() == "preheating"
        assert not coord.data.profiles_available
        machine.profile_code = 200
        coord._retry_profiles_at = 0
        await coord.async_refresh()
        assert coord.data.profiles_available and coord.data.active_profile.name == "Test"
        machine.profile_code = 500
        await coord.async_refresh_all()
        assert coord.last_update_success and not coord.data.profiles_available
        assert coord.data.active_profile is None and coord.data.profiles[0].name == "Test"
        assert await coord.async_sleep() == "sleeping"
        assert not coord.data.profiles_available
        machine.profile_code = 200
        await coord.async_refresh_all()
        assert coord.connection_details["profiles_available"]
    finally:
        await hass.config_entries.async_unload(entry.entry_id)


@STREAM
async def test_empty_diary_event_recovers_after_initial_error(hass, machine):
    machine.version = "2.2.1"
    machine.profile_code = 500
    entry = await setup_local(hass, machine)
    coord = entry.runtime_data.local_coordinator
    try:
        stream = await asyncio.wait_for(machine.streams.get(), 3)
        assert not coord.data.profiles_available
        stream.put_nowait(("status", machine.status_data()))
        stream.put_nowait(("profiles", {"active": None, "profiles": []}))
        await wait_until(coord, lambda: coord.data.profiles_available)
        assert coord._retry_profiles_at is None and not coord.data.profiles
        await coord.async_refresh()
        assert machine.calls["GET", "/api/v1/profiles"] == 1
    finally:
        await hass.config_entries.async_unload(entry.entry_id)


@STREAM
@pytest.mark.parametrize("recovery", ["status", "rollback", "unload"])
async def test_persistent_stream_refusal_repair(hass, machine, recovery):
    entry = await setup_local(hass, machine)
    machine.version = "2.2.1"
    coord = entry.runtime_data.local_coordinator
    registry = ir.async_get(hass)
    issue_id = f"live_refused_{entry.entry_id}"

    async def refuse(code):
        count = coord.live.disconnects
        machine.stream_error = code
        coord.live.retry_at = 0
        await coord.async_refresh()
        # The stream task also refreshes REST after each refusal. Let its
        # handshake finish before initiating another connection or unloading.
        task = coord.live.task
        assert task is not None
        await asyncio.wait_for(task, 5)
        assert coord.live.disconnects == count + 1

    try:
        for code in (403, 403, 408, 429, 503, 403, 403):
            await refuse(code)
            assert registry.async_get_issue(DOMAIN, issue_id) is None
        machine.status = "idle"
        await refuse(403)
        issue = registry.async_get_issue(DOMAIN, issue_id)
        assert issue and issue.translation_key == "live_refused"
        assert coord.data.status == "idle" and coord.last_update_success
        assert coord.connection_details["connection_mode"] == "polling"
        if recovery == "status":
            machine.stream_error = None
            coord.live.retry_at = 0
            await coord.async_refresh()
            stream = await asyncio.wait_for(machine.streams.get(), 3)
            assert registry.async_get_issue(DOMAIN, issue_id)
            stream.put_nowait(("status", machine.status_data()))
            await wait_until(coord, lambda: coord.live.connected)
            assert registry.async_get_issue(DOMAIN, issue_id) is None
        elif recovery == "rollback":
            machine.version = "2.2"
            await coord.async_refresh()
            assert not coord.local_api.versioned
            assert registry.async_get_issue(DOMAIN, issue_id) is None
    finally:
        await hass.config_entries.async_unload(entry.entry_id)
    assert registry.async_get_issue(DOMAIN, issue_id) is None


@STREAM
async def test_new_stream_status_keeps_connection_and_does_not_complete_brew(hass, machine):
    machine.version = "2.2.1"
    entry = await setup_local(hass, machine)
    coord = entry.runtime_data.local_coordinator
    try:
        stream = await asyncio.wait_for(machine.streams.get(), 3)
        for raw, expected in (("brewing", "brewing"), ("future_cycle", "unknown"), ("idle", "idle")):
            stream.put_nowait(("status", {"status": raw, "update": None}))
            await wait_until(coord, lambda expected=expected: coord.data.status == expected)
            assert coord.live.connected
        assert coord.data.session_brew_count == 0
        assert not any(method == "POST" for method, _ in machine.calls)
    finally:
        await hass.config_entries.async_unload(entry.entry_id)


CUP_TRAY = "number.maro_model_1_cup_tray_temperature"
PREHEAT = "sensor.maro_model_1_preheat_progress"


async def set_cup_tray(hass, value):
    await hass.services.async_call(
        "number", "set_value", {"entity_id": CUP_TRAY, "value": value}, blocking=True
    )


async def test_heater_entities_follow_firmware(hass, machine):
    """They appear with firmware 2.2.2 and never send anything to older firmware."""
    machine.version = "2.2.1"
    with patch("custom_components.maro_model_1.live.LiveUpdates.after_poll"):
        entry = await setup_local(hass, machine)
        coord = entry.runtime_data.local_coordinator
        assert coord.data.machine is None
        assert hass.states.get(CUP_TRAY) is None and hass.states.get(PREHEAT) is None

        machine.version = "2.2.2"
        await coord.async_refresh()
        await hass.async_block_till_done()
        # Asleep the machine reports no target, but accepts one for the next start.
        assert hass.states.is_state(CUP_TRAY, "unknown")
        assert hass.states.is_state(PREHEAT, "unknown")
        await set_cup_tray(hass, 50)
        assert machine.actions == [{"action": "set_cup_tray", "data": {"temperature": 50}}]
        assert hass.states.is_state(CUP_TRAY, "unknown")

        machine.status, machine.preheat = "preheating", 40
        await coord.async_refresh()
        assert hass.states.is_state(CUP_TRAY, "50.0") and hass.states.is_state(PREHEAT, "40")
        await set_cup_tray(hass, 30)
        assert hass.states.is_state(CUP_TRAY, "0.0")
        diag = await async_get_config_entry_diagnostics(hass, entry)
        assert diag["local"]["machine"]["preheat_percent"] == 40

        machine.action_code = 409
        with pytest.raises(HomeAssistantError):
            await set_cup_tray(hass, 45)
        machine.version = "2.2"
        await coord.async_refresh()
        assert hass.states.is_state(CUP_TRAY, "unavailable")
        assert hass.states.is_state(PREHEAT, "unknown")
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_cup_tray_answer_keeps_brew_tracking(hass, machine):
    """The answer to an action can be the first to show the end of a brew."""
    machine.version = "2.2.2"
    machine.status = "brewing"
    with patch("custom_components.maro_model_1.live.LiveUpdates.after_poll"):
        entry = await setup_local(hass, machine)
        coord = entry.runtime_data.local_coordinator
        coord.set_auto_sleep_minutes(1)
        machine.status = "idle"
        await set_cup_tray(hass, 40)
        assert coord.data.status == "idle" and coord.data.session_brew_count == 1
        # A manual change restarts the auto-sleep countdown.
        coord._idle_since_mono -= 61
        await set_cup_tray(hass, 45)
        assert not coord._auto_sleep_due(asyncio.get_running_loop().time())
    assert [action["action"] for action in machine.actions] == ["set_cup_tray"] * 2
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_profile_change_in_status_reads_profiles_once(hass, machine):
    machine.version = "2.2.2"
    profiles = "GET", "/api/v1/profiles"
    with patch("custom_components.maro_model_1.live.LiveUpdates.after_poll"):
        entry = await setup_local(hass, machine)
        coord = entry.runtime_data.local_coordinator
        await coord.async_refresh()
        assert machine.calls[profiles] == 1
        machine.profile = {**machine.profile, "id": "1/2/4", "name": "Touchscreen"}
        await coord.async_refresh()
        assert coord.data.active_profile.name == "Touchscreen"
        assert machine.calls[profiles] == 2
        # Answers that disagree must not cause a profile read with every poll.
        with patch.object(machine, "profiles", return_value={"active": None, "profiles": []}):
            machine.profile = {**machine.profile, "id": "1/2/5"}
            for _ in range(3):
                await coord.async_refresh()
        assert machine.calls[profiles] == 3
    assert await hass.config_entries.async_unload(entry.entry_id)


@STREAM
async def test_stream_heaters_and_undecodable_profiles(hass, machine):
    """maro-api skips an invalid event and keeps the stream, so REST has to fill the gap."""
    machine.version = "2.2.2"
    entry = await setup_local(hass, machine)
    coord = entry.runtime_data.local_coordinator
    try:
        stream = await asyncio.wait_for(machine.streams.get(), 3)
        machine.status, machine.preheat = "preheating", 60
        stream.put_nowait(("status", machine.status_data()))
        await wait_until(coord, lambda: coord.live.connected)
        await hass.async_block_till_done()
        assert hass.states.is_state(PREHEAT, "60") and hass.states.is_state(CUP_TRAY, "45.0")

        machine.profile = {**machine.profile, "id": "1/2/4", "name": "Touchscreen"}
        stream.put_nowait(("profiles", {"active": "1/2/4", "profiles": [{"id": "1/2/4"}]}))
        stream.put_nowait(("status", machine.status_data()))
        await wait_until(coord, lambda: coord.data.machine.active_profile == "1/2/4")
        assert coord.data.active_profile.name == "Test" and coord._retry_profiles_at is not None
        coord._retry_profiles_at = 0
        stream.put_nowait(("status", machine.status_data()))
        await wait_until(coord, lambda: coord.data.active_profile.name == "Touchscreen")
        assert coord.live.connected and coord.live.disconnects == 0
        assert machine.calls["GET", "/api/v1/events"] == 1
    finally:
        await hass.config_entries.async_unload(entry.entry_id)
