"""TLS 1.3 certificate pinning and Trust-On-First-Use (TOFU) helpers for MARO Model 1.

MARO Model 1 (Firmware 2.2+) serves its local HTTPS REST API over TLS 1.3 using a
leaf certificate issued by an internal `MARO Root CA` without sending the root CA
certificate in the TLS handshake. The leaf certificate carries `DNS:maro-api` in
its Subject Alternative Names.

Rather than disabling certificate verification, this module:
- Pins the known Firmware 2.2 MARO leaf certificate automatically.
- Supports Trust-On-First-Use (TOFU) verification for new or rotated certificates
  without transmitting any credentials during the certificate fetch.
- Builds a strict TLS 1.3 SSLContext (`VERIFY_X509_PARTIAL_CHAIN | VERIFY_X509_STRICT`)
  verifying the peer against the pinned certificate and `server_hostname="maro-api"`.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
import ssl
from typing import Any
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from .const import LOCAL_REQUEST_TIMEOUT_SECONDS

MARO_CERT_HOSTNAME = "maro-api"

# Fleet-wide leaf certificate shipped on MARO Model 1 Firmware 2.2.x (verified across
# multiple independent Firmware 2.2 units). Pinning it eliminates unverified SSL and
# rejects non-MARO proxies/endpoints on the LAN; because MARO ships a shared certificate
# across Firmware 2.2 devices, pinning does not isolate individual units from one another.
# Subject: CN=MARO Model 1 REST API | Issuer: CN=MARO Root CA | SAN: DNS:maro-api
KNOWN_MARO_CERTIFICATES: tuple[str, ...] = (
    """-----BEGIN CERTIFICATE-----
MIICFTCCAZugAwIBAgIUbf8cR8YNnmvXJguSvVk1IGrU1EswCgYIKoZIzj0EAwMw
FzEVMBMGA1UEAwwMTUFSTyBSb290IENBMCAXDTI2MTIwNDE4NTQyOVoYDzIxMjYx
MTEwMTg1NDI5WjAgMR4wHAYDVQQDDBVNQVJPIE1vZGVsIDEgUkVTVCBBUEkwdjAQ
BgcqhkjOPQIBBgUrgQQAIgNiAAR2ZyUdwcci6LqE1WFhTuBanPl2T0lYq+dXd3jG
QjMlzgnf0/X2obOIWZ4IRw0+zZUkvtgTwLJ3sR0oKGkuzNC/8Bs3mm8HvKcc+vbj
NeFFdG51Y1NSi10LQ/TMeI28Vh2jgZwwgZkwJAYDVR0RBB0wG4IIbWFyby1hcGmC
CWxvY2FsaG9zdIcEfwAAATAMBgNVHRMBAf8EAjAAMA4GA1UdDwEB/wQEAwIHgDAT
BgNVHSUEDDAKBggrBgEFBQcDATAdBgNVHQ4EFgQUuKSnQRDun3Y0iUfFTRH0D1MG
sK4wHwYDVR0jBBgwFoAU4jvVXYGWUjgoJnpbTUfXQ8DXogswCgYIKoZIzj0EAwMD
aAAwZQIxAJHYfeptAjgrj11dq+1oktoSCe1q1oquv+Vp7si6rgYoIHKmRX+1mIH8
ByKZDAq8PQIwRlfz++b1otaZwx4iQYZF/ACdXJTnNP4ZxkzZ1291r0V9iYuokrTq
u86JQpz6kl1u
-----END CERTIFICATE-----
""",
)


class MaroCertificateError(Exception):
    """Raised when a MARO Model 1 TLS certificate is invalid, expired, or unusable."""


@dataclass(frozen=True, slots=True)
class CertificateInfo:
    """Human-readable metadata extracted from an X.509 PEM certificate."""

    subject: str
    issuer: str
    not_before: datetime
    not_after: datetime
    fingerprint: str
    dns_names: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize certificate metadata safely for diagnostics."""
        return {
            "subject": self.subject,
            "issuer": self.issuer,
            "not_before": self.not_before.isoformat(),
            "not_after": self.not_after.isoformat(),
            "fingerprint_sha256": self.fingerprint,
            "dns_names": list(self.dns_names),
        }


