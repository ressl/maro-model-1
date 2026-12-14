"""Comprehensive tests for MARO Model 1 v2.2.0 bugfixes and new features."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.components.repairs import DOMAIN as REPAIRS_DOMAIN
from homeassistant.components.sensor import SensorStateClass
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_REAUTH
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml import load_yaml
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.maro_model_1.analytics import compute_typical_first_shot_time
from custom_components.maro_model_1.api import MaroApiError
from custom_components.maro_model_1.config_flow import DhcpServiceInfo
from custom_components.maro_model_1.const import (
    CONF_ACCESS_TOKEN,
    CONF_LOCAL_ADAPTIVE_POLLING,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    CONF_LOCAL_MAC,
    CONF_LOCAL_SCAN_INTERVAL,
    CONF_LOCAL_VERIFY_SSL,
    CONF_MACHINE_IDS,
    DOMAIN,
    LOCAL_FAST_SCAN_INTERVAL,
    LOCAL_IDLE_SCAN_INTERVAL,
)
from custom_components.maro_model_1.local_api import (
    MaroLocalAuthError,
    MaroLocalCertificateError,
)
from custom_components.maro_model_1.tls import KNOWN_MARO_CERTIFICATES, parse_certificate_info

from .conftest import (
    SAMPLE_MACHINE_ID,
    make_config_entry_data,
    make_hybrid_config_entry_data,
    make_local_config_entry_data,
)


def _gen_cert(
    *,
    cn: str = "maro-api",
    not_before_days: int = -1,
    valid_days: int = 365,
) -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = dt_util.utcnow()
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now + timedelta(days=not_before_days))
        .not_valid_after(now + timedelta(days=valid_days))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("maro-api")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode("ascii")


# ---------------------------------------------------------------------------
# Fix #1: OAuth token refresh (data-only update) MUST NOT reload config entry
# ---------------------------------------------------------------------------


async def test_data_only_update_does_not_reload_while_options_update_does(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Persisting refreshed OAuth tokens in entry.data must not trigger a full reload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="hybrid_no_reload",
        title="MARO Hybrid",
        data={
            **make_hybrid_config_entry_data(),
            CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0],
        },
        options={CONF_LOCAL_SCAN_INTERVAL: 10, CONF_LOCAL_ADAPTIVE_POLLING: True},
    )
    entry.add_to_hass(hass)

    with (
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        with patch.object(hass.config_entries, "async_reload", new=AsyncMock()) as mock_reload:
            # Simulating OAuth token refresh persisting into entry.data only
            hass.config_entries.async_update_entry(
                entry,
                data={**entry.data, CONF_ACCESS_TOKEN: "fresh-access-token-xyz"},
            )
            await hass.async_block_till_done()
            mock_reload.assert_not_called()

            # Changing options MUST trigger reload
            hass.config_entries.async_update_entry(
                entry,
                options={CONF_LOCAL_SCAN_INTERVAL: 15, CONF_LOCAL_ADAPTIVE_POLLING: False},
            )
            await hass.async_block_till_done()
            mock_reload.assert_awaited_once_with(entry.entry_id)

    assert await hass.config_entries.async_unload(entry.entry_id)


# ---------------------------------------------------------------------------
# Fix #2: Named @callback timers (midnight rollover & daily cert check)
# ---------------------------------------------------------------------------


async def test_callback_timers_run_on_event_loop_without_error(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Midnight rollover and daily cert-expiry timer callbacks execute safely on the event loop."""
    expiring_pem = _gen_cert(valid_days=5)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="hybrid_timers",
        title="MARO Timers",
        data={
            **make_hybrid_config_entry_data(),
            CONF_LOCAL_CERTIFICATE: expiring_pem,
        },
    )
    entry.add_to_hass(hass)

    with (
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        issue_reg = ir.async_get(hass)
        issue_id = f"certificate_expiring_{entry.entry_id}"
        assert issue_reg.async_get_issue(DOMAIN, issue_id) is not None

        # Delete issue manually, then advance time by 24h + 5s to fire daily cert check
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        assert issue_reg.async_get_issue(DOMAIN, issue_id) is None

        with patch.object(entry.runtime_data, "async_update_listeners") as mock_notify:
            future = dt_util.utcnow() + timedelta(days=1, seconds=10)
            async_fire_time_changed(hass, future)
            await hass.async_block_till_done()
            # Daily cert check recreated the expiry Repair issue cleanly on the event loop
            assert issue_reg.async_get_issue(DOMAIN, issue_id) is not None

            # Trigger 00:00:05 local midnight rollover
            local_now = dt_util.now()
            next_midnight = (local_now + timedelta(days=2)).replace(
                hour=0, minute=0, second=5, microsecond=0
            )
            async_fire_time_changed(hass, next_midnight)
            await hass.async_block_till_done()
            assert mock_notify.call_count >= 1

    assert await hass.config_entries.async_unload(entry.entry_id)


# ---------------------------------------------------------------------------
# Fix #3: Hybrid startup during Cloud outage keeps single machine device
# ---------------------------------------------------------------------------


async def test_hybrid_startup_during_cloud_outage_creates_machine_entities_and_single_device(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """When Cloud is unreachable at Hybrid startup, cached machine_ids avoid duplicate devices."""
    mock_maro_api.async_get_stats.side_effect = MaroApiError("Cloud 503")
    mock_maro_api.async_get_shots_list.side_effect = MaroApiError("Cloud 503")
    mock_maro_api.async_get_shot_stats.side_effect = MaroApiError("Cloud 503")

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="hybrid_outage",
        title="MARO Hybrid Outage",
        data={
            **make_hybrid_config_entry_data(),
            CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0],
            CONF_MACHINE_IDS: [SAMPLE_MACHINE_ID],
        },
    )
    entry.add_to_hass(hass)

    with (
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # Local entities are live AND per-machine entities exist (bound to cached machine_id)
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "idle"
    assert hass.states.get("sensor.maro_model_1_total_shots") is not None
    assert hass.states.get("binary_sensor.maro_model_1_backflush_due") is not None
    assert hass.states.get("update.maro_model_1_firmware") is not None

    # Only ONE device exists (the machine_id device — NO duplicate local_<entry_id> device!)
    dev_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
    assert len(devices) == 1
    assert (DOMAIN, SAMPLE_MACHINE_ID) in devices[0].identifiers
    assert (DOMAIN, f"local_{entry.entry_id}") not in devices[0].identifiers

    # Optional machine sensors aren't created yet during outage, but appear dynamically on cloud recovery!
    assert hass.states.get("sensor.maro_model_1_water_used_since_descale") is None
    mock_maro_api.async_get_stats.side_effect = None
    mock_maro_api.async_get_shots_list.side_effect = None
    mock_maro_api.async_get_shot_stats.side_effect = None
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.maro_model_1_water_used_since_descale") is not None

    assert await hass.config_entries.async_unload(entry.entry_id)


# ---------------------------------------------------------------------------
# Fix #4: Legacy unpinned entries retry auto-pinning before sending token
# ---------------------------------------------------------------------------


async def test_legacy_unpinned_retries_pinning_on_reconnect_and_blocks_unknown_cert(
    hass: HomeAssistant,
    mock_maro_local_api: MagicMock,
) -> None:
    """Legacy v2.0.x entries never send Bearer token over unverified TLS; auto-pin on reconnect."""
    unknown_pem = _gen_cert(cn="Untrusted Proxy")
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="legacy_reconnect_test",
        title="MARO Legacy",
        data=make_local_config_entry_data(),  # No CONF_LOCAL_CERTIFICATE
    )
    entry.add_to_hass(hass)

    # 1. Machine offline at startup -> starts offline, NO token sent, fixable Repair created
    with (
        patch(
            "custom_components.maro_model_1.async_fetch_server_certificate",
            new=AsyncMock(side_effect=TimeoutError("offline")),
        ),
        patch(
            "custom_components.maro_model_1.coordinator.async_fetch_server_certificate",
            new=AsyncMock(side_effect=TimeoutError("offline")),
        ),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert hass.states.get("sensor.maro_model_1_machine_status").state == "offline"
    mock_maro_local_api.async_get_status.assert_not_called()

    # 2. Untrusted endpoint answers -> still refuses to send token on poll AND on preheat!
    with (
        patch(
            "custom_components.maro_model_1.coordinator.async_fetch_server_certificate",
            new=AsyncMock(return_value=unknown_pem),
        ),
        patch.object(entry, "async_start_reauth") as mock_reauth,
    ):
        await entry.runtime_data.local_coordinator.async_refresh()
        mock_maro_local_api.async_get_status.assert_not_called()
        mock_reauth.assert_called_once_with(hass, context={"maro_tls_reauth": True})

        with pytest.raises(MaroLocalCertificateError):
            await entry.runtime_data.local_coordinator.async_preheat()
        mock_maro_local_api.async_send_action.assert_not_called()

    # 3. Genuine MARO Firmware 2.2 cert answers -> auto-pins in-place, clears Repair, resumes polling!
    with patch(
        "custom_components.maro_model_1.coordinator.async_fetch_server_certificate",
        new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
    ):
        await entry.runtime_data.local_coordinator.async_refresh()

    assert entry.data[CONF_LOCAL_CERTIFICATE] == KNOWN_MARO_CERTIFICATES[0]
    assert entry.data[CONF_LOCAL_VERIFY_SSL] is True
    mock_maro_local_api.set_ssl_context.assert_called_once()
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "idle"
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, f"local_tls_unpinned_{entry.entry_id}") is None
    )

    assert await hass.config_entries.async_unload(entry.entry_id)


