"""Tests for TLS 1.3 certificate pinning, TOFU flow, expiry repairs, and diagnostics."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import UTC, datetime, timedelta
import ssl
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1 import async_remove_entry
from custom_components.maro_model_1.const import (
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_SUB,
    CONF_DISPLAY_NAME,
    CONF_EMAIL,
    CONF_ID_TOKEN,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    CONF_LOCAL_MAC,
    CONF_MACHINE_IDS,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from custom_components.maro_model_1.diagnostics import async_get_config_entry_diagnostics
from custom_components.maro_model_1.local_api import (
    MaroLocalApiClient,
    MaroLocalCertificateError,
)
from custom_components.maro_model_1.tls import (
    KNOWN_MARO_CERTIFICATES,
    MARO_CERT_HOSTNAME,
    MaroCertificateError,
    async_fetch_server_certificate,
    create_ssl_context,
    is_known_certificate,
    parse_certificate_info,
    validate_certificate,
)

from .conftest import (
    SAMPLE_LOCAL_HOST,
    SAMPLE_LOCAL_PROFILES,
    SAMPLE_LOCAL_TOKEN,
    make_hybrid_config_entry_data,
    make_local_config_entry_data,
)


def _generate_test_cert(
    *,
    dns_names: list[str] | None = None,
    not_before_days: int = -1,
    valid_days: int = 365,
    cn: str = "MARO Model 1 Test API",
) -> tuple[str, str]:
    """Generate an ephemeral ECDSA leaf certificate and key PEM for TLS 1.3 testing."""
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(UTC)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "MARO Test Root CA")])
    san_names = [x509.DNSName(name) for name in (dns_names if dns_names is not None else [MARO_CERT_HOSTNAME])]
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now + timedelta(days=not_before_days))
        .not_valid_after(now + timedelta(days=valid_days))
        .add_extension(x509.SubjectAlternativeName(san_names), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_pem = cert.public_bytes(serialization.Encoding.PEM).decode("ascii")
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode("ascii")
    return cert_pem, key_pem


def test_known_certificate_parsing_and_validation() -> None:
    """Built-in MARO Firmware 2.2 leaf certificate parses cleanly and is recognized."""
    pem = KNOWN_MARO_CERTIFICATES[0]
    assert is_known_certificate(pem) is True

    info = parse_certificate_info(pem)
    assert "MARO Model 1 REST API" in info.subject
    assert "MARO Root CA" in info.issuer
    assert MARO_CERT_HOSTNAME in info.dns_names
    assert len(info.fingerprint.split(":")) == 32

    # Wrong SAN rejected
    bad_san_pem, _ = _generate_test_cert(dns_names=["example.com"])
    assert is_known_certificate(bad_san_pem) is False
    with pytest.raises(MaroCertificateError):
        validate_certificate(parse_certificate_info(bad_san_pem))

    # Expired cert rejected
    expired_pem, _ = _generate_test_cert(not_before_days=-10, valid_days=-1)
    with pytest.raises(MaroCertificateError):
        validate_certificate(parse_certificate_info(expired_pem))


@pytest.mark.usefixtures("socket_enabled")
async def test_real_tls13_pinning_fetch_and_mismatch() -> None:
    """End-to-end TLS 1.3 handshake against a real local HTTPS server with pinning & mismatch."""
    cert_pem, key_pem = _generate_test_cert()
    other_pem, _ = _generate_test_cert(cn="Different Machine")

    async def handle_status(request: web.Request) -> web.Response:
        if request.headers.get("Authorization") != f"Bearer {SAMPLE_LOCAL_TOKEN}":
            return web.Response(status=401)
        return web.json_response({"status": "preheated"})

    async def handle_profiles(request: web.Request) -> web.Response:
        return web.json_response({"active": "0/0/0", "profiles": []})

    app = web.Application()
    app.router.add_get("/api/status", handle_status)
    app.router.add_get("/api/profiles", handle_profiles)

    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    with (
        tempfile.NamedTemporaryFile("w", suffix=".pem") as cert_file,
        tempfile.NamedTemporaryFile("w", suffix=".pem") as key_file,
    ):
        cert_file.write(cert_pem)
        cert_file.flush()
        key_file.write(key_pem)
        key_file.flush()
        server_ctx.load_cert_chain(cert_file.name, key_file.name)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=server_ctx)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # type: ignore[union-attr]
    host = f"127.0.0.1:{port}"

    try:
        # 1. Fetch certificate without sending credentials
        fetched_pem = await async_fetch_server_certificate(host)
        assert ssl.PEM_cert_to_DER_cert(fetched_pem) == ssl.PEM_cert_to_DER_cert(cert_pem)
        validate_certificate(parse_certificate_info(fetched_pem))

        # 2. Pinned TLS 1.3 client succeeds with server_hostname="maro-api"
        pinned_ctx = create_ssl_context(fetched_pem)
        async with aiohttp.ClientSession() as session:
            client = MaroLocalApiClient(
                session, host, SAMPLE_LOCAL_TOKEN, ssl_context=pinned_ctx
            )
            status, profiles = await client.async_test_connection()
            assert status == "preheated"
            assert profiles.active == "0/0/0"

        # 3. Mismatched pinned certificate raises MaroLocalCertificateError
        wrong_ctx = create_ssl_context(other_pem)
        async with aiohttp.ClientSession() as session:
            bad_client = MaroLocalApiClient(
                session, host, SAMPLE_LOCAL_TOKEN, ssl_context=wrong_ctx
            )
            # Python 3.12 also reports the *server* side of the deliberately
            # aborted handshake to the loop. Preserve all unrelated failures.
            loop = asyncio.get_running_loop()
            previous = loop.get_exception_handler()
            handshake_reset = asyncio.Event()

            def on_error(loop, context):
                if (
                    context.get("message") == "Error on transport creation for incoming connection"
                    and isinstance(context.get("exception"), ConnectionResetError)
                ):
                    handshake_reset.set()
                    return
                if previous:
                    previous(loop, context)
                else:
                    loop.default_exception_handler(context)

            loop.set_exception_handler(on_error)
            try:
                with pytest.raises(MaroLocalCertificateError):
                    await bad_client.async_get_status()
                if loop.get_debug():
                    # Some event loops silently discard the rejected connection.
                    with suppress(TimeoutError):
                        await asyncio.wait_for(handshake_reset.wait(), 1)
            finally:
                loop.set_exception_handler(previous)
    finally:
        await runner.cleanup()


async def test_config_flow_tofu_trust_unknown_certificate(hass: HomeAssistant) -> None:
    """Unknown valid MARO certificate prompts TOFU confirmation with SHA-256 fingerprint."""
    custom_pem, _ = _generate_test_cert(cn="MARO Model 1 Firmware 2.3")
    custom_info = parse_certificate_info(custom_pem)

    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    local_form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )

    with patch(
        "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
        new=AsyncMock(return_value=custom_pem),
    ):
        tofu_form = await hass.config_entries.flow.async_configure(
            local_form["flow_id"],
            {
                CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST,
                CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
            },
        )
    assert tofu_form["type"] is FlowResultType.FORM
    assert tofu_form["step_id"] == "trust_certificate"
    assert tofu_form["description_placeholders"]["fingerprint"] == custom_info.fingerprint
    assert "Firmware 2.3" in tofu_form["description_placeholders"]["subject"]

    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
        patch(
            "custom_components.maro_model_1.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        created = await hass.config_entries.flow.async_configure(tofu_form["flow_id"], {})
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["data"][CONF_LOCAL_CERTIFICATE] == custom_pem


async def test_config_flow_rejects_expired_certificate(hass: HomeAssistant) -> None:
    """Expired or wrong-SAN TLS certificate shows `invalid_certificate` error."""
    expired_pem, _ = _generate_test_cert(not_before_days=-10, valid_days=-1)

    menu = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    local_form = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "local"}
    )
    with patch(
        "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
        new=AsyncMock(return_value=expired_pem),
    ):
        res = await hass.config_entries.flow.async_configure(
            local_form["flow_id"],
            {
                CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST,
                CONF_LOCAL_API_TOKEN: SAMPLE_LOCAL_TOKEN,
            },
        )
    assert res["type"] is FlowResultType.FORM
    assert res["errors"] == {"base": "invalid_certificate"}


async def test_certificate_expiry_repair_issues(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """Expiring cert creates WARNING repair; expired creates ERROR; valid creates none."""
    expiring_pem, _ = _generate_test_cert(valid_days=10)
    expired_pem, _ = _generate_test_cert(not_before_days=-5, valid_days=-1)
    valid_pem, _ = _generate_test_cert(valid_days=365)
    issue_reg = ir.async_get(hass)

    # 1. Expiring in 10 days -> WARNING, persists across unload/reload, removed on remove_entry
    entry_warn = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_warn",
        title="MARO Warn",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: expiring_pem},
    )
    entry_warn.add_to_hass(hass)
    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry_warn.entry_id)
        await hass.async_block_till_done()

    issue = issue_reg.async_get_issue(DOMAIN, f"certificate_expiring_{entry_warn.entry_id}")
    assert issue is not None
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.translation_key == "certificate_expiring"

    assert await hass.config_entries.async_unload(entry_warn.entry_id)
    assert issue_reg.async_get_issue(DOMAIN, f"certificate_expiring_{entry_warn.entry_id}") is not None
    await async_remove_entry(hass, entry_warn)
    assert issue_reg.async_get_issue(DOMAIN, f"certificate_expiring_{entry_warn.entry_id}") is None

    # 2. Expired -> ERROR
    entry_err = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_err",
        title="MARO Expired",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: expired_pem},
    )
    entry_err.add_to_hass(hass)
    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry_err.entry_id)
        await hass.async_block_till_done()

    err_issue = issue_reg.async_get_issue(DOMAIN, f"certificate_expiring_{entry_err.entry_id}")
    assert err_issue is not None
    assert err_issue.severity is ir.IssueSeverity.ERROR
    assert err_issue.translation_key == "certificate_expired"
    assert await hass.config_entries.async_unload(entry_err.entry_id)

    # 3. Long-lived valid cert -> no issue
    entry_ok = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_ok",
        title="MARO Valid",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: valid_pem},
    )
    entry_ok.add_to_hass(hass)
    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry_ok.entry_id)
        await hass.async_block_till_done()
    assert issue_reg.async_get_issue(DOMAIN, f"certificate_expiring_{entry_ok.entry_id}") is None
    assert await hass.config_entries.async_unload(entry_ok.entry_id)


async def test_runtime_certificate_mismatch_reports_offline_repair_and_recovers(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """A runtime TLS mismatch reports offline, creates a Repair issue, starts reauth once, and auto-recovers."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"local_{SAMPLE_LOCAL_HOST}",
        title="MARO Pin Test",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    issue_reg = ir.async_get(hass)
    mock_maro_local_api._state["status_error"] = MaroLocalCertificateError("cert changed")
    with patch.object(entry, "async_start_reauth") as mock_reauth:
        await entry.runtime_data.local_coordinator.async_refresh()
        await entry.runtime_data.local_coordinator.async_refresh()
        # Reauth triggered ONCE (never spammed on every poll) and coordinator keeps polling in offline state
        mock_reauth.assert_called_once_with(hass, context={"maro_tls_reauth": True})

    assert hass.states.get("sensor.maro_model_1_machine_status").state == "offline"
    assert entry.runtime_data.local_coordinator.last_update_success is True
    mismatch_issue = issue_reg.async_get_issue(DOMAIN, f"certificate_mismatch_{entry.entry_id}")
    assert mismatch_issue is not None
    assert mismatch_issue.translation_key == "certificate_mismatch"

    # When the real machine answers again, status recovers and Repair issue clears automatically
    mock_maro_local_api._state["status_error"] = None
    mock_maro_local_api._state["status"] = "idle"
    await entry.runtime_data.local_coordinator.async_refresh()
    assert hass.states.get("sensor.maro_model_1_machine_status").state == "idle"
    assert issue_reg.async_get_issue(DOMAIN, f"certificate_mismatch_{entry.entry_id}") is None

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_legacy_unpinned_entry_auto_migrates_and_repairs_when_offline(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """Legacy v2.0.x entries auto-pin known MARO certs or raise an unpinned Repair issue."""
    # 1. Reachable machine serving known MARO cert -> auto-pinned silently!
    entry_auto = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_legacy_auto",
        title="MARO Legacy Auto",
        data=make_local_config_entry_data(),
    )
    entry_auto.add_to_hass(hass)
    with (
        patch(
            "custom_components.maro_model_1.async_fetch_server_certificate",
            new=AsyncMock(return_value=KNOWN_MARO_CERTIFICATES[0]),
        ),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        assert await hass.config_entries.async_setup(entry_auto.entry_id)
        await hass.async_block_till_done()

    assert entry_auto.data[CONF_LOCAL_CERTIFICATE] == KNOWN_MARO_CERTIFICATES[0]
    issue_reg = ir.async_get(hass)
    assert issue_reg.async_get_issue(DOMAIN, f"local_tls_unpinned_{entry_auto.entry_id}") is None
    assert await hass.config_entries.async_unload(entry_auto.entry_id)

    # 2. Unreachable machine -> creates local_tls_unpinned Repair issue, cleaned up on remove
    entry_warn = MockConfigEntry(
        domain=DOMAIN,
        unique_id="local_legacy_warn",
        title="MARO Legacy Warn",
        data=make_local_config_entry_data(),
    )
    entry_warn.add_to_hass(hass)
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
        assert await hass.config_entries.async_setup(entry_warn.entry_id)
        await hass.async_block_till_done()

    unpinned_issue = issue_reg.async_get_issue(DOMAIN, f"local_tls_unpinned_{entry_warn.entry_id}")
    assert unpinned_issue is not None
    assert unpinned_issue.translation_key == "local_tls_unpinned"

    # Deleting entry even without unload clears Repair issues via async_remove_entry
    await async_remove_entry(hass, entry_warn)
    assert issue_reg.async_get_issue(DOMAIN, f"local_tls_unpinned_{entry_warn.entry_id}") is None
    assert await hass.config_entries.async_unload(entry_warn.entry_id)


async def test_reauth_certificate_changed_shows_old_and_new_fingerprints(
    hass: HomeAssistant,
) -> None:
    """When an existing pinned certificate changes, reauth shows dedicated `certificate_changed` step."""
    old_pem = KNOWN_MARO_CERTIFICATES[0]
    new_pem, _ = _generate_test_cert(cn="MARO Firmware 2.4")
    old_fp = parse_certificate_info(old_pem).fingerprint
    new_fp = parse_certificate_info(new_pem).fingerprint

    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"local_{SAMPLE_LOCAL_HOST}",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: old_pem},
    )
    entry.add_to_hass(hass)

    form = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert form["step_id"] == "local"

    with patch(
        "custom_components.maro_model_1.config_flow.async_fetch_server_certificate",
        new=AsyncMock(return_value=new_pem),
    ):
        changed_form = await hass.config_entries.flow.async_configure(
            form["flow_id"],
            {CONF_LOCAL_HOST: SAMPLE_LOCAL_HOST},  # blank token keeps existing!
        )
    assert changed_form["type"] is FlowResultType.FORM
    assert changed_form["step_id"] == "certificate_changed"
    assert changed_form["description_placeholders"]["old_fingerprint"] == old_fp
    assert changed_form["description_placeholders"]["fingerprint"] == new_fp

    with (
        patch(
            "custom_components.maro_model_1.config_flow.MaroLocalApiClient.async_test_connection",
            new=AsyncMock(return_value=("idle", SAMPLE_LOCAL_PROFILES)),
        ),
        patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)),
    ):
        res = await hass.config_entries.flow.async_configure(changed_form["flow_id"], {})
    assert res["type"] is FlowResultType.ABORT
    assert res["reason"] == "reauth_successful"
    assert entry.data[CONF_LOCAL_CERTIFICATE] == new_pem
    assert entry.data[CONF_LOCAL_API_TOKEN] == SAMPLE_LOCAL_TOKEN