def split_host_port(host: str, default_port: int = 443) -> tuple[str, int]:
    """Split a normalized `host[:port]` or `[ipv6][:port]` into `(hostname, port)`."""
    parsed = urlsplit(f"https://{host}")
    if not parsed.hostname:
        raise ValueError(f"Invalid host: {host}")
    try:
        port = parsed.port or default_port
    except ValueError as err:
        raise ValueError(f"Invalid port in host: {host}") from err
    return parsed.hostname, port


def create_ssl_context(trusted_pem: str) -> ssl.SSLContext:
    """Create a strict TLS 1.3 SSLContext pinning only the given leaf/CA PEM certificate.

    Note: Performs OpenSSL initialization; call via `hass.async_add_executor_job`.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=trusted_pem)
    context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN | ssl.VERIFY_X509_STRICT
    return context


def parse_certificate_info(pem: str) -> CertificateInfo:
    """Parse X.509 metadata and SHA-256 fingerprint from a PEM-encoded certificate."""
    try:
        cert = x509.load_pem_x509_certificate(pem.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as err:
        raise MaroCertificateError(f"Invalid PEM certificate: {err}") from err

    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        dns_names = list(san.value.get_values_for_type(x509.DNSName))
    except x509.ExtensionNotFound:
        dns_names = []

    fingerprint = ":".join(f"{byte:02X}" for byte in cert.fingerprint(hashes.SHA256()))
    return CertificateInfo(
        subject=cert.subject.rfc4514_string(),
        issuer=cert.issuer.rfc4514_string(),
        not_before=cert.not_valid_before_utc,
        not_after=cert.not_valid_after_utc,
        fingerprint=fingerprint,
        dns_names=dns_names,
    )


def is_known_certificate(pem: str) -> bool:
    """Return True if the certificate matches one of the built-in MARO Firmware certificates."""
    try:
        peer_der = ssl.PEM_cert_to_DER_cert(pem)
        return any(ssl.PEM_cert_to_DER_cert(known) == peer_der for known in KNOWN_MARO_CERTIFICATES)
    except ValueError:
        return False


def is_certificate_expired(info: CertificateInfo) -> bool:
    """Return True if the certificate's validity window has ended."""
    return datetime.now(UTC) > info.not_after


def validate_certificate(info: CertificateInfo) -> None:
    """Validate that a fetched certificate is issued for `maro-api` and currently valid."""
    if MARO_CERT_HOSTNAME not in info.dns_names:
        raise MaroCertificateError(
            f"Certificate is not issued for '{MARO_CERT_HOSTNAME}' (SANs: {info.dns_names})"
        )
    now = datetime.now(UTC)
    if not info.not_before <= now <= info.not_after:
        raise MaroCertificateError(
            f"Certificate is only valid from {info.not_before.date()} to {info.not_after.date()}"
        )


def _create_probe_ssl_context() -> ssl.SSLContext:
    """Create a TLS 1.3 context used exclusively to read the peer's certificate without sending data."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


async def async_fetch_server_certificate(
    host: str,
    *,
    timeout_seconds: float = LOCAL_REQUEST_TIMEOUT_SECONDS,
) -> str:
    """Fetch the peer X.509 PEM certificate from a MARO Model 1 over TLS 1.3 without sending credentials."""
    hostname, port = split_host_port(host)
    probe_ctx = await asyncio.to_thread(_create_probe_ssl_context)

    writer: asyncio.StreamWriter | None = None
    try:
        async with asyncio.timeout(timeout_seconds):
            _, writer = await asyncio.open_connection(
                hostname,
                port,
                ssl=probe_ctx,
                server_hostname=MARO_CERT_HOSTNAME,
            )
            ssl_obj = writer.get_extra_info("ssl_object")
            if ssl_obj is None:
                raise MaroCertificateError("Peer did not negotiate a TLS session")
            peer_der = ssl_obj.getpeercert(binary_form=True)
            if not peer_der:
                raise MaroCertificateError("Peer did not present a TLS certificate")
            return ssl.DER_cert_to_PEM_cert(peer_der)
    except ssl.SSLError as err:
        raise MaroCertificateError(f"TLS handshake failed while inspecting certificate: {err}") from err
    finally:
        if writer is not None:
            writer.close()
            try:
                async with asyncio.timeout(2.0):
                    await writer.wait_closed()
            except (OSError, TimeoutError):
                pass