# ---------------------------------------------------------------------------
# Fix #5: Expired pin creates certificate_expired & recovery aborts reauth
# ---------------------------------------------------------------------------


async def test_expired_pin_surfaces_certificate_expired_and_recovery_aborts_reauth(
    hass: HomeAssistant,
    mock_maro_local_api: MagicMock,
) -> None:
    """Expired pinned cert must not trigger mismatch/reauth loop; valid recovery aborts reauth."""
    expired_pem = _gen_cert(not_before_days=-10, valid_days=-1)
    entry_exp = MockConfigEntry(
        domain=DOMAIN,
        unique_id="expired_pin_test",
        title="MARO Expired Pin",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: expired_pem},
    )
    entry_exp.add_to_hass(hass)

    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry_exp.entry_id)
        await hass.async_block_till_done()

    issue_reg = ir.async_get(hass)
    mock_maro_local_api._state["status_error"] = MaroLocalCertificateError("certificate has expired")
    with patch.object(entry_exp, "async_start_reauth") as mock_reauth:
        await entry_exp.runtime_data.local_coordinator.async_refresh()
        mock_reauth.assert_not_called()

    assert issue_reg.async_get_issue(DOMAIN, f"certificate_mismatch_{entry_exp.entry_id}") is None
    exp_issue = issue_reg.async_get_issue(DOMAIN, f"certificate_expiring_{entry_exp.entry_id}")
    assert exp_issue is not None
    assert exp_issue.translation_key == "certificate_expired"
    assert await hass.config_entries.async_unload(entry_exp.entry_id)

    # Valid pin mismatch -> starts real reauth flow -> recovery aborts open reauth flow!
    mock_maro_local_api._state["status_error"] = None
    entry_valid = MockConfigEntry(
        domain=DOMAIN,
        unique_id="valid_pin_reauth_abort",
        title="MARO Valid Pin",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]},
    )
    entry_valid.add_to_hass(hass)
    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry_valid.entry_id)
        await hass.async_block_till_done()

    mock_maro_local_api._state["status_error"] = MaroLocalCertificateError("wrong cert")
    await entry_valid.runtime_data.local_coordinator.async_refresh()
    await hass.async_block_till_done()

    open_reauths = [
        f
        for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if f.get("context", {}).get("source") == SOURCE_REAUTH
        and f.get("context", {}).get("entry_id") == entry_valid.entry_id
    ]
    assert len(open_reauths) == 1

    # Machine answers with matching pinned cert again -> open reauth flow is aborted automatically
    mock_maro_local_api._state["status_error"] = None
    await entry_valid.runtime_data.local_coordinator.async_refresh()
    await hass.async_block_till_done()
    open_reauths_after = [
        f
        for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if f.get("context", {}).get("source") == SOURCE_REAUTH
        and f.get("context", {}).get("entry_id") == entry_valid.entry_id
    ]
    assert open_reauths_after == []
    assert await hass.config_entries.async_unload(entry_valid.entry_id)


