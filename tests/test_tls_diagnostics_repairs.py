"""Tests for TLS 1.3 certificate pinning, TOFU flow, expiry repairs, and diagnostics."""

from __future__ import annotations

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
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maro_model_1.const import (
    CONF_ACCESS_TOKEN,
    CONF_EMAIL,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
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
            with pytest.raises(MaroLocalCertificateError):
                await bad_client.async_get_status()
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

    # 1. Expiring in 10 days -> WARNING, removed on unload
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


async def test_runtime_certificate_mismatch_triggers_reauth(
    hass: HomeAssistant, mock_maro_local_api: MagicMock
) -> None:
    """A TLS certificate mismatch during polling raises ConfigEntryAuthFailed."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"local_{SAMPLE_LOCAL_HOST}",
        data={**make_local_config_entry_data(), CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0]},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.maro_model_1.MaroLocalApiClient", return_value=mock_maro_local_api):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    mock_maro_local_api.async_get_status.side_effect = MaroLocalCertificateError("cert changed")
    await entry.runtime_data.local_coordinator.async_refresh()
    assert isinstance(entry.runtime_data.local_coordinator.last_exception, ConfigEntryAuthFailed)
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_diagnostics_redacts_secrets_and_exposes_safe_metadata(
    hass: HomeAssistant,
    mock_maro_api: MagicMock,
    mock_maro_local_api: MagicMock,
) -> None:
    """Diagnostics redact tokens, passwords, email, host, and machine IDs while keeping metadata."""
    data = {
        **make_hybrid_config_entry_data(),
        CONF_PASSWORD: "super-secret-password",
        CONF_LOCAL_CERTIFICATE: KNOWN_MARO_CERTIFICATES[0],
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

    # Secrets MUST be redacted
    redacted_data = diag["entry"]["data"]
    for secret_key in (
        CONF_LOCAL_HOST,
        CONF_LOCAL_API_TOKEN,
        CONF_ACCESS_TOKEN,
        CONF_REFRESH_TOKEN,
        CONF_EMAIL,
        CONF_PASSWORD,
    ):
        assert redacted_data[secret_key] == "**REDACTED**"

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
