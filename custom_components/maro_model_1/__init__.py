"""The MARO Model 1 integration for Home Assistant (Local-First + Optional Cloud)."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from pathlib import Path
import ssl

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .api import MaroApiClient
from .auth import MaroAuthClient, TokenData, extract_account_claims
from .const import (
    AUTH_METHOD_PKCE_SPA,
    CONF_ACCESS_TOKEN,
    CONF_AUTH_METHOD,
    CONF_DISPLAY_NAME,
    CONF_EMAIL,
    CONF_EXPIRES_AT,
    CONF_ID_TOKEN,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    CONF_LOCAL_VERIFY_SSL,
    CONF_MACHINE_IDS,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_SESSION_COOKIES,
    DOMAIN,
    FRONTEND_CARD_URL,
    FRONTEND_URL_BASE,
    LOCAL_CERTIFICATE_WARNING_DAYS,
)
from .coordinator import (
    MaroDataUpdateCoordinator,
    MaroLocalCoordinator,
    clear_auth_failure,
    record_auth_failure,
)
from .local_api import MaroLocalApiClient
from .morning import MorningPlan, morning_store
from .services import async_register_services, async_unregister_services
from .tls import (
    MaroCertificateError,
    async_fetch_server_certificate,
    create_ssl_context,
    is_known_certificate,
    parse_certificate_info,
)
from .websocket_api import async_register_websocket_commands

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.SWITCH,
    Platform.BUTTON,
    Platform.TEXT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.UPDATE,
]

type MaroConfigEntry = ConfigEntry[MaroDataUpdateCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up domain-level frontend assets and WebSocket commands."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend(hass)
    async_register_websocket_commands(hass)
    return True


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve bundled Lovelace custom cards and auto-register as extra JS resource."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("frontend_registered"):
        return

    frontend_dir = Path(__file__).parent / "frontend"
    if not frontend_dir.exists():
        return

    if getattr(hass, "http", None) is not None:
        try:
            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig(
                        FRONTEND_URL_BASE,
                        str(frontend_dir),
                        cache_headers=False,
                    )
                ]
            )
            add_extra_js_url(hass, FRONTEND_CARD_URL)
            domain_data["frontend_registered"] = True
            _LOGGER.debug("Registered MARO Model 1 Lovelace cards at %s", FRONTEND_CARD_URL)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not register MARO frontend static path: %s", err)


async def async_setup_entry(hass: HomeAssistant, entry: MaroConfigEntry) -> bool:
    """Set up MARO Model 1 from a config entry (Local-only, Cloud-only, or Hybrid)."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend(hass)
    async_register_websocket_commands(hass)

    local_host = str(entry.data.get(CONF_LOCAL_HOST) or "").strip()
    local_token = str(entry.data.get(CONF_LOCAL_API_TOKEN) or "").strip()
    has_local = bool(local_host and local_token)
    has_cloud = bool(entry.data.get(CONF_ACCESS_TOKEN) or entry.data.get(CONF_REFRESH_TOKEN))

    local_coordinator: MaroLocalCoordinator | None = None
    if has_local:
        pinned_cert = str(entry.data.get(CONF_LOCAL_CERTIFICATE) or "").strip()
        verify_ssl = bool(entry.data.get(CONF_LOCAL_VERIFY_SSL, False))
        ssl_context: ssl.SSLContext | None = None

        # Auto-migrate legacy v2.0.x unpinned entries when the built-in MARO cert is served
        if not pinned_cert and not verify_ssl:
            try:
                fetched_pem = await async_fetch_server_certificate(local_host, timeout_seconds=4.0)
            except (MaroCertificateError, OSError, TimeoutError, ValueError):
                fetched_pem = ""
            if fetched_pem and is_known_certificate(fetched_pem):
                pinned_cert = fetched_pem
                hass.config_entries.async_update_entry(
                    entry,
                    data={
                        **entry.data,
                        CONF_LOCAL_CERTIFICATE: pinned_cert,
                        CONF_LOCAL_VERIFY_SSL: True,
                    },
                )
                _LOGGER.info(
                    "Auto-pinned built-in MARO Firmware 2.2 TLS 1.3 certificate for %s",
                    local_host,
                )

        if pinned_cert:
            ir.async_delete_issue(hass, DOMAIN, _unpinned_issue_id(entry))
            try:
                ssl_context = await hass.async_add_executor_job(create_ssl_context, pinned_cert)
                async_check_certificate_repair(hass, entry)
            except (MaroCertificateError, ssl.SSLError, ValueError) as err:
                record_auth_failure(
                    hass,
                    entry.entry_id,
                    source="local",
                    account=local_host,
                    host=local_host,
                    code="local_certificate_error",
                    reason=f"Pinned TLS certificate for MARO Model 1 ({local_host}) could not be loaded: {err}",
                )
                raise ConfigEntryAuthFailed(
                    translation_domain=DOMAIN,
                    translation_key="certificate_mismatch",
                    translation_placeholders={"host": local_host},
                ) from err
            local_session = async_get_clientsession(hass)
            verify_ssl = True
        else:
            ir.async_delete_issue(hass, DOMAIN, _certificate_issue_id(entry))
            if not verify_ssl:
                _LOGGER.warning(
                    "MARO Model 1 (%s) is still using legacy unverified TLS; "
                    "will retry automatic pinning when online or via Repairs/Reconfigure",
                    local_host,
                )
                ir.async_create_issue(
                    hass,
                    DOMAIN,
                    _unpinned_issue_id(entry),
                    is_fixable=True,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="local_tls_unpinned",
                    translation_placeholders={"name": entry.title},
                    data={"entry_id": entry.entry_id},
                )
            else:
                ir.async_delete_issue(hass, DOMAIN, _unpinned_issue_id(entry))
            local_session = async_get_clientsession(hass, verify_ssl=verify_ssl)

        local_api = MaroLocalApiClient(
            session=local_session,
            host=local_host,
            api_token=local_token,
            verify_ssl=verify_ssl,
            ssl_context=ssl_context,
        )
        local_coordinator = MaroLocalCoordinator(hass, entry, local_api)
    else:
        _clear_all_entry_issues(hass, entry)

    auth: MaroAuthClient | None = None
    api: MaroApiClient | None = None
    if has_cloud:
        cloud_session = async_get_clientsession(hass)
        saved_cookies = entry.data.get(CONF_SESSION_COOKIES)
        initial_tokens = TokenData(
            access_token=str(entry.data.get(CONF_ACCESS_TOKEN, "")),
            refresh_token=entry.data.get(CONF_REFRESH_TOKEN),
            id_token=entry.data.get(CONF_ID_TOKEN),
            expires_at=float(entry.data.get(CONF_EXPIRES_AT, 0.0)),
            auth_method=str(entry.data.get(CONF_AUTH_METHOD, AUTH_METHOD_PKCE_SPA)),
            session_cookies=dict(saved_cookies) if isinstance(saved_cookies, dict) else None,
        )

        async def _async_persist_tokens(new_tokens: TokenData) -> None:
            """Persist rotated refresh/access/id tokens and Entra session cookies."""
            claims = extract_account_claims(new_tokens.id_token, new_tokens.access_token)
            updated_data = {
                **entry.data,
                **new_tokens.to_dict(),
            }
            if not new_tokens.session_cookies:
                updated_data.pop(CONF_SESSION_COOKIES, None)
            if claims.display_name:
                updated_data[CONF_DISPLAY_NAME] = claims.display_name
                coordinator.clear_display_name_override()
            if claims.email:
                updated_data[CONF_EMAIL] = claims.email
            if claims.machine_ids:
                updated_data[CONF_MACHINE_IDS] = claims.machine_ids
            hass.config_entries.async_update_entry(entry, data=updated_data)

        auth = MaroAuthClient(
            session=cloud_session,
            token_data=initial_tokens,
            on_token_update=_async_persist_tokens,
            email=entry.data.get(CONF_EMAIL),
            password=entry.data.get(CONF_PASSWORD),
            session_cookies=saved_cookies if isinstance(saved_cookies, dict) else None,
        )
        api = MaroApiClient(session=cloud_session, auth=auth)

    coordinator = MaroDataUpdateCoordinator(
        hass,
        entry,
        auth,
        api,
        local_coordinator=local_coordinator,
    )

    if local_coordinator is not None and has_cloud:
        local_coordinator.set_on_brew_finished(coordinator.schedule_post_brew_cloud_sync)

    # Initial refresh strategy:
    # - Local-only: starts cleanly even when machine is powered off (`offline` state)
    # - Cloud-only: requires cloud API to respond (retries cleanly via ConfigEntryNotReady)
    # - Hybrid: refresh local first, then best-effort initial cloud refresh so an internet
    #   outage at HA startup never blocks local LAN control (cloud auth failures start reauth).
    if coordinator.cloud_enabled and local_coordinator is not None:
        await local_coordinator.async_config_entry_first_refresh()
        await coordinator.async_refresh()
        if isinstance(coordinator.last_exception, ConfigEntryAuthFailed):
            entry.async_start_reauth(hass)
        elif not coordinator.last_update_success:
            _LOGGER.warning(
                "MARO Home Cloud unreachable on startup; local LAN controls are active "
                "and cloud telemetry will recover automatically"
            )
    elif coordinator.cloud_enabled:
        await coordinator.async_config_entry_first_refresh()
    elif local_coordinator is not None:
        await local_coordinator.async_config_entry_first_refresh()

    if local_coordinator is not None:
        coordinator.morning = MorningPlan(coordinator)
        await coordinator.morning.async_setup()
    else:
        # Removing local control revokes any previous permission to heat.
        await morning_store(hass, entry.entry_id).async_remove()
    entry.runtime_data = coordinator
    hass.data[DOMAIN].setdefault("coordinators", {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_register_services(hass)

    # Periodic daily certificate expiry re-check (named @callback runs safely on event loop)
    if local_coordinator is not None:
        local_coordinator.live.start()

        @callback
        def _async_daily_cert_check(_now: datetime) -> None:
            async_check_certificate_repair(hass, entry)

        entry.async_on_unload(
            async_track_time_interval(
                hass,
                _async_daily_cert_check,
                timedelta(hours=24),
            )
        )

    # Local midnight rollover so "today" cloud sensors reset to 0 even when always_update=False
    if has_cloud:

        @callback
        def _async_midnight_rollover(_now: datetime) -> None:
            if not coordinator.cloud_enabled:
                return
            coordinator.async_update_listeners()
            hass.async_create_task(coordinator.async_request_refresh())

        entry.async_on_unload(
            async_track_time_change(
                hass,
                _async_midnight_rollover,
                hour=0,
                minute=0,
                second=5,
            )
        )

    entry.async_on_unload(coordinator.cancel_pending_tasks)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


def _certificate_issue_id(entry: ConfigEntry) -> str:
    """Return the Repair issue ID for a config entry's pinned local TLS certificate."""
    return f"certificate_expiring_{entry.entry_id}"


def _certificate_mismatch_issue_id(entry: ConfigEntry) -> str:
    """Return the Repair issue ID for a runtime TLS certificate mismatch."""
    return f"certificate_mismatch_{entry.entry_id}"


def _unpinned_issue_id(entry: ConfigEntry) -> str:
    """Return the Repair issue ID for a legacy v2.0.x unpinned local TLS entry."""
    return f"local_tls_unpinned_{entry.entry_id}"


def _clear_all_entry_issues(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete all Repair issues associated with a config entry."""
    ir.async_delete_issue(hass, DOMAIN, _certificate_issue_id(entry))
    ir.async_delete_issue(hass, DOMAIN, _certificate_mismatch_issue_id(entry))
    ir.async_delete_issue(hass, DOMAIN, _unpinned_issue_id(entry))


def async_check_certificate_repair(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Create or clear a Home Assistant Repair issue when a pinned MARO TLS cert expires soon."""
    issue_id = _certificate_issue_id(entry)
    pinned_cert = str(entry.data.get(CONF_LOCAL_CERTIFICATE) or "").strip()
    if not pinned_cert:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return

    try:
        info = parse_certificate_info(pinned_cert)
    except MaroCertificateError:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return

    remaining = info.not_after - dt_util.utcnow()
    if remaining > timedelta(days=LOCAL_CERTIFICATE_WARNING_DAYS):
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return

    expired = remaining <= timedelta()
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR if expired else ir.IssueSeverity.WARNING,
        translation_key="certificate_expired" if expired else "certificate_expiring",
        translation_placeholders={
            "name": entry.title,
            "date": info.not_after.date().isoformat(),
        },
    )


async def _async_update_listener(hass: HomeAssistant, entry: MaroConfigEntry) -> None:
    """Reload entry ONLY when options change (never on data-only OAuth token rotations!)."""
    coordinator: MaroDataUpdateCoordinator | None = getattr(entry, "runtime_data", None)
    if coordinator is not None and dict(entry.options) == coordinator.last_options:
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MaroConfigEntry) -> bool:
    """Unload a MARO Model 1 config entry (preserving Repair issues across reloads)."""
    coordinator: MaroDataUpdateCoordinator | None = getattr(entry, "runtime_data", None)
    if coordinator is not None:
        coordinator.cancel_pending_tasks()
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinators: dict[str, MaroDataUpdateCoordinator] = hass.data.get(DOMAIN, {}).get(
            "coordinators", {}
        )
        coordinators.pop(entry.entry_id, None)
        if not coordinators:
            async_unregister_services(hass)
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clean up any Repair issues even if an entry was removed while failed/unloaded."""
    _clear_all_entry_issues(hass, entry)
    await morning_store(hass, entry.entry_id).async_remove()
    clear_auth_failure(hass, entry.entry_id)