# ---------------------------------------------------------------------------
# Fix #6 & LOW fixes: TOTAL_INCREASING today sensors, multi-machine MAC, DHCP DNS
# ---------------------------------------------------------------------------


async def test_today_sensors_total_increasing_and_multi_machine_no_shared_mac(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
) -> None:
    """Today counters use TOTAL_INCREASING; multi-machine accounts don't duplicate one MAC."""
    mock_maro_api.async_get_stats.return_value = [
        {"machineId": "11111111", "version": "2.2.0", "shots_since_reset": 10},
        {"machineId": "22222222", "version": "2.2.0", "shots_since_reset": 20},
    ]
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="multi_machine_mac",
        title="MARO Multi",
        data={
            **make_config_entry_data(),
            CONF_MACHINE_IDS: ["11111111", "22222222"],
            CONF_LOCAL_MAC: "aa:bb:cc:dd:ee:ff",
        },
    )
    entry.add_to_hass(hass)

    with patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    all_sensors = {s.entity_id: s for s in hass.states.async_all("sensor")}
    for suffix in ("_shots_today", "_coffee_used_today", "_espresso_yield_today"):
        matched = [s for eid, s in all_sensors.items() if eid.endswith(suffix)]
        assert len(matched) == 1, f"Expected 1 sensor ending with {suffix}, got {matched}"
        assert matched[0].attributes.get("state_class") == SensorStateClass.TOTAL_INCREASING

    # None of the devices in a multi-machine account should receive the single CONF_LOCAL_MAC
    dev_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
    assert len(devices) >= 2
    for dev in devices:
        assert not dev.connections

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_dhcp_preserves_dns_hostname_and_updates_ip_with_port(
    hass: HomeAssistant, monkeypatch,
) -> None:
    """DHCP discovery must not overwrite DNS hostnames, while updating IP literals preserving ports."""
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", lambda entry_id: None)
    # 1. Entry configured with DNS hostname -> DHCP IP update keeps hostname intact
    dns_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_dns_host",
        title="MARO DNS",
        data={
            **make_local_config_entry_data(),
            CONF_LOCAL_HOST: "mm1.iot.lan:8443",
            CONF_LOCAL_MAC: "11:22:33:44:55:66",
        },
    )
    dns_entry.add_to_hass(hass)

    res_dns = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip="192.168.1.99",
            hostname="mm1-kitchen",
            macaddress="112233445566",
        ),
    )
    assert res_dns["type"] is FlowResultType.ABORT
    assert res_dns["reason"] == "already_configured"
    assert dns_entry.data[CONF_LOCAL_HOST] == "mm1.iot.lan:8443"

    # 2. Entry configured with IPv4 literal + custom port -> DHCP IPv4 update preserves port
    ip_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_ipv4_port",
        title="MARO IPv4",
        data={
            **make_local_config_entry_data(),
            CONF_LOCAL_HOST: "192.168.1.50:8443",
            CONF_LOCAL_MAC: "aa:bb:cc:dd:ee:01",
        },
    )
    ip_entry.add_to_hass(hass)

    res_ip = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip="192.168.1.77",
            hostname="mm1-bar",
            macaddress="aabbccddee01",
        ),
    )
    assert res_ip["type"] is FlowResultType.ABORT
    assert res_ip["reason"] == "already_configured"
    assert ip_entry.data[CONF_LOCAL_HOST] == "192.168.1.77:8443"

    # 3. Entry configured with explicit IPv6 literal -> DHCP IPv4 must NOT clobber it
    ipv6_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_ipv6_preserve",
        title="MARO IPv6",
        data={
            **make_local_config_entry_data(),
            CONF_LOCAL_HOST: "[2001:db8::1]:8443",
            CONF_LOCAL_MAC: "aa:bb:cc:dd:ee:02",
        },
    )
    ipv6_entry.add_to_hass(hass)
    res_v6 = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_DHCP},
        data=DhcpServiceInfo(
            ip="192.168.1.88",
            hostname="mm1-v6",
            macaddress="aabbccddee02",
        ),
    )
    assert res_v6["type"] is FlowResultType.ABORT
    assert ipv6_entry.data[CONF_LOCAL_HOST] == "[2001:db8::1]:8443"