async def test_diagnostics_redacts_secrets_and_exposes_safe_metadata(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Diagnostics redact tokens, passwords, email, host, MAC, display name, and shot/machine IDs."""
    data = {
        **make_hybrid_config_entry_data(),
        CONF_PASSWORD: "super-secret-password",
        CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0],
        CONF_LOCAL_MAC: "aa:bb:cc:dd:ee:ff",
    }
    entry = MockConfigEntry(domain=DOMAIN, unique_id="user-sub-001", data=data)
    entry.add_to_hass(hass)

    with (
        patch("custom_components.maro_model_1.MaroApiClient", return_value=mock_maro_api),
        patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    diag = await async_get_config_entry_diagnostics(hass, entry)

    # Secrets & personal identifiers MUST be redacted
    redacted_data = diag["entry"]["data"]
    for secret_key in (
        CONF_LOCAL_HOST,
        CONF_LOCAL_API_TOKEN,
        CONF_LOCAL_MAC,
        CONF_ACCESS_TOKEN,
        CONF_REFRESH_TOKEN,
        CONF_ID_TOKEN,
        CONF_EMAIL,
        CONF_PASSWORD,
        CONF_ACCOUNT_SUB,
        CONF_DISPLAY_NAME,
        CONF_MACHINE_IDS,
    ):
        assert redacted_data[secret_key] == "**REDACTED**"

    # Publicly resolvable shot ID MUST NOT be exposed
    assert "latest_shot_id" not in diag["cloud"]
    assert diag["cloud"]["has_latest_shot"] is True

    # Safe certificate & runtime metadata MUST be present
    assert diag["certificate"]["is_known_maro_certificate"] is True
    assert "MARO Model 1 REST API" in diag["certificate"]["subject"]
    assert diag["local"]["enabled"] is True
    assert diag["local"]["tls_pinned"] is True
    assert diag["local"]["status"] == "idle"
    assert diag["local"]["profile_count"] == 5
    assert diag["cloud"]["enabled"] is True
    assert diag["cloud"]["machine_count"] == 1
    assert diag["cloud"]["total_shots_library"] == 21

    assert await hass.config_entries.async_unload(entry.entry_id)
