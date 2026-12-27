"""Diagnostics support for the MARO Model 1 integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import MaroConfigEntry
from .const import (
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
    CONF_SESSION_COOKIES,
)
from .coordinator import get_auth_failure
from .tls import MaroCertificateError, is_known_certificate, parse_certificate_info

TO_REDACT: set[str] = {
    CONF_LOCAL_HOST,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_MAC,
    CONF_ACCESS_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_ID_TOKEN,
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_SESSION_COOKIES,
    CONF_ACCOUNT_SUB,
    CONF_DISPLAY_NAME,
    CONF_MACHINE_IDS,
    "account",
    "host",
    "machineId",
    "email",
    "sub",
    "preferred_username",
    "equipment",
    "session_cookies",
    "cookies",
    "otc",
    "otp_code",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
) -> dict[str, Any]:
    """Return redacted diagnostics for a MARO Model 1 config entry."""
    coordinator = entry.runtime_data

    cert_info: dict[str, Any] | None = None
    pinned_cert = str(entry.data.get(CONF_LOCAL_CERTIFICATE) or "").strip()
    if pinned_cert:
        try:
            parsed = parse_certificate_info(pinned_cert)
            cert_info = {
                **parsed.to_dict(),
                "is_known_maro_certificate": is_known_certificate(pinned_cert),
            }
        except MaroCertificateError as err:
            cert_info = {"error": str(err)}

    local_diag: dict[str, Any] = {"enabled": coordinator.local_enabled}
    if coordinator.local_coordinator is not None:
        lcoord = coordinator.local_coordinator
        ldata = lcoord.data
        local_diag.update(
            {
                "last_update_success": lcoord.last_update_success,
                **lcoord.connection_details,
                "last_contact": lcoord.last_contact.isoformat() if lcoord.last_contact else None,
                "last_outage": lcoord.last_outage,
                "stream_disconnects": lcoord.live.disconnects,
                "last_stream_event": lcoord.live.last_event,
                "consecutive_failures": lcoord.consecutive_failures,
                "verify_ssl": lcoord.local_api.verify_ssl,
                "tls_pinned": bool(pinned_cert),
                "status": ldata.status if ldata else None,
                "active_profile_id": ldata.active_profile_id if ldata else None,
                "profile_count": len(ldata.profiles) if ldata else 0,
                "machine": asdict(ldata.machine) if ldata and ldata.machine else None,
                "last_status_change": (
                    ldata.last_status_change.isoformat()
                    if ldata and ldata.last_status_change
                    else None
                ),
                "last_profiles_update": (
                    ldata.last_profiles_update.isoformat()
                    if ldata and ldata.last_profiles_update
                    else None
                ),
            }
        )

    cloud_diag: dict[str, Any] = {"enabled": coordinator.cloud_enabled}
    if coordinator.cloud_enabled:
        cdata = coordinator.data
        cloud_diag.update(
            {
                "last_update_success": coordinator.last_update_success,
                "write_actions_enabled": coordinator.write_actions_enabled,
                "machine_count": len(cdata.machine_ids) if cdata else 0,
                "firmware_versions": [
                    stats.get("version")
                    for stats in (cdata.machine_stats.values() if cdata else [])
                    if isinstance(stats, dict) and stats.get("version")
                ],
                "total_shots_library": cdata.total_shots_library if cdata else 0,
                "has_latest_shot": bool(cdata and isinstance(cdata.latest_shot, dict)),
                "latest_shot_timestamp": (
                    cdata.latest_shot_timestamp.isoformat()
                    if cdata and cdata.latest_shot_timestamp
                    else None
                ),
                "latest_changelog_version": (
                    cdata.latest_changelog_version if cdata else None
                ),
            }
        )

    auth_failure = get_auth_failure(hass, entry.entry_id)

    return {
        "entry": {
            "version": entry.version,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "certificate": cert_info,
        "local": local_diag,
        "cloud": cloud_diag,
        "last_auth_failure": (
            {key: auth_failure[key] for key in ("source", "code", "timestamp") if key in auth_failure}
            if auth_failure else None
        ),
    }