# ---------------------------------------------------------------------------
# Feature 1 & 2: Local Brew Events, Duration, Shot Counter & Adaptive Polling
# ---------------------------------------------------------------------------


async def test_local_brew_telemetry_event_entity_and_adaptive_polling(
    hass: HomeAssistant,
    mock_maro_local_api: MagicMock,
) -> None:
    """Verify brew_started/brew_completed events, duration, local shot counter & adaptive intervals."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_brew_adaptive",
        title="MARO Adaptive",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]},
        options={CONF_LOCAL_SCAN_INTERVAL: 10, CONF_LOCAL_ADAPTIVE_POLLING: True},
    )
    entry.add_to_hass(hass)

    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    local_coord = entry.runtime_data.local_coordinator
    assert local_coord is not None
    # idle -> base interval (10s)
    assert local_coord.update_interval == timedelta(seconds=10)
    assert hass.states.get("sensor.maro_model_1_local_shots_total").state == "0"

    # Transition idle -> brewing: adaptive interval drops to 2s and brew_started fires
    mock_maro_local_api._state["status"] = "brewing"
    await local_coord.async_refresh()
    await hass.async_block_till_done()

    assert local_coord.update_interval == timedelta(seconds=LOCAL_FAST_SCAN_INTERVAL)
    ev = hass.states.get("event.maro_model_1_brew")
    assert ev is not None
    assert ev.attributes.get("event_type") == "brew_started"
    assert ev.attributes.get("profile") == "Espresso"
    assert ev.attributes.get("coffee") == "Startup Sip"

    # Simulate 28.4 seconds of brewing
    local_coord._brew_started_mono -= 28.4
    mock_maro_local_api._state["status"] = "idle"
    await local_coord.async_refresh()
    await hass.async_block_till_done()

    assert local_coord.update_interval == timedelta(seconds=10)
    ev_done = hass.states.get("event.maro_model_1_brew")
    assert ev_done.attributes.get("event_type") == "brew_completed"
    assert ev_done.attributes.get("duration_s") >= 28.0
    dur_state = hass.states.get("sensor.maro_model_1_last_brew_duration")
    assert dur_state is not None
    assert float(dur_state.state) >= 28.0
    assert hass.states.get("sensor.maro_model_1_local_shots_total").state == "1"

    # Brewing aborted by panic must NOT increment shot counter
    mock_maro_local_api._state["status"] = "brewing"
    await local_coord.async_refresh()
    mock_maro_local_api._state["status"] = "panic"
    await local_coord.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.maro_model_1_local_shots_total").state == "1"

    # Sleeping -> adaptive interval relaxes to 60s
    mock_maro_local_api._state["status"] = "sleeping"
    await local_coord.async_refresh()
    assert local_coord.update_interval == timedelta(seconds=LOCAL_IDLE_SCAN_INTERVAL)

    assert await hass.config_entries.async_unload(entry.entry_id)

    # Disabling adaptive polling locks update_interval to base interval on all statuses
    entry_fixed = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_fixed_poll",
        title="MARO Fixed Poll",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]},
        options={CONF_LOCAL_SCAN_INTERVAL: 12, CONF_LOCAL_ADAPTIVE_POLLING: False},
    )
    entry_fixed.add_to_hass(hass)
    mock_maro_local_api._state["status"] = "brewing"
    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry_fixed.entry_id)
        await hass.async_block_till_done()
    assert entry_fixed.runtime_data.local_coordinator.update_interval == timedelta(seconds=12)
    assert await hass.config_entries.async_unload(entry_fixed.entry_id)


# ---------------------------------------------------------------------------
# Feature 3: Auto-Sleep, Typical First Shot & Smart Morning Preheat Blueprint
# ---------------------------------------------------------------------------


async def test_local_auto_sleep_number_triggers_sleep_after_idle_timeout(
    hass: HomeAssistant,
    mock_maro_local_api: MagicMock,
) -> None:
    """Setting auto_sleep_minutes puts an idle/preheated machine to sleep after timeout."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_auto_sleep",
        title="MARO AutoSleep",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]},
    )
    entry.add_to_hass(hass)

    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    local_coord = entry.runtime_data.local_coordinator
    assert hass.states.get("number.maro_model_1_auto_sleep_minutes").state == "0.0"

    # Pretend machine has been idle for 40 min already, THEN enable 15 min auto-sleep:
    # enabling must reset the countdown to start from NOW (not sleep immediately!)
    local_coord._idle_since_mono -= 40 * 60
    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": "number.maro_model_1_auto_sleep_minutes", "value": 15},
        blocking=True,
    )
    assert hass.states.get("number.maro_model_1_auto_sleep_minutes").state == "15.0"
    await local_coord.async_refresh()
    mock_maro_local_api.async_sleep.assert_not_called()

    # Now advance idle timer past 15 minutes -> next poll triggers local auto-sleep!
    local_coord._idle_since_mono -= 16 * 60
    await local_coord.async_refresh()
    await hass.async_block_till_done()
    mock_maro_local_api.async_sleep.assert_awaited_once()
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "sleeping"

    assert await hass.config_entries.async_unload(entry.entry_id)


def test_compute_typical_first_shot_time_and_blueprints_valid() -> None:
    """Unit test median morning first-shot calculation and validate all 4 HA blueprints."""
    # < 2 days -> None
    assert compute_typical_first_shot_time([]) is None
    tz = dt_util.get_default_time_zone()
    one_day = [{"timestamp": datetime(2026, 5, 1, 7, 30, tzinfo=tz).isoformat()}]
    assert compute_typical_first_shot_time(one_day) is None

    # 3 morning days (07:10, 07:30, 07:50 UTC+2 = 05:10, 05:30, 05:50 UTC) + afternoon shots ignored
    from zoneinfo import ZoneInfo

    berlin = ZoneInfo("Europe/Berlin")
    shots: list[dict[str, Any]] = [
        {"date": "2026-05-01T05:10:00Z"},
        {"date": "2026-05-01T12:15:00Z"},
        {"date": "2026-05-02T05:30:00Z"},
        {"date": "2026-05-02T07:45:00Z"},
        {"date": "2026-05-03T05:50:00Z"},
    ]
    res = compute_typical_first_shot_time(shots, preheat_lead_minutes=15, local_tz=berlin)
    assert res is not None
    assert res["typical_time"] == "07:30"
    assert res["suggested_preheat_time"] == "07:15"
    assert res["sample_days"] == 3
    assert res["earliest"] == "07:10"
    assert res["latest"] == "07:50"

    # Validate all 4 automation blueprints against Home Assistant's Blueprint schema
    bp_dir = Path("blueprints/automation/maro_model_1")
    yamls = sorted(bp_dir.glob("*.yaml"))
    assert len(yamls) == 4
    for bp_path in yamls:
        raw = load_yaml(str(bp_path))
        bp = Blueprint(
            raw,
            expected_domain="automation",
            path=str(bp_path),
            schema=AUTOMATION_BLUEPRINT_SCHEMA,
        )
        bp.validate()
        if bp_path.name == "smart_morning_preheat.yaml":
            inputs = BlueprintInputs(
                bp,
                {
                    "use_blueprint": {
                        "path": "maro_model_1/smart_morning_preheat.yaml",
                        "input": {
                            "machine_status_entity": "sensor.maro_model_1_machine_status",
                            "preheat_button": "button.maro_model_1_preheat",
                        },
                    }
                },
            )
            inputs.validate()
            assert "actions" in inputs.async_substitute()


# ---------------------------------------------------------------------------
# Feature 4: Fixable Repairs with Inline TOFU (`repairs.py`)
# ---------------------------------------------------------------------------


async def test_fixable_repair_flow_inline_tofu_pinning_and_error_paths(
    hass: HomeAssistant,
    mock_maro_local_api: MagicMock,
) -> None:
    """Fixable Repairs flow inspects live cert, never pins blindly on retry, pins on confirm, and cleans up."""
    assert await async_setup_component(hass, REPAIRS_DOMAIN, {})
    new_pem = _gen_cert(cn="MARO Firmware 2.5")
    new_fp = parse_certificate_info(new_pem).fingerprint

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="repair_tofu_entry",
        title="MARO Repair Test",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]},
    )
    entry.add_to_hass(hass)

    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # Trigger runtime mismatch -> creates fixable certificate_mismatch Repair + reauth flow
    mock_maro_local_api._state["status_error"] = MaroLocalCertificateError("rotated")
    await entry.runtime_data.local_coordinator.async_refresh()
    await hass.async_block_till_done()

    issue_id = f"certificate_mismatch_{entry.entry_id}"
    issue_reg = ir.async_get(hass)
    issue = issue_reg.async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.is_fixable is True

    flow_mgr = hass.data[REPAIRS_DOMAIN]["flow_manager"]

    # 1. Start repair flow while machine is temporarily offline -> shows cannot_connect
    with patch(
        "custom_components.maro_model_1.repairs.async_fetch_server_certificate",
        new=AsyncMock(side_effect=TimeoutError("offline")),
    ):
        step1 = await flow_mgr.async_init(DOMAIN, data={"issue_id": issue_id})
    assert step1["type"] is FlowResultType.FORM
    assert step1["step_id"] == "confirm"
    assert step1["errors"] == {"base": "cannot_connect"}

    # 2. Machine comes online and user clicks Submit -> MUST show fetched fingerprint FIRST (not pin blindly!)
    with patch(
        "custom_components.maro_model_1.repairs.async_fetch_server_certificate",
        new=AsyncMock(return_value=new_pem),
    ):
        step2 = await flow_mgr.async_configure(step1["flow_id"], {})
    assert step2["type"] is FlowResultType.FORM
    assert step2["errors"] == {}
    assert step2["description_placeholders"]["fingerprint"] == new_fp
    assert entry.data[CONF_LOCAL_CERTIFICATE] == KNOWN_MARO_CERTIFICATES[0]  # Not pinned yet!

    # 3. If token is rejected during verification -> shows invalid_token and keeps old pin
    bad_client = MagicMock()
    bad_client.async_test_connection = AsyncMock(side_effect=MaroLocalAuthError("401"))
    with patch("custom_components.maro_model_1.repairs.MaroLocalApiClient", return_value=bad_client):
        step3 = await flow_mgr.async_configure(step2["flow_id"], {})
    assert step3["type"] is FlowResultType.FORM
    assert step3["errors"] == {"base": "invalid_token"}
    assert entry.data[CONF_LOCAL_CERTIFICATE] == KNOWN_MARO_CERTIFICATES[0]

    # 4. Valid verification -> pins new cert, deletes Repair, aborts stale reauth, reloads entry!
    good_client = MagicMock()
    good_client.async_test_connection = AsyncMock(return_value="idle")
    mock_maro_local_api._state["status_error"] = None
    with (
        patch("custom_components.maro_model_1.repairs.MaroLocalApiClient", return_value=good_client),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        done = await flow_mgr.async_configure(step3["flow_id"], {})
        await hass.async_block_till_done()

    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_LOCAL_CERTIFICATE] == new_pem
    assert entry.data[CONF_LOCAL_VERIFY_SSL] is True
    assert issue_reg.async_get_issue(DOMAIN, issue_id) is None
    assert [
        f
        for f in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if f.get("context", {}).get("source") == SOURCE_REAUTH
    ] == []

    # 5. Missing entry aborts cleanly with entry_not_found and deletes orphan issue
    orphan_id = "local_tls_unpinned_does_not_exist"
    ir.async_create_issue(
        hass,
        DOMAIN,
        orphan_id,
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="local_tls_unpinned",
        translation_placeholders={"name": "Orphan"},
        data={"entry_id": "does_not_exist"},
    )
    aborted = await flow_mgr.async_init(DOMAIN, data={"issue_id": orphan_id})
    assert aborted["type"] is FlowResultType.ABORT
    assert aborted["reason"] == "entry_not_found"
    assert issue_reg.async_get_issue(DOMAIN, orphan_id) is None

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_typical_first_shot_cloud_sensor_exposes_state_and_attributes(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
) -> None:
    """Cloud coordinator populates typical_first_shot sensor with median time and suggested preheat."""
    tz = dt_util.get_default_time_zone()
    mock_maro_api.async_get_shots_list.return_value = {
        "totalCount": 3,
        "shots": [
            {"shotId": "s1", "date": datetime(2026, 5, 1, 7, 15, tzinfo=tz).isoformat()},
            {"shotId": "s2", "date": datetime(2026, 5, 2, 7, 30, tzinfo=tz).isoformat()},
            {"shotId": "s3", "date": datetime(2026, 5, 3, 7, 45, tzinfo=tz).isoformat()},
        ],
    }
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="cloud_typical_first_shot",
        title="MARO Cloud Typical",
        data=make_config_entry_data(),
    )
    entry.add_to_hass(hass)

    with patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    st = hass.states.get("sensor.maro_model_1_typical_first_shot")
    assert st is not None
    assert st.state == "07:30"
    assert st.attributes.get("suggested_preheat_time") == "07:15"
    assert st.attributes.get("sample_days") == 3

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_stale_mismatch_cleared_on_first_verified_poll_and_on_disconnect_local(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Stale certificate_mismatch Repair clears on first verified poll after reload and when local API is disconnected."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="stale_repair_cleanup",
        title="MARO Cleanup",
        data={
            **make_hybrid_config_entry_data(),
            CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0],
        },
    )
    entry.add_to_hass(hass)

    # Pre-create a stale certificate_mismatch Repair (as if left over across a reload after Reconfigure)
    issue_reg = ir.async_get(hass)
    mismatch_id = f"certificate_mismatch_{entry.entry_id}"
    ir.async_create_issue(
        hass,
        DOMAIN,
        mismatch_id,
        is_fixable=True,
        severity=ir.IssueSeverity.ERROR,
        translation_key="certificate_mismatch",
        translation_placeholders={"name": entry.title, "host": "172.23.10.157"},
        data={"entry_id": entry.entry_id},
    )

    with (
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    # First verified poll automatically clears stale mismatch Repair
    assert issue_reg.async_get_issue(DOMAIN, mismatch_id) is None
    assert await hass.config_entries.async_unload(entry.entry_id)

    # Disconnecting local API clears any remaining local TLS Repair issues on next setup
    ir.async_create_issue(
        hass,
        DOMAIN,
        mismatch_id,
        is_fixable=True,
        severity=ir.IssueSeverity.ERROR,
        translation_key="certificate_mismatch",
        translation_placeholders={"name": entry.title, "host": "172.23.10.157"},
        data={"entry_id": entry.entry_id},
    )
    cloud_only_data = {
        k: v
        for k, v in entry.data.items()
        if not k.startswith("local_")
    }
    hass.config_entries.async_update_entry(entry, data=cloud_only_data)
    with patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert issue_reg.async_get_issue(DOMAIN, mismatch_id) is None
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_local_api_client_refuses_unverified_tls_request() -> None:
    """Defense-in-depth: MaroLocalApiClient._request refuses unverified TLS with no ssl_context."""
    import aiohttp

    from custom_components.maro_model_1.local_api import MaroLocalApiClient

    async with aiohttp.ClientSession() as session:
        client = MaroLocalApiClient(
            session,
            "172.23.10.157",
            "secret-token",
            verify_ssl=False,
            ssl_context=None,
        )
        with pytest.raises(MaroLocalCertificateError):
            await client.async_get_status()
