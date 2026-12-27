"""Local & Hybrid DataUpdateCoordinators for MARO Model 1."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
import logging
import math
import time
from typing import TYPE_CHECKING, Any, NoReturn

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry, ConfigEntryState
from homeassistant.const import STATE_OFF
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .analytics import (
    ShotAnalytics,
    analyze_shot,
    compute_typical_first_shot_time,
    extract_latest_changelog_version,
    parse_maro_timestamp,
)
from .api import MaroApiAuthError, MaroApiClient, MaroApiError, MaroApiRateLimitError
from .auth import AccountClaims, MaroAuthClient, classify_auth_error
from .const import (
    CONF_BACKFLUSH_THRESHOLD,
    CONF_CLOUD_PAUSED,
    CONF_DESCALE_THRESHOLD,
    CONF_DISPLAY_NAME,
    CONF_EMAIL,
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_LOCAL_ADAPTIVE_POLLING,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    CONF_LOCAL_SCAN_INTERVAL,
    CONF_LOCAL_VERIFY_SSL,
    CONF_MACHINE_IDS,
    CONF_SCAN_INTERVAL,
    CONF_SMART_PLUG_POWER,
    CONF_SMART_PLUG_SWITCH,
    CONF_STATS_SCAN_INTERVAL,
    DEFAULT_BACKFLUSH_THRESHOLD,
    DEFAULT_DESCALE_THRESHOLD,
    DEFAULT_LOCAL_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STATS_SCAN_INTERVAL,
    DOMAIN,
    EVENT_NEW_SHOT,
    EVENT_STATUS_CHANGED,
    LOCAL_ACTION_PREHEAT,
    LOCAL_ACTION_SLEEP,
    LOCAL_ASLEEP_STATUSES,
    LOCAL_AUTO_SLEEP_ELIGIBLE_STATUSES,
    LOCAL_BREWING_STATUSES,
    LOCAL_BUSY_STATUSES,
    LOCAL_CONTROLLABLE_STATUSES,
    LOCAL_FAST_POLL_STATUSES,
    LOCAL_FAST_SCAN_INTERVAL,
    LOCAL_IDLE_SCAN_INTERVAL,
    LOCAL_MACHINE_STATUSES,
    LOCAL_MIN_OFFLINE_SECONDS,
    LOCAL_OFFLINE_AFTER_SECONDS,
    LOCAL_PROFILES_REFRESH_INTERVAL,
    LOCAL_READY_STATUSES,
    LOCAL_SLEEP_CLOUD_GRACE_SECONDS,
    LOCAL_SLEEP_THROTTLE_STATUSES,
    LOCAL_TOLERATED_FAILURES,
    MANUAL_REFRESH_COOLDOWN_SECONDS,
    MAX_LOCAL_SCAN_INTERVAL,
    MIN_LOCAL_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    MIN_STATS_SCAN_INTERVAL,
    POST_BREW_CLOUD_SYNC_DELAYS,
    RECENT_SHOTS_LIMIT,
    SHOT_DETAIL_CACHE_SIZE,
    SLOW_TIER_INTERVAL,
    SMART_PLUG_OFF_GRACE_SECONDS,
    SMART_PLUG_OFF_POLL_INTERVAL,
    UI_MODE_LABELS,
)
from .live import LiveUpdates
from .local_api import (
    LocalMachine,
    LocalProfile,
    LocalProfilesResponse,
    MaroLocalApiClient,
    MaroLocalApiError,
    MaroLocalAuthError,
    MaroLocalBusyError,
    MaroLocalCertificateError,
    MaroLocalConnectionError,
    transport_errno,
    transport_error_label,
)
from .tls import (
    MaroCertificateError,
    async_fetch_server_certificate,
    create_ssl_context,
    is_certificate_expired,
    is_known_certificate,
    parse_certificate_info,
)

if TYPE_CHECKING:
    from .morning import MorningPlan

_LOGGER = logging.getLogger(__name__)


def record_auth_failure(
    hass: HomeAssistant,
    entry_id: str,
    *,
    source: str,
    account: str,
    host: str = "",
    code: str = "auth_failed",
    reason: str = "",
) -> None:
    """Persist structured authentication failure context for clear reauth UI & diagnostics."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    failures: dict[str, dict[str, Any]] = domain_data.setdefault("auth_failures", {})
    failures[entry_id] = {
        "source": source,
        "account": account,
        "host": host,
        "code": code,
        "reason": reason,
        "timestamp": dt_util.utcnow().isoformat(),
    }


def get_auth_failure(hass: HomeAssistant, entry_id: str) -> dict[str, Any] | None:
    """Return recorded authentication failure metadata for a config entry, if any."""
    domain_data = hass.data.get(DOMAIN)
    if not isinstance(domain_data, dict):
        return None
    failures = domain_data.get("auth_failures")
    if not isinstance(failures, dict):
        return None
    item = failures.get(entry_id)
    return dict(item) if isinstance(item, dict) else None


def clear_auth_failure(
    hass: HomeAssistant,
    entry_id: str,
    *,
    source: str | None = None,
) -> None:
    """Clear recorded authentication failure metadata (all or matching source)."""
    domain_data = hass.data.get(DOMAIN)
    if not isinstance(domain_data, dict):
        return
    failures = domain_data.get("auth_failures")
    if not isinstance(failures, dict) or entry_id not in failures:
        return
    if source is not None and failures[entry_id].get("source") != source:
        return
    failures.pop(entry_id, None)


@dataclass(slots=True)
class MaroLocalData:
    """Snapshot of MARO Model 1 Local REST API state (Firmware 2.2+)."""

    status: str = "sleeping"
    active_profile_id: str | None = None
    profiles: list[LocalProfile] = field(default_factory=list)
    last_status_change: datetime | None = None
    last_profiles_update: datetime | None = None
    profiles_available: bool = False
    last_brew_duration: float | None = None
    session_brew_count: int = 0
    idle_since: datetime | None = None
    # Include the metadata in coordinator equality so a firmware-only change
    # also notifies entities, even when the machine stays asleep.
    firmware: dict[str, str | int | None] = field(default_factory=dict)
    # Only firmware 2.2.2+ reports its heaters. None means they cannot be controlled.
    machine: LocalMachine | None = None

    @property
    def profiles_response(self) -> LocalProfilesResponse:
        """Return a LocalProfilesResponse view for label/lookup helpers."""
        return LocalProfilesResponse(active=self.active_profile_id, profiles=self.profiles)

    @property
    def active_profile(self) -> LocalProfile | None:
        """Return the active LocalProfile object if present."""
        return self.profiles_response.active_profile

    @property
    def is_offline(self) -> bool:
        """Return True when the machine is switched off / unreachable on the LAN."""
        return self.status == "offline"

    @property
    def is_awake(self) -> bool | None:
        """An unrecognized firmware state says nothing about power."""
        if self.status == "unknown":
            return None
        return self.status not in LOCAL_ASLEEP_STATUSES

    @property
    def is_ready(self) -> bool:
        """Return True when machine is idle or preheated and ready to brew."""
        return self.status in LOCAL_READY_STATUSES

    @property
    def is_brewing(self) -> bool:
        """Return True when machine is brewing or circulating for a shot."""
        return self.status in LOCAL_BREWING_STATUSES

    @property
    def is_busy(self) -> bool:
        """Return True when machine is actively running a program/transition."""
        return self.status in LOCAL_BUSY_STATUSES

    @property
    def can_control(self) -> bool:
        """Return True when actions and profile switches are accepted by the machine."""
        return self.status in LOCAL_CONTROLLABLE_STATUSES


def _brew_completed(status: str) -> bool:
    """A disconnected, faulted or unknown machine cannot confirm a finished brew."""
    return status not in {"brewing", "unknown", "panic", "offline"}


class MaroLocalCoordinator(DataUpdateCoordinator[MaroLocalData]):
    """Fast local LAN coordinator for MARO Model 1 Firmware 2.2+ REST API."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        local_api: MaroLocalApiClient,
    ) -> None:
        """Initialize the local REST API coordinator."""
        raw_interval = int(
            config_entry.options.get(CONF_LOCAL_SCAN_INTERVAL, DEFAULT_LOCAL_SCAN_INTERVAL)
        )
        scan_interval = max(MIN_LOCAL_SCAN_INTERVAL, min(MAX_LOCAL_SCAN_INTERVAL, raw_interval))
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{config_entry.entry_id}_local",
            update_interval=timedelta(seconds=scan_interval),
            always_update=False,
        )
        self.local_api = local_api
        self.live = LiveUpdates(self)
        self.last_contact: datetime | None = None
        self.last_outage: dict[str, Any] | None = None
        self._base_scan_interval: int = scan_interval
        self._adaptive_polling: bool = bool(
            config_entry.options.get(CONF_LOCAL_ADAPTIVE_POLLING, True)
        )
        self._unpinned_legacy: bool = not bool(
            str(config_entry.data.get(CONF_LOCAL_CERTIFICATE) or "").strip()
        ) and not bool(config_entry.data.get(CONF_LOCAL_VERIFY_SSL, False))
        self._last_profiles_mono: float = float("-inf")
        self._retry_profiles_at: float | None = None
        self._reported_profile_id: str | None = None
        self._last_status: str | None = None
        self._unknown_statuses: set[str] = set()
        self._force_profiles_next: bool = False
        self._on_brew_finished: Callable[[], None] | None = None
        self._brew_event_listeners: list[Callable[[str, dict[str, Any]], None]] = []
        self._brew_started_mono: float | None = None
        self._brew_started_profile: LocalProfile | None = None
        self._last_brew_duration: float | None = None
        self._session_brew_count: int = 0
        self.auto_sleep_minutes: int = 0
        self._idle_since_mono: float | None = None
        self._idle_since_dt: datetime | None = None
        self._consecutive_failures: int = 0
        self._unreachable_since: float | None = None
        self._last_error_type: str | None = None
        self._last_error_errno: int | None = None
        self._cert_reauth_started: bool = False
        self._tls_verified_once: bool = False
        self._lock = asyncio.Lock()

    @property
    def consecutive_failures(self) -> int:
        """Return consecutive transient/unreachable poll failures (for diagnostics)."""
        return self._consecutive_failures

    @property
    def last_error_type(self) -> str | None:
        """Return exception class name of the last local connection/API failure (non-PII)."""
        return self._last_error_type

    @property
    def last_error_errno(self) -> int | None:
        """Return the socket error number of the last failed poll, when available."""
        return self._last_error_errno

    def _reset_connection_failures(self) -> None:
        """Clear stale failure details after successful local communication."""
        self.last_contact = dt_util.utcnow()
        if self.last_outage and "recovered_at" not in self.last_outage:
            self.last_outage["recovered_at"] = self.last_contact.isoformat()
        self._consecutive_failures = 0
        self._unreachable_since = None
        self._last_error_type = None
        self._last_error_errno = None

    @property
    def connection_details(self) -> dict[str, Any]:
        """Local capabilities for entities, diagnostics and the cockpit, without IDs."""
        api = self.local_api
        v1 = api.versioned is True
        offline = not self.data or self.data.is_offline or not self.last_update_success
        return {
            "connection_mode": "offline" if offline else "sse" if self.live.connected else "polling",
            "api_version": 1 if v1 else "legacy" if self.last_contact else None,
            **(api.info if v1 else {}),
            "update_state": api.update_state if v1 and not offline else None,
            "stream_error": self.live.last_error,
            "profiles_available": bool(self.data and self.data.profiles_available and not offline),
            "last_error_errno": self.last_error_errno,
            "last_error_type": self.last_error_type,
        }

    @property
    def adaptive_polling_enabled(self) -> bool:
        """Return True when adaptive local polling (2s / base / 60s) is active."""
        return self._adaptive_polling

    def restore_brew_duration(self, value: object, *, from_event: bool = False) -> None:
        """Seed the duration without replaying a brew or incrementing the counter."""
        # Platforms can load in either order. A live completion takes precedence
        # over sensor data, which in turn takes precedence over a legacy event.
        if self._session_brew_count or (from_event and self._last_brew_duration is not None):
            return
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return
        try:
            seconds = float(value)
        except OverflowError:
            return
        if not math.isfinite(seconds) or seconds < 0 or seconds == self._last_brew_duration:
            return
        self._last_brew_duration = seconds
        if self.data is not None:
            self.data = replace(self.data, last_brew_duration=seconds)
            if from_event:
                # The sensor may already have published its initial state.
                self.async_update_listeners()

    def add_brew_event_listener(
        self, callback: Callable[[str, dict[str, Any]], None]
    ) -> Callable[[], None]:
        """Subscribe to local `brew_started` / `brew_completed` events."""
        self._brew_event_listeners.append(callback)

        def _remove() -> None:
            if callback in self._brew_event_listeners:
                self._brew_event_listeners.remove(callback)

        return _remove

    def _emit_brew_event(self, event_type: str, event_data: dict[str, Any]) -> None:
        for listener in list(self._brew_event_listeners):
            listener(event_type, event_data)

    def _update_adaptive_interval(self, status: str) -> None:
        """Adjust local polling interval dynamically based on live machine activity."""
        if self.live.connected and status != "offline":
            # Every live status refreshes this watchdog. A missing heartbeat
            # closes the stream first, then ordinary REST intervals take over.
            target_s = 90
        elif not self._adaptive_polling:
            target_s = self._base_scan_interval
        elif status in LOCAL_FAST_POLL_STATUSES:
            target_s = min(self._base_scan_interval, LOCAL_FAST_SCAN_INTERVAL)
        elif status in LOCAL_ASLEEP_STATUSES:
            target_s = max(self._base_scan_interval, LOCAL_IDLE_SCAN_INTERVAL)
        else:
            target_s = self._base_scan_interval

        target = timedelta(seconds=target_s)
        if self.update_interval != target:
            self.update_interval = target

    def _cert_mismatch_issue_id(self) -> str:
        return f"certificate_mismatch_{self.config_entry.entry_id}"

    def _cert_expiring_issue_id(self) -> str:
        return f"certificate_expiring_{self.config_entry.entry_id}"

    def _unpinned_issue_id(self) -> str:
        return f"local_tls_unpinned_{self.config_entry.entry_id}"

    def _abort_open_reauth_flows(self) -> None:
        """Abort any stale TLS-triggered reauth flow for this entry once TLS recovers."""
        for flow in self.hass.config_entries.flow.async_progress_by_handler(DOMAIN):
            ctx = flow.get("context") or {}
            if (
                ctx.get("source") == SOURCE_REAUTH
                and ctx.get("entry_id") == self.config_entry.entry_id
                and ctx.get("maro_tls_reauth") is True
            ):
                self.hass.config_entries.flow.async_abort(flow["flow_id"])

    def _handle_certificate_mismatch(
        self,
        prev: MaroLocalData | None,
        now_dt: datetime,
    ) -> MaroLocalData:
        """Handle expired pin vs mismatch: report offline, raise Repair issue, and keep polling."""
        self.live.disconnect()
        self._last_error_type = "certificate"
        self._last_error_errno = None
        pinned_cert = str(self.config_entry.data.get(CONF_LOCAL_CERTIFICATE) or "").strip()
        pin_expired = False
        if pinned_cert:
            try:
                info = parse_certificate_info(pinned_cert)
                if is_certificate_expired(info):
                    pin_expired = True
                    ir.async_create_issue(
                        self.hass,
                        DOMAIN,
                        self._cert_expiring_issue_id(),
                        is_fixable=False,
                        severity=ir.IssueSeverity.ERROR,
                        translation_key="certificate_expired",
                        translation_placeholders={
                            "name": self.config_entry.title,
                            "date": info.not_after.date().isoformat(),
                        },
                    )
            except MaroCertificateError:
                pass

        if not pin_expired:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._cert_mismatch_issue_id(),
                is_fixable=True,
                severity=ir.IssueSeverity.ERROR,
                translation_key="certificate_mismatch",
                translation_placeholders={
                    "name": self.config_entry.title,
                    "host": self.local_api.host,
                },
                data={"entry_id": self.config_entry.entry_id},
            )
            if not self._cert_reauth_started:
                self._cert_reauth_started = True
                self.config_entry.async_start_reauth(
                    self.hass, context={"maro_tls_reauth": True}
                )

        self._update_adaptive_interval("offline")
        self._idle_since_mono = None
        self._idle_since_dt = None

        if prev is None:
            self._last_status = "offline"
            return MaroLocalData(
                status="offline",
                last_status_change=now_dt,
                last_brew_duration=self._last_brew_duration,
                session_brew_count=self._session_brew_count,
            )

        if prev.status == "offline":
            return prev

        prev_status = self._last_status
        self._last_status = "offline"
        offline_data = MaroLocalData(
            status="offline",
            active_profile_id=prev.active_profile_id,
            profiles=list(prev.profiles),
            last_status_change=now_dt,
            last_profiles_update=prev.last_profiles_update,
            last_brew_duration=self._last_brew_duration,
            session_brew_count=self._session_brew_count,
        )
        self._handle_status_transition(prev_status, "offline", prev.active_profile_id)
        return offline_data

    async def _async_ensure_pinned_before_auth(
        self,
        prev: MaroLocalData | None,
        now_dt: datetime,
    ) -> MaroLocalData | None:
        """Auto-pin legacy v2.0.x entries before sending any Bearer token over unverified TLS.

        Returns an offline MaroLocalData snapshot when pinning cannot complete yet, or None
        when the client is pinned and ready for authenticated requests.
        """
        if not self._unpinned_legacy:
            return None

        try:
            fetched_pem = await async_fetch_server_certificate(
                self.local_api.host, timeout_seconds=4.0
            )
        except (OSError, TimeoutError, ValueError) as err:
            detail = f"{type(err).__name__}: {err}" if str(err).strip() else type(err).__name__
            raise MaroLocalConnectionError(
                f"Cannot inspect TLS certificate for {self.local_api.host}: {detail}"
            ) from err
        except MaroCertificateError as err:
            _LOGGER.warning(
                "Legacy MARO Model 1 (%s) TLS certificate inspection failed: %s",
                self.local_api.host,
                err,
            )
            return self._handle_unpinned_unknown_cert(prev, now_dt)

        if is_known_certificate(fetched_pem):
            ssl_ctx = await self.hass.async_add_executor_job(create_ssl_context, fetched_pem)
            self.local_api.set_ssl_context(ssl_ctx, session=async_get_clientsession(self.hass))
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={
                    **self.config_entry.data,
                    CONF_LOCAL_CERTIFICATE: fetched_pem,
                    CONF_LOCAL_VERIFY_SSL: True,
                },
            )
            self._unpinned_legacy = False
            ir.async_delete_issue(self.hass, DOMAIN, self._unpinned_issue_id())
            self._abort_open_reauth_flows()
            _LOGGER.info(
                "Auto-pinned MARO Firmware 2.2 TLS 1.3 certificate for %s on reconnect",
                self.local_api.host,
            )
            return None

        return self._handle_unpinned_unknown_cert(prev, now_dt)

    def _handle_unpinned_unknown_cert(
        self,
        prev: MaroLocalData | None,
        now_dt: datetime,
    ) -> MaroLocalData:
        """Refuse sending Bearer token over unverified TLS when an unknown cert is served."""
        self.live.disconnect()
        self._last_error_type = "certificate"
        self._last_error_errno = None
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._unpinned_issue_id(),
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key="local_tls_unpinned",
            translation_placeholders={"name": self.config_entry.title},
            data={"entry_id": self.config_entry.entry_id},
        )
        if not self._cert_reauth_started:
            self._cert_reauth_started = True
            self.config_entry.async_start_reauth(
                self.hass, context={"maro_tls_reauth": True}
            )
        self._update_adaptive_interval("offline")
        self._last_status = "offline"
        if prev is not None and prev.status == "offline":
            return prev
        return MaroLocalData(
            status="offline",
            active_profile_id=prev.active_profile_id if prev else None,
            profiles=list(prev.profiles) if prev else [],
            last_status_change=now_dt,
            last_profiles_update=prev.last_profiles_update if prev else None,
            last_brew_duration=self._last_brew_duration,
            session_brew_count=self._session_brew_count,
        )

    def set_on_brew_finished(self, callback: Callable[[], None] | None) -> None:
        """Register a callback for a completed brew."""
        self._on_brew_finished = callback

    def _record_local_auth_failure(self) -> None:
        """Identify the failing credential before starting a hybrid reauth flow."""
        self.live.disconnect()
        host = self.local_api.host
        record_auth_failure(
            self.hass,
            self.config_entry.entry_id,
            source="local",
            account=host,
            host=host,
            code="local_invalid_token",
            reason=f"MARO Model 1 ({host}) rejected the local Bearer API token (HTTP 401).",
        )

    def _raise_local_auth_failed(self, err: MaroLocalAuthError) -> NoReturn:
        self._record_local_auth_failure()
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN,
            translation_key="invalid_local_token",
            translation_placeholders={"host": self.local_api.host},
        ) from err

    def _normalize_status(self, status: str) -> str:
        """Keep future firmware states out of the HA enum and automation decisions."""
        if status in LOCAL_MACHINE_STATUSES:
            return status
        status = status[:80]
        if status not in self._unknown_statuses and len(self._unknown_statuses) < 32:
            self._unknown_statuses.add(status)
            _LOGGER.warning("Unrecognized MARO machine status %.80r; waiting for a known state", status)
        return "unknown"

    def _handle_status_transition(
        self,
        old_status: str | None,
        new_status: str,
        active_profile_id: str | None,
    ) -> None:
        """Fire status-change event and optional post-brew cloud sync hook."""
        if old_status is None or old_status == new_status:
            return
        _LOGGER.debug(
            "MARO Model 1 (%s) status changed: %s -> %s",
            self.local_api.host,
            old_status,
            new_status,
        )
        self.hass.bus.async_fire(
            EVENT_STATUS_CHANGED,
            {
                "entry_id": self.config_entry.entry_id,
                "host": self.local_api.host,
                "old_status": old_status,
                "new_status": new_status,
                "active_profile_id": active_profile_id,
            },
        )
        if old_status == "brewing" and _brew_completed(new_status) and self._on_brew_finished:
            self._on_brew_finished()

    async def _async_update_data(self) -> MaroLocalData:
        """Poll GET /api/status (every interval) and GET /api/profiles (periodically/on change)."""
        async with self._lock:
            return self._with_firmware(await self._async_update_data_locked())

    def _with_firmware(self, snapshot: MaroLocalData) -> MaroLocalData:
        if self.local_api.versioned is not True or snapshot.is_offline:
            return snapshot
        return replace(
            snapshot,
            firmware={**self.local_api.info, "update_state": self.local_api.update_state or "idle"},
            machine=self.local_api.machine,
        )

    async def async_resume_polling(self) -> None:
        """Restore the normal interval immediately, even if the next read fails."""
        async with self._lock:
            self._update_adaptive_interval(self._last_status or "offline")
            self.local_api.invalidate_info()
            self._force_profiles_next = True
            self.async_update_listeners()
        if self.live.enabled and not self.hass.is_stopping:
            await self.async_refresh()

    async def async_push_profiles(self, profiles: LocalProfilesResponse) -> None:
        """Publish the complete list without simulating a machine status change."""
        async with self._lock:
            if not self.data or self.data.is_offline or self.live.task is not asyncio.current_task():
                return
            self._last_profiles_mono = time.monotonic()
            self._retry_profiles_at = None
            if self.data.profiles_available and self.data.profiles_response == profiles:
                return
            self.async_set_updated_data(
                replace(
                    self.data,
                    active_profile_id=profiles.active,
                    profiles=profiles.profiles,
                    last_profiles_update=dt_util.utcnow(),
                    profiles_available=True,
                )
            )

    async def async_push_status(
        self, status: str, update: str | None, machine: LocalMachine | None = None
    ) -> None:
        """Feed SSE through exactly the same transition and brew logic as polling."""
        async with self._lock:
            if self.live.task is not asyncio.current_task() or self.local_api.versioned is not True:
                return
            self.live.status_received()
            self.local_api.observe_update(update)
            self.local_api.machine = machine
            result = await self._async_apply_status(
                status, time.monotonic(), dt_util.utcnow(), pushed=True
            )
            self.async_set_updated_data(self._with_firmware(result))
            # Buffered events can be stale. Confirm an idle machine via REST before sleep.
            now = time.monotonic()
            needs_refresh = (
                self.local_api.info_due
                or self._auto_sleep_due(now)
                or (self._retry_profiles_at is not None and now >= self._retry_profiles_at)
            )
        if needs_refresh:
            await self.async_refresh()

    async def _async_update_data_locked(self) -> MaroLocalData:
        """Internal serialized poll implementation (protected by self._lock)."""
        prev = self.data
        now_mono = time.monotonic()
        now_dt = dt_util.utcnow()

        try:
            unpinned_snapshot = await self._async_ensure_pinned_before_auth(prev, now_dt)
            if unpinned_snapshot is not None:
                return unpinned_snapshot
            status = await self.local_api.async_get_status()
            if self.local_api.versioned is True:
                if prev and prev.is_offline:
                    self.local_api.invalidate_info()
                await self.local_api.async_refresh_info()
        except MaroLocalAuthError as err:
            self._raise_local_auth_failed(err)
        except MaroLocalCertificateError as err:
            _LOGGER.warning(
                "MARO Model 1 (%s) TLS certificate verification failed (no token sent): %s",
                self.local_api.host,
                err,
            )
            return self._handle_certificate_mismatch(prev, now_dt)
        except MaroLocalConnectionError as err:
            self._consecutive_failures += 1
            cause = err.__cause__ or err
            self._last_error_type = type(cause).__name__
            self._last_error_errno = transport_errno(cause)
            if self._unreachable_since is None:
                self._unreachable_since = now_mono
                self.last_outage = {
                    "started_at": now_dt.isoformat(),
                    "previous_status": prev.status if prev else None,
                    "error": self._last_error_type,
                    "errno": self._last_error_errno,
                }

            # Startup while machine is hard-powered-off (main switch / smart plug):
            # cleanly start in `offline` state instead of failing HA integration setup.
            if prev is None:
                _LOGGER.info(
                    "MARO Model 1 (%s) is unreachable at startup; starting in offline state (%s)",
                    self.local_api.host,
                    transport_error_label(cause),
                )
                self._last_status = "offline"
                self._update_adaptive_interval("offline")
                return MaroLocalData(
                    status="offline",
                    last_status_change=now_dt,
                    last_brew_duration=self._last_brew_duration,
                    session_brew_count=self._session_brew_count,
                )

            if prev.status == "offline":
                _LOGGER.debug(
                    "MARO Model 1 (%s) still offline after %d failed polls (%s)",
                    self.local_api.host,
                    self._consecutive_failures,
                    transport_error_label(cause),
                )
                self._update_adaptive_interval("offline")
                return prev

            elapsed_unreachable = now_mono - self._unreachable_since
            should_go_offline = (
                self._consecutive_failures > LOCAL_TOLERATED_FAILURES
                and elapsed_unreachable >= LOCAL_MIN_OFFLINE_SECONDS
            ) or elapsed_unreachable >= LOCAL_OFFLINE_AFTER_SECONDS

            if not should_go_offline:
                _LOGGER.debug(
                    "Transient connection failure #%d polling MARO Model 1 (%s): %s",
                    self._consecutive_failures,
                    self.local_api.host,
                    err,
                )
                return prev

            self.live.disconnect()
            prev_status = self._last_status
            self._last_status = "offline"
            self._idle_since_mono = None
            self._idle_since_dt = None
            self._brew_started_mono = None
            self._brew_started_profile = None
            self._update_adaptive_interval("offline")
            _LOGGER.warning(
                "MARO Model 1 (%s) unreachable after %d polls (%.0fs); marking offline (last error: %s)",
                self.local_api.host,
                self._consecutive_failures,
                elapsed_unreachable,
                err,
            )
            offline_data = MaroLocalData(
                status="offline",
                active_profile_id=prev.active_profile_id,
                profiles=list(prev.profiles),
                last_status_change=now_dt,
                last_profiles_update=prev.last_profiles_update,
                last_brew_duration=self._last_brew_duration,
                session_brew_count=self._session_brew_count,
            )
            self._handle_status_transition(prev_status, "offline", prev.active_profile_id)
            return offline_data
        except MaroLocalApiError as err:
            self._consecutive_failures += 1
            self._last_error_type = type(err).__name__
            self._last_error_errno = None
            if prev is not None and self._consecutive_failures <= LOCAL_TOLERATED_FAILURES:
                _LOGGER.debug(
                    "Transient API error #%d polling MARO Model 1 (%s): %s",
                    self._consecutive_failures,
                    self.local_api.host,
                    err,
                )
                return prev
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="local_communication_error",
                translation_placeholders={"host": self.local_api.host},
            ) from err

        if self.local_api.versioned is not True:
            self.live.disconnect()
        snapshot = await self._async_apply_status(status, now_mono, now_dt)
        if not snapshot.is_offline:
            self.live.after_poll()
        return snapshot

    def _auto_sleep_due(self, now_mono: float) -> bool:
        return (
            self._idle_since_mono is not None
            and self.auto_sleep_minutes > 0
            and now_mono - self._idle_since_mono >= self.auto_sleep_minutes * 60
        )

    async def _async_apply_status(
        self, status: str, now_mono: float, now_dt: datetime, *, pushed: bool = False
    ) -> MaroLocalData:
        prev = self.data
        self._reset_connection_failures()
        if not self._tls_verified_once or self._cert_reauth_started:
            self._tls_verified_once = True
            self._cert_reauth_started = False
            ir.async_delete_issue(self.hass, DOMAIN, self._cert_mismatch_issue_id())
            self._abort_open_reauth_flows()

        status = self._normalize_status(status)
        prev_status = self._last_status
        status_changed = prev_status is not None and status != prev_status
        last_status_change = (
            now_dt
            if (status_changed or prev is None or prev.last_status_change is None)
            else prev.last_status_change
        )

        # Auto-sleep check: when enabled and machine stays idle/preheated past configured minutes
        if status in LOCAL_AUTO_SLEEP_ELIGIBLE_STATUSES and self.local_api.update_state != "installing":
            if self._idle_since_mono is None:
                self._idle_since_mono = now_mono
                self._idle_since_dt = now_dt
            elif not pushed and self._auto_sleep_due(now_mono):
                _LOGGER.info(
                    "MARO Model 1 (%s) idle for %d min; triggering local auto-sleep",
                    self.local_api.host,
                    self.auto_sleep_minutes,
                )
                try:
                    status = self._normalize_status(await self.local_api.async_sleep())
                    status_changed = prev_status is not None and status != prev_status
                    last_status_change = now_dt
                    self._idle_since_mono = None
                    self._idle_since_dt = None
                except MaroLocalAuthError as err:
                    self._raise_local_auth_failed(err)
                except MaroLocalCertificateError as err:
                    _LOGGER.warning(
                        "MARO Model 1 (%s) TLS certificate error during auto-sleep: %s",
                        self.local_api.host,
                        err,
                    )
                    return self._handle_certificate_mismatch(prev, now_dt)
                except (MaroLocalBusyError, MaroLocalApiError) as err:
                    # Back off 60s before retrying auto-sleep so 409/5xx isn't spammed every poll
                    self._idle_since_mono = now_mono - (self.auto_sleep_minutes * 60) + 60
                    _LOGGER.debug("Auto-sleep skipped on MARO Model 1 (%s): %s", self.local_api.host, err)
        else:
            self._idle_since_mono = None
            self._idle_since_dt = None

        self._last_status = status
        self._update_adaptive_interval(status)

        active_profile_id = prev.active_profile_id if prev else None
        profiles = list(prev.profiles) if prev else []
        last_profiles_update = prev.last_profiles_update if prev else None
        profiles_available = bool(prev and prev.profiles_available)

        # Since firmware 2.2.2 the status names the active profile, so a change on
        # the touchscreen no longer has to wait for the periodic profile read.
        machine = self.local_api.machine if self.local_api.versioned is True else None
        reported = machine.active_profile if machine else None
        profile_changed = reported not in (None, active_profile_id, self._reported_profile_id)
        self._reported_profile_id = reported
        if pushed and profile_changed and self._retry_profiles_at is None:
            # The stream sends the profiles too, but skips an event it cannot decode.
            self._retry_profiles_at = now_mono + 5

        profiles_due = (
            now_mono >= self._retry_profiles_at
            if self._retry_profiles_at is not None
            else now_mono - self._last_profiles_mono >= LOCAL_PROFILES_REFRESH_INTERVAL
        )
        need_profiles = (
            prev is None
            or prev_status == "offline"
            or self._force_profiles_next
            or profiles_due
            or profile_changed
            or (status_changed and status in {"idle", "preheated"})
        )
        if not pushed:
            self._force_profiles_next = False
        if need_profiles and not pushed:
            # A healthy stream can suppress periodic GETs indefinitely. A failed
            # profile read still needs a retry even if no profile ever changes.
            self._retry_profiles_at = now_mono + 30
            try:
                profiles_resp = await self.local_api.async_get_profiles()
                self._retry_profiles_at = None
                profiles_available = True
                active_profile_id = profiles_resp.active
                profiles = profiles_resp.profiles
                last_profiles_update = now_dt
                self._last_profiles_mono = now_mono
            except MaroLocalAuthError as err:
                self._raise_local_auth_failed(err)
            except MaroLocalCertificateError as err:
                _LOGGER.warning(
                    "MARO Model 1 (%s) TLS certificate verification failed during profiles fetch: %s",
                    self.local_api.host,
                    err,
                )
                return self._handle_certificate_mismatch(prev, now_dt)
            except MaroLocalApiError as err:
                # Keep the last diary for diagnostics, but do not offer it as current.
                profiles_available = False
                active_profile_id = None
                if prev is None or prev.profiles_available:
                    _LOGGER.warning(
                        "MARO profile list temporarily unavailable (%s); status is still live, retrying",
                        type(err).__name__,
                    )

        clear_auth_failure(self.hass, self.config_entry.entry_id, source="local")
        # Local brew telemetry: track brewing start -> completion duration & local shot count
        active_prof_obj = LocalProfilesResponse(active=active_profile_id, profiles=profiles).active_profile
        brew_event_to_emit: tuple[str, dict[str, Any]] | None = None
        if status == "brewing" and prev_status != "brewing":
            self._brew_started_mono = now_mono
            self._brew_started_profile = active_prof_obj
            brew_event_to_emit = (
                "brew_started",
                {
                    "profile": active_prof_obj.name if active_prof_obj else None,
                    "coffee": active_prof_obj.coffee if active_prof_obj else None,
                    "roaster": active_prof_obj.roaster if active_prof_obj else None,
                    "mode": active_prof_obj.mode if active_prof_obj else None,
                    "profile_id": active_profile_id,
                },
            )
        elif prev_status == "brewing" and status != "brewing":
            started_mono = self._brew_started_mono
            started_prof = self._brew_started_profile or active_prof_obj
            self._brew_started_mono = None
            self._brew_started_profile = None
            if _brew_completed(status):
                duration_s = round(max(0.0, now_mono - started_mono), 1) if started_mono is not None else None
                if duration_s is not None:
                    self._last_brew_duration = duration_s
                self._session_brew_count += 1
                brew_event_to_emit = (
                    "brew_completed",
                    {
                        "duration_s": duration_s,
                        "profile": started_prof.name if started_prof else None,
                        "coffee": started_prof.coffee if started_prof else None,
                        "roaster": started_prof.roaster if started_prof else None,
                        "mode": started_prof.mode if started_prof else None,
                        "profile_id": started_prof.id if started_prof else active_profile_id,
                    },
                )

        result = MaroLocalData(
            status=status,
            active_profile_id=active_profile_id,
            profiles=profiles,
            last_status_change=last_status_change,
            last_profiles_update=last_profiles_update,
            profiles_available=profiles_available,
            last_brew_duration=self._last_brew_duration,
            session_brew_count=self._session_brew_count,
            idle_since=self._idle_since_dt,
        )
        if status_changed:
            self._handle_status_transition(prev_status, status, active_profile_id)
        if brew_event_to_emit is not None:
            # Schedule after coordinator publishes `result` so automations see updated entity states
            self.hass.loop.call_soon(self._emit_brew_event, *brew_event_to_emit)
        return result

    def set_auto_sleep_minutes(self, minutes: int) -> None:
        """Update auto-sleep timeout and reset any running idle timer to start from now."""
        self.auto_sleep_minutes = max(0, int(minutes))
        if self.auto_sleep_minutes > 0 and self._last_status in LOCAL_AUTO_SLEEP_ELIGIBLE_STATUSES:
            self._idle_since_mono = time.monotonic()
            self._idle_since_dt = dt_util.utcnow()

    async def async_send_action(
        self, action: str, *, morning_guard: Callable[[], bool] | None = None
    ) -> str | None:
        """Send `preheat` or `sleep` to POST /api/action and update coordinator state immediately."""
        async with self._lock:
            now_dt = dt_util.utcnow()
            unpinned_snapshot = await self._async_ensure_pinned_before_auth(self.data, now_dt)
            if unpinned_snapshot is not None:
                self.async_set_updated_data(unpinned_snapshot)
                raise MaroLocalCertificateError(
                    "TLS certificate is not pinned yet; confirm via Repairs or Reconfigure"
                )
            if self._last_status == "unknown":
                if morning_guard is not None:
                    return None
                raise MaroLocalBusyError("Machine status is unknown")
            try:
                # A cached sleeping state can outlive a failed poll or manual wake.
                if morning_guard is not None and (
                    not morning_guard()
                    or self._normalize_status(await self.local_api.async_get_status()) != "sleeping"
                    or not morning_guard()
                ):
                    return None
                new_status = self._normalize_status(await self.local_api.async_send_action(action))
            except MaroLocalAuthError:
                self._record_local_auth_failure()
                self.config_entry.async_start_reauth(self.hass)
                raise
            except MaroLocalCertificateError:
                offline_data = self._handle_certificate_mismatch(self.data, now_dt)
                self.async_set_updated_data(offline_data)
                raise
            except MaroLocalConnectionError as err:
                _LOGGER.debug(
                    "MARO Model 1 (%s) action %s failed (%s)",
                    self.local_api.host,
                    action,
                    transport_error_label(err.__cause__ or err),
                )
                raise
            self._reset_connection_failures()
            prev = self.data
            prev_status = self._last_status
            status_changed = prev_status is not None and new_status != prev_status
            self._last_status = new_status
            now_dt = dt_util.utcnow()
            now_mono = time.monotonic()

            # Reset idle timer on manual preheat/sleep actions
            if new_status in LOCAL_AUTO_SLEEP_ELIGIBLE_STATUSES:
                self._idle_since_mono = now_mono
                self._idle_since_dt = now_dt
            else:
                self._idle_since_mono = None
                self._idle_since_dt = None
            self._update_adaptive_interval(new_status)

            updated = MaroLocalData(
                status=new_status,
                active_profile_id=prev.active_profile_id if prev else None,
                profiles=list(prev.profiles) if prev else [],
                last_status_change=(
                    now_dt
                    if (status_changed or prev is None or prev.last_status_change is None)
                    else prev.last_status_change
                ),
                last_profiles_update=prev.last_profiles_update if prev else None,
                profiles_available=bool(prev and prev.profiles_available),
                last_brew_duration=self._last_brew_duration,
                session_brew_count=self._session_brew_count,
                idle_since=self._idle_since_dt,
            )
            self.async_set_updated_data(self._with_firmware(updated))
            if status_changed:
                self._handle_status_transition(prev_status, new_status, updated.active_profile_id)
            return new_status

    async def async_preheat(self) -> str:
        """Wake the machine and start preheating."""
        return await self.async_send_action(LOCAL_ACTION_PREHEAT)

    async def async_sleep(self) -> str:
        """Send the machine to sleep."""
        return await self.async_send_action(LOCAL_ACTION_SLEEP)

    async def async_set_cup_tray(self, temperature: float) -> str:
        """Set the cup tray target temperature in °C and update coordinator state immediately."""
        async with self._lock:
            now_dt = dt_util.utcnow()
            unpinned_snapshot = await self._async_ensure_pinned_before_auth(self.data, now_dt)
            if unpinned_snapshot is not None:
                self.async_set_updated_data(unpinned_snapshot)
                raise MaroLocalCertificateError(
                    "TLS certificate is not pinned yet; confirm via Repairs or Reconfigure"
                )
            if self._last_status == "unknown":
                raise MaroLocalBusyError("Machine status is unknown")
            try:
                status = await self.local_api.async_set_cup_tray(round(temperature))
            except MaroLocalAuthError:
                self._record_local_auth_failure()
                self.config_entry.async_start_reauth(self.hass)
                raise
            except MaroLocalCertificateError:
                offline_data = self._handle_certificate_mismatch(self.data, now_dt)
                self.async_set_updated_data(offline_data)
                raise
            if self._idle_since_mono is not None:
                # Active user interaction resets auto-sleep countdown
                self._idle_since_mono = time.monotonic()
                self._idle_since_dt = dt_util.utcnow()
            # The answer can be the first to show that a brew started or ended.
            result = await self._async_apply_status(
                status, time.monotonic(), dt_util.utcnow(), pushed=True
            )
            self.async_set_updated_data(self._with_firmware(result))
            return result.status

    async def async_select_profile(self, profile_id: str) -> LocalProfilesResponse:
        """Select a brew profile via POST /api/profiles and update coordinator state immediately."""
        async with self._lock:
            now_dt = dt_util.utcnow()
            unpinned_snapshot = await self._async_ensure_pinned_before_auth(self.data, now_dt)
            if unpinned_snapshot is not None:
                self.async_set_updated_data(unpinned_snapshot)
                raise MaroLocalCertificateError(
                    "TLS certificate is not pinned yet; confirm via Repairs or Reconfigure"
                )
            try:
                if self._last_status == "unknown":
                    raise MaroLocalBusyError("Machine status is unknown")
                profiles_resp = await self.local_api.async_select_profile(profile_id)
            except MaroLocalAuthError:
                self._record_local_auth_failure()
                self.config_entry.async_start_reauth(self.hass)
                raise
            except MaroLocalCertificateError:
                offline_data = self._handle_certificate_mismatch(self.data, now_dt)
                self.async_set_updated_data(offline_data)
                raise
            self._reset_connection_failures()
            prev = self.data
            now_dt = dt_util.utcnow()
            now_mono = time.monotonic()
            self._last_profiles_mono = now_mono
            self._retry_profiles_at = None
            self._reported_profile_id = profiles_resp.active
            if prev and prev.status in LOCAL_AUTO_SLEEP_ELIGIBLE_STATUSES:
                # Active user interaction resets auto-sleep countdown
                self._idle_since_mono = now_mono
                self._idle_since_dt = now_dt

            updated = MaroLocalData(
                status=prev.status if prev else (self._last_status or "idle"),
                active_profile_id=profiles_resp.active,
                profiles=profiles_resp.profiles,
                last_status_change=prev.last_status_change if prev else now_dt,
                last_profiles_update=now_dt,
                profiles_available=True,
                last_brew_duration=self._last_brew_duration,
                session_brew_count=self._session_brew_count,
                idle_since=self._idle_since_dt,
            )
            self.async_set_updated_data(self._with_firmware(updated))
            return profiles_resp

    async def async_refresh_all(self) -> None:
        """Force immediate refresh of both local status and profiles."""
        self._force_profiles_next = True
        await self.async_refresh()


@dataclass(slots=True)
class MaroCoordinatorData:
    """Snapshot of all MARO Cloud state managed by the coordinator."""

    claims: AccountClaims = field(default_factory=AccountClaims)
    display_name: str = ""
    machine_ids: list[str] = field(default_factory=list)
    machine_stats: dict[str, dict[str, Any]] = field(default_factory=dict)
    latest_shot: dict[str, Any] | None = None
    latest_shot_analytics: ShotAnalytics | None = None
    latest_shot_timestamp: datetime | None = None
    recent_shots: list[dict[str, Any]] = field(default_factory=list)
    total_shots_library: int = 0
    shot_stats: dict[str, Any] = field(default_factory=dict)
    maro_year: dict[str, Any] | None = None
    coffees: list[dict[str, Any]] = field(default_factory=list)
    roasters: list[dict[str, Any]] = field(default_factory=list)
    changelog: list[str] = field(default_factory=list)
    home_changelog: list[str] = field(default_factory=list)
    latest_changelog_version: str | None = None
    latest_changelog_notes: str = ""
    events: list[dict[str, Any]] = field(default_factory=list)
    latest_video: dict[str, Any] | None = None
    forum_posts: list[dict[str, Any]] = field(default_factory=list)
    typical_first_shot: dict[str, Any] | None = None


class MaroDataUpdateCoordinator(DataUpdateCoordinator[MaroCoordinatorData]):
    """Coordinate optional MARO Cloud polling, caching, and hybrid local integration."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        auth: MaroAuthClient | None,
        api: MaroApiClient | None,
        local_coordinator: MaroLocalCoordinator | None = None,
    ) -> None:
        """Initialize the MARO coordinator (Local-only, Cloud-only, or Hybrid)."""
        self.morning: MorningPlan | None = None
        self.cloud_configured = auth is not None and api is not None
        self.cloud_enabled = self.cloud_configured and not config_entry.data.get(CONF_CLOUD_PAUSED)
        self._cloud_lock = asyncio.Lock()
        if api is not None:
            api.paused = not self.cloud_enabled
        self.local_coordinator: MaroLocalCoordinator | None = local_coordinator
        self.local_api: MaroLocalApiClient | None = (
            local_coordinator.local_api if local_coordinator is not None else None
        )

        scan_interval = max(
            MIN_SCAN_INTERVAL,
            int(config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
        )
        self._cloud_interval = timedelta(seconds=scan_interval)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{config_entry.entry_id}",
            update_interval=self._cloud_interval if self.cloud_enabled else None,
            always_update=False,
        )
        self.auth = auth
        self.api = api
        self.last_options: dict[str, Any] = dict(config_entry.options)

        self._stats_interval_s = max(
            MIN_STATS_SCAN_INTERVAL,
            int(config_entry.options.get(CONF_STATS_SCAN_INTERVAL, DEFAULT_STATS_SCAN_INTERVAL)),
        )
        self._last_poll_mono: float = float("-inf")
        self._last_medium_update: float = float("-inf")
        self._last_slow_update: float = float("-inf")
        self._last_catalog_update: float = float("-inf")
        self._last_manual_force_mono: float = float("-inf")
        self._smart_plug_off_since: float | None = None
        self._local_asleep_since: float | None = None
        self._last_seen_shot_id: str | None = None
        self._shot_stats_date: date | None = None
        self._initialized: bool = False
        self._force_next_refresh: bool = False
        self._pending_shot_refresh: bool = False
        self._display_name_override: str | None = None
        self._selected_shot_id: str | None = None
        self._post_brew_unsubs: list[CALLBACK_TYPE] = []

        # Runtime maintenance thresholds (updatable via Number entities or Options)
        self.backflush_threshold: int = int(
            config_entry.options.get(CONF_BACKFLUSH_THRESHOLD, DEFAULT_BACKFLUSH_THRESHOLD)
        )
        self.descale_threshold: int = int(
            config_entry.options.get(CONF_DESCALE_THRESHOLD, DEFAULT_DESCALE_THRESHOLD)
        )

        # In-memory LRU caches so 10 Hz curves never bloat HA Recorder DB
        self._shot_detail_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._profile_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._cached_coffees: list[dict[str, Any]] = []
        self._cached_roasters: list[dict[str, Any]] = []

        if not self.cloud_enabled:
            self.data = MaroCoordinatorData()

    @property
    def local_enabled(self) -> bool:
        """Return True when the Firmware 2.2+ Local REST API is configured."""
        return self.local_coordinator is not None

    @property
    def cloud_available(self) -> bool:
        """Distinguish a paused account, an outage and a successful sync."""
        return self.cloud_enabled and self._initialized and self.last_update_success

    async def async_set_cloud_enabled(self, enabled: bool) -> None:
        """Change only this entry's Home Assistant cloud sync. Keep LAN and learning live."""
        async with self._cloud_lock:
            entry = self.config_entry
            if entry.state is not ConfigEntryState.LOADED or entry.runtime_data is not self:
                raise HomeAssistantError("MARO entry changed")
            if not self.cloud_configured or self.api is None:
                raise HomeAssistantError("Connect MARO Home in Reconfigure first")
            if enabled == self.cloud_enabled:
                return
            self.hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_CLOUD_PAUSED: not enabled}
            )
            self.cloud_enabled = enabled
            self.api.paused = not enabled
            self.update_interval = self._cloud_interval if enabled else None
            self.cancel_pending_tasks()
            self._initialized = False
            self._pending_shot_refresh = self._force_next_refresh = False
            self._shot_stats_date = self._last_seen_shot_id = self._selected_shot_id = None
            self._shot_detail_cache.clear()
            self._profile_cache.clear()
            self._cached_coffees = []
            self._cached_roasters = []
            self.invalidate_catalog_cache()
            self.async_set_updated_data(MaroCoordinatorData())
        if enabled:
            await self.async_refresh()

    @property
    def local_host(self) -> str | None:
        """Return the configured local host/IP if local API is enabled."""
        if self.local_api is not None:
            return self.local_api.host
        raw = self.config_entry.data.get(CONF_LOCAL_HOST)
        return str(raw) if raw else None

    @property
    def local_data(self) -> MaroLocalData | None:
        """Return latest local coordinator snapshot if local API is enabled."""
        if self.local_coordinator is None:
            return None
        return self.local_coordinator.data

    @property
    def write_actions_enabled(self) -> bool:
        """Return True only when the user explicitly opted into admin cloud write actions."""
        return bool(self.config_entry.options.get(CONF_ENABLE_WRITE_ACTIONS, False))

    @property
    def smart_plug_switch_entity(self) -> str | None:
        """Return optional user-configured smart plug switch entity ID."""
        return self.config_entry.options.get(CONF_SMART_PLUG_SWITCH)

    @property
    def smart_plug_power_entity(self) -> str | None:
        """Return optional user-configured smart plug power sensor entity ID."""
        return self.config_entry.options.get(CONF_SMART_PLUG_POWER)

    def _cloud_account_label(self) -> str:
        """Return the MARO Home Cloud email or display name for clear error reporting."""
        if self.auth is not None:
            if self.auth.email:
                return self.auth.email
            claims = self.auth.claims
            if claims.email:
                return claims.email
            if claims.display_name:
                return claims.display_name
        return (
            str(self.config_entry.data.get(CONF_EMAIL) or "").strip()
            or str(self.config_entry.data.get(CONF_DISPLAY_NAME) or "").strip()
            or "MARO Home account"
        )

    def _raise_cloud_auth_failed(self, err: Exception) -> NoReturn:
        """Record structured MARO Home Cloud auth failure details and trigger HA reauth."""
        account = self._cloud_account_label()
        local_host = self.local_host or ""
        code, reason = classify_auth_error(err)
        record_auth_failure(
            self.hass,
            self.config_entry.entry_id,
            source="cloud",
            account=account,
            host=local_host,
            code=code,
            reason=reason,
        )
        local_note = f" (Local API {local_host} is unaffected)" if local_host else ""
        raise ConfigEntryAuthFailed(
            f"MARO Home Cloud ({account}) authentication failed{local_note}: {reason}"
        ) from err

    @property
    def selected_shot_id(self) -> str | None:
        """Return currently selected shot ID (defaults to latest shot)."""
        if self.data and self.data.recent_shots:
            ids = [str(s["shotId"]).strip() for s in self.data.recent_shots if s.get("shotId")]
            if self._selected_shot_id in ids:
                return self._selected_shot_id
            if ids:
                return ids[0]
        if self.data and self.data.latest_shot:
            return self.data.latest_shot.get("shotId")
        return None

    def set_selected_shot_id(self, shot_id: str | None) -> None:
        """Set the currently inspected shot ID and notify listeners."""
        latest = self.data.latest_shot if self.data else None
        # Selecting the current shot resumes following subsequent brews.
        self._selected_shot_id = None if latest and latest.get("shotId") == shot_id else shot_id
        self.async_update_listeners()

    def set_display_name_local(self, new_name: str) -> None:
        """Immediately reflect a display name change in coordinator data."""
        self._display_name_override = new_name
        if self.data:
            self.data.display_name = new_name
            self.async_update_listeners()

    def clear_display_name_override(self) -> None:
        """The next update should use the freshly obtained account claims."""
        self._display_name_override = None

    def cancel_pending_tasks(self) -> None:
        """Cancel any scheduled post-brew cloud sync timers (called on entry unload)."""
        while self._post_brew_unsubs:
            unsub = self._post_brew_unsubs.pop()
            unsub()

    def schedule_post_brew_cloud_sync(self) -> None:
        """Schedule delayed cloud new-shot checks after local status exits `brewing`."""
        if not self.cloud_enabled or self.api is None:
            return

        self.cancel_pending_tasks()
        shot_id_before = self._last_seen_shot_id
        _LOGGER.debug(
            "Local brew finished; scheduling cloud shot sync checks in %s seconds",
            POST_BREW_CLOUD_SYNC_DELAYS,
        )

        async def _on_timer(_now: datetime) -> None:
            if self._last_seen_shot_id == shot_id_before:
                await self.async_check_for_new_shot()

        for delay in POST_BREW_CLOUD_SYNC_DELAYS:
            unsub = async_call_later(self.hass, delay, _on_timer)
            self._post_brew_unsubs.append(unsub)

    async def async_force_refresh(
        self,
        *,
        include_medium: bool = True,
        include_slow: bool = False,
        bypass_cooldown: bool = False,
    ) -> None:
        """Force immediate refresh of local API and/or cloud API."""
        if self.local_coordinator is not None:
            await self.local_coordinator.async_refresh_all()

        if not self.cloud_enabled:
            return

        now = time.monotonic()
        if bypass_cooldown or (now - self._last_manual_force_mono) >= MANUAL_REFRESH_COOLDOWN_SECONDS:
            self._force_next_refresh = True
            if not bypass_cooldown:
                self._last_manual_force_mono = now
        else:
            _LOGGER.debug("Manual force-refresh cooldown active; performing cached refresh instead")
            self._pending_shot_refresh = True
        if include_medium:
            self._last_medium_update = float("-inf")
        if include_slow:
            self._last_slow_update = float("-inf")
        await self.async_refresh()

    async def async_check_for_new_shot(self) -> bool:
        """Lightweight single-call cloud probe for post-brew sync & GbS/automations.

        Checks only the newest shot metadata (`pageSize=1`) and triggers a full
        coordinator refresh solely when a new `shotId` actually appeared.
        """
        if not self.cloud_enabled or self.api is None:
            return False
        raw_backoff = getattr(self.api, "rate_limited_remaining", 0.0)
        if isinstance(raw_backoff, (int, float)) and raw_backoff > 0:
            return False
        try:
            probe_page = await self.api.async_get_shots_list(
                page=1,
                page_size=1,
                force_refresh=False,
            )
        except MaroApiRateLimitError as err:
            _LOGGER.warning("MARO rate limit reached during shot check: %s", err)
            return False
        except MaroApiAuthError as err:
            self._raise_cloud_auth_failed(err)
        except MaroApiError as err:
            _LOGGER.debug("Lightweight MARO new-shot probe failed: %s", err)
            return False

        if not self.cloud_enabled:
            return False
        shots = probe_page.get("shots", [])
        top_id = str(shots[0].get("shotId") or "") if shots and isinstance(shots[0], dict) else ""
        if top_id and top_id != self._last_seen_shot_id:
            self._pending_shot_refresh = True
            await self.async_refresh()
            return True
        return False

    def invalidate_catalog_cache(self) -> None:
        """Invalidate lazy coffees/roasters catalog cache."""
        self._last_catalog_update = float("-inf")

    async def async_get_catalog_cached(
        self, *, force: bool = False
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Lazily fetch coffees & roasters on demand with a 24h cache."""
        if not self.cloud_enabled or self.api is None:
            return [], []
        now = time.monotonic()
        if (
            not force
            and (now - self._last_catalog_update) < SLOW_TIER_INTERVAL.total_seconds()
            and (self._cached_coffees or self._cached_roasters)
        ):
            return self._cached_coffees, self._cached_roasters

        coffees = await self.api.async_get_coffees()
        roasters = await self.api.async_get_roasters()
        self._cached_coffees = coffees
        self._cached_roasters = roasters
        self._last_catalog_update = now
        if self.data is not None:
            self.data.coffees = coffees
            self.data.roasters = roasters
        return coffees, roasters

    def _should_skip_poll_for_smart_plug(self, now: float) -> bool:
        """Throttle cloud polling to 1h heartbeat while Smart Plug is OFF or local machine sleeps."""
        sw_entity = self.smart_plug_switch_entity
        if sw_entity:
            state = self.hass.states.get(sw_entity)
            if state is not None and state.state == STATE_OFF:
                if self._smart_plug_off_since is None:
                    self._smart_plug_off_since = now
                if (now - self._smart_plug_off_since) <= SMART_PLUG_OFF_GRACE_SECONDS:
                    return False
                return (now - self._last_poll_mono) < SMART_PLUG_OFF_POLL_INTERVAL
        self._smart_plug_off_since = None

        # Hybrid optimization: throttle cloud polling ONLY when local API confirms machine
        # is actively sleeping or shutting down (never on `offline`, e.g. stale IP).
        if (
            self.local_coordinator is not None
            and self.local_coordinator.last_update_success
            and self.local_coordinator.data is not None
            and self.local_coordinator.data.status in LOCAL_SLEEP_THROTTLE_STATUSES
        ):
            if self._local_asleep_since is None:
                self._local_asleep_since = now
            if (now - self._local_asleep_since) <= LOCAL_SLEEP_CLOUD_GRACE_SECONDS:
                return False
            return (now - self._last_poll_mono) < SMART_PLUG_OFF_POLL_INTERVAL
        self._local_asleep_since = None
        return False

    async def async_get_shot_detail_cached(
        self,
        shot_id: str,
        *,
        shared: bool = False,
        force: bool = False,
    ) -> dict[str, Any]:
        """Fetch full 10 Hz shot data with LRU caching."""
        if not self.cloud_enabled or self.api is None:
            return {}
        # Fast path: latest shot already includes full curves
        if (
            not force
            and not shared
            and self.data
            and self.data.latest_shot
            and self.data.latest_shot.get("shotId") == shot_id
            and self.data.latest_shot.get("pressure")
        ):
            return self.data.latest_shot

        cache_key = f"{'shared:' if shared else ''}{shot_id}"
        if not force and cache_key in self._shot_detail_cache:
            self._shot_detail_cache.move_to_end(cache_key)
            return self._shot_detail_cache[cache_key]

        detail = (
            await self.api.async_get_shared_shot(shot_id)
            if shared
            else await self.api.async_get_shot_detail(shot_id)
        )
        if detail:
            self._shot_detail_cache[cache_key] = detail
            self._shot_detail_cache.move_to_end(cache_key)
            while len(self._shot_detail_cache) > SHOT_DETAIL_CACHE_SIZE:
                self._shot_detail_cache.popitem(last=False)
        return detail

    async def async_get_profile_cached(self, shot_id: str, *, force: bool = False) -> dict[str, Any]:
        """Fetch recipe/profile template with LRU caching."""
        if not self.cloud_enabled or self.api is None:
            return {}
        if not force and shot_id in self._profile_cache:
            self._profile_cache.move_to_end(shot_id)
            return self._profile_cache[shot_id]
        profile = await self.api.async_get_profile_template(shot_id)
        if profile:
            self._profile_cache[shot_id] = profile
            self._profile_cache.move_to_end(shot_id)
            while len(self._profile_cache) > SHOT_DETAIL_CACHE_SIZE:
                self._profile_cache.popitem(last=False)
        return profile

    def invalidate_shot_cache(self, shot_id: str) -> None:
        """Remove a shot from local detail caches (e.g. after delete/share change)."""
        self._shot_detail_cache.pop(shot_id, None)
        self._shot_detail_cache.pop(f"shared:{shot_id}", None)
        self._profile_cache.pop(shot_id, None)

    def apply_shot_flags(self, shot_id: str, **flags: bool) -> None:
        """Invalidate both caches and only patch the shot that the cloud accepted."""
        self.invalidate_shot_cache(shot_id)
        if not self.data:
            return
        changed = False
        if self.data.latest_shot and self.data.latest_shot.get("shotId") == shot_id:
            self.data.latest_shot = {**self.data.latest_shot, **flags}
            changed = True
        if any(shot.get("shotId") == shot_id for shot in self.data.recent_shots):
            self.data.recent_shots = [
                {**shot, **flags} if shot.get("shotId") == shot_id else shot
                for shot in self.data.recent_shots
            ]
            changed = True
        if changed:
            self.async_update_listeners()

    async def async_set_recipe(self, shot_id: str, mark: bool, *, auto_share: bool) -> None:
        """Commit each successful PATCH separately, including partial successes."""
        if not self.cloud_enabled or self.api is None:
            raise HomeAssistantError("MARO Home Cloud is not connected")
        try:
            await self.api.async_set_shot_recipe(shot_id, mark)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to update recipe flag for {shot_id}: {err}") from err
        self.apply_shot_flags(shot_id, markedAsRecipe=mark)
        try:
            if mark and auto_share:
                await self.api.async_set_shot_shared(shot_id, True)
                self.apply_shot_flags(shot_id, shared=True)
        except MaroApiError as err:
            raise HomeAssistantError(
                f"Shot {shot_id} was marked as a recipe, but sharing failed: {err}"
            ) from err
        finally:
            await self.async_force_refresh(
                include_medium=False, include_slow=False, bypass_cooldown=True
            )

    def _merge_machine_stats(
        self,
        claims: AccountClaims,
        stats_list: list[dict[str, Any]],
    ) -> tuple[list[str], dict[str, dict[str, Any]]]:
        """Build ordered machine IDs and machine stats map from claims + /api/v1/stats."""
        machine_ids: list[str] = list(claims.machine_ids)
        for stored_mid in self.config_entry.data.get(CONF_MACHINE_IDS, []):
            if stored_mid and stored_mid not in machine_ids:
                machine_ids.append(stored_mid)

        machine_stats: dict[str, dict[str, Any]] = {}
        for idx, entry in enumerate(stats_list):
            mid = str(entry.get("machineId") or "").strip()
            if not mid and idx < len(machine_ids):
                mid = machine_ids[idx]
            if not mid:
                mid = f"model1_{idx + 1}"
            if mid not in machine_ids:
                machine_ids.append(mid)
            machine_stats[mid] = entry
        return machine_ids, machine_stats

    async def _async_update_data(self) -> MaroCoordinatorData:
        # Finish a poll before clearing its state so a late response cannot
        # republish shots or fire a new-shot event after pausing.
        async with self._cloud_lock:
            return await self._async_poll_cloud()

    async def _async_poll_cloud(self) -> MaroCoordinatorData:
        """Fetch MARO Cloud state using server-friendly two-stage change detection."""
        prev = self.data or MaroCoordinatorData()
        if not self.cloud_enabled or self.api is None or self.auth is None:
            return prev

        # Respect active HTTP 429 Retry-After backoff
        raw_backoff = getattr(self.api, "rate_limited_remaining", 0.0)
        remaining_backoff = float(raw_backoff) if isinstance(raw_backoff, (int, float)) else 0.0
        if self._initialized and remaining_backoff > 0:
            _LOGGER.debug(
                "Skipping MARO API poll during HTTP 429 Retry-After backoff (%.0fs remaining)",
                remaining_backoff,
            )
            return prev

        force = self._force_next_refresh
        self._force_next_refresh = False
        pending_full = self._pending_shot_refresh
        self._pending_shot_refresh = False
        now = time.monotonic()
        today = dt_util.now().date()
        # A day change or pending retry must also advance a sleeping machine's stats.
        if (
            self._initialized
            and not force
            and not pending_full
            and self._shot_stats_date == today
            and self._should_skip_poll_for_smart_plug(now)
        ):
            _LOGGER.debug("MARO machine is off/sleeping; skipping scheduled cloud poll")
            return prev

        claims = self.auth.claims
        medium_due = not self._initialized or force or (now - self._last_medium_update) >= self._stats_interval_s

        machine_ids = list(prev.machine_ids)
        machine_stats = dict(prev.machine_stats)
        latest_shot = prev.latest_shot
        latest_analytics = prev.latest_shot_analytics
        latest_ts = prev.latest_shot_timestamp
        recent_shots = list(prev.recent_shots)
        total_shots_library = prev.total_shots_library
        shot_stats = prev.shot_stats
        stats_rate_limited = False
        current_shot_id = self._last_seen_shot_id

        try:
            need_full_shot_fetch = not self._initialized or force or pending_full
            if not need_full_shot_fetch:
                # Stage 1: Single lightweight metadata probe (no 10 Hz curves, no cache-busting)
                probe_page = await self.api.async_get_shots_list(
                    page=1,
                    page_size=1,
                    force_refresh=False,
                )
                probe_shots = probe_page.get("shots", [])
                probe_top = probe_shots[0] if probe_shots and isinstance(probe_shots[0], dict) else None
                probe_shot_id = str(probe_top.get("shotId") or "") if probe_top else None
                probe_total = int(probe_page.get("totalCount") or len(probe_shots))

                shot_changed = bool(probe_shot_id and probe_shot_id != self._last_seen_shot_id)
                shots_cleared = probe_shot_id is None and prev.latest_shot is not None
                meta_changed = (
                    probe_total != prev.total_shots_library
                    or (
                        probe_top is not None
                        and prev.latest_shot is not None
                        and (
                            bool(probe_top.get("shared")) != bool(prev.latest_shot.get("shared"))
                            or bool(probe_top.get("markedAsRecipe"))
                            != bool(prev.latest_shot.get("markedAsRecipe"))
                        )
                    )
                )
                need_full_shot_fetch = shot_changed or shots_cleared or meta_changed

            if need_full_shot_fetch:
                # Stage 2: Fetch full 10 Hz shot curves, recent list & lifetime machine stats
                stats_list = await self.api.async_get_stats()
                latest_shot = await self.api.async_get_latest_shot(force_refresh=force)
                shots_page = await self.api.async_get_shots_list(
                    page=1,
                    page_size=RECENT_SHOTS_LIMIT,
                    force_refresh=force,
                )
                machine_ids, machine_stats = self._merge_machine_stats(claims, stats_list)
                recent_shots = shots_page.get("shots", [])
                total_shots_library = int(shots_page.get("totalCount") or len(recent_shots))

                # Reconcile markedAsRecipe & shared onto latest_shot (shots/latest omits markedAsRecipe)
                if latest_shot:
                    latest_id = latest_shot.get("shotId")
                    for listed in recent_shots:
                        if listed.get("shotId") == latest_id:
                            if "markedAsRecipe" in listed and "markedAsRecipe" not in latest_shot:
                                latest_shot["markedAsRecipe"] = bool(listed["markedAsRecipe"])
                            if "shared" in listed and "shared" not in latest_shot:
                                latest_shot["shared"] = bool(listed["shared"])
                            break
                    latest_shot.setdefault("markedAsRecipe", False)
                    latest_shot.setdefault("shared", False)

                latest_analytics = analyze_shot(latest_shot) if latest_shot else None
                latest_ts = (
                    parse_maro_timestamp(latest_shot.get("date"), latest_shot.get("diaryId"))
                    if latest_shot
                    else None
                )

                current_shot_id = latest_shot.get("shotId") if latest_shot else None
                if current_shot_id != self._last_seen_shot_id or total_shots_library != prev.total_shots_library:
                    self._shot_stats_date = None
                self._last_medium_update = now
            elif medium_due:
                # Unchanged shots: only refresh lightweight machine lifetime stats on medium tier (1h)
                stats_list = await self.api.async_get_stats()
                machine_ids, machine_stats = self._merge_machine_stats(claims, stats_list)
                self._last_medium_update = now

            # Retry failed stats even if the lightweight probe found no changes.
            if force or self._shot_stats_date != today:
                self._shot_stats_date = None
                try:
                    refreshed = await self.api.async_get_shot_stats(
                        start_date=today - timedelta(days=29), end_date=today, force_refresh=force
                    )
                    if not refreshed and not total_shots_library:
                        refreshed = {"daily": []}
                    if not isinstance(refreshed.get("daily"), list):
                        raise MaroApiError("Missing daily shot statistics")
                    shot_stats = refreshed
                    self._shot_stats_date = today
                except MaroApiAuthError:
                    raise
                except MaroApiRateLimitError as err:
                    stats_rate_limited = True
                    _LOGGER.warning("Rate limited refreshing /api/v1/shotStat: %s", err)
                except MaroApiError as err:
                    _LOGGER.warning("Failed to refresh MARO /api/v1/shotStat: %s", err)

            self._last_poll_mono = now
        except MaroApiAuthError as err:
            self._raise_cloud_auth_failed(err)
        except MaroApiRateLimitError as err:
            if self._initialized:
                _LOGGER.warning("MARO API rate limited (429); backing off: %s", err)
                return prev
            raise UpdateFailed(f"MARO Home API rate limited: {err}") from err
        except MaroApiError as err:
            raise UpdateFailed(f"Error communicating with MARO Home API: {err}") from err

        # Slow tier (24h): only actively used endpoints (firmware changelog & latest video)
        # Coffees/roasters and maro_year are loaded lazily on demand when opened in UI.
        changelog = prev.changelog
        latest_cl_ver = prev.latest_changelog_version
        latest_cl_notes = prev.latest_changelog_notes
        latest_video = prev.latest_video

        if not stats_rate_limited and (
            (now - self._last_slow_update) >= SLOW_TIER_INTERVAL.total_seconds() or not self._initialized
        ):
            slow_results = await self._async_fetch_slow_tier()
            changelog = slow_results.get("changelog", changelog)
            latest_cl_ver, latest_cl_notes = extract_latest_changelog_version(changelog)
            latest_video = slow_results.get("latest_video", latest_video)
            self._last_slow_update = now

        if need_full_shot_fetch:
            # The newest-first list can lead /latest by one poll. Only rows
            # *below* the old latest are known predecessors (e.g. after deletion).
            previous_ids = [s.get("shotId") for s in prev.recent_shots]
            predecessors = (
                previous_ids[previous_ids.index(self._last_seen_shot_id) + 1 :]
                if self._last_seen_shot_id and self._last_seen_shot_id in previous_ids
                else []
            )
            if (
                self._initialized
                and current_shot_id
                and current_shot_id != self._last_seen_shot_id
                and current_shot_id not in predecessors
            ):
                self._fire_new_shot_event(latest_shot, latest_analytics)
            self._last_seen_shot_id = current_shot_id
            if self._selected_shot_id and not any(
                s.get("shotId") == self._selected_shot_id for s in recent_shots
            ):
                self._selected_shot_id = None
        # A request above may have refreshed the token.
        claims = self.auth.claims
        self._initialized = True
        clear_auth_failure(self.hass, self.config_entry.entry_id, source="cloud")

        display_name = (
            self._display_name_override
            or claims.display_name
            or self.config_entry.data.get(CONF_DISPLAY_NAME, "")
        )

        return MaroCoordinatorData(
            claims=claims,
            display_name=display_name,
            machine_ids=machine_ids,
            machine_stats=machine_stats,
            latest_shot=latest_shot,
            latest_shot_analytics=latest_analytics,
            latest_shot_timestamp=latest_ts,
            recent_shots=recent_shots,
            total_shots_library=total_shots_library,
            shot_stats=shot_stats,
            maro_year=prev.maro_year,
            coffees=self._cached_coffees or prev.coffees,
            roasters=self._cached_roasters or prev.roasters,
            changelog=changelog,
            home_changelog=prev.home_changelog,
            latest_changelog_version=latest_cl_ver,
            latest_changelog_notes=latest_cl_notes,
            events=prev.events,
            latest_video=latest_video,
            forum_posts=prev.forum_posts,
            typical_first_shot=compute_typical_first_shot_time(
                recent_shots,
                local_tz=dt_util.get_default_time_zone(),
            ),
        )

    async def _async_fetch_slow_tier(self) -> dict[str, Any]:
        """Fetch slow-changing endpoints backing active sensors (every 24h)."""
        if self.api is None:
            return {}
        result: dict[str, Any] = {}
        tasks = {
            "changelog": self.api.async_get_changelog,
            "latest_video": self.api.async_get_latest_video,
        }
        for key, coro_fn in tasks.items():
            try:
                result[key] = await coro_fn()
            except MaroApiError as err:
                _LOGGER.debug("Slow-tier MARO fetch '%s' skipped: %s", key, err)
        return result

    def _fire_new_shot_event(
        self,
        shot: dict[str, Any] | None,
        analytics: ShotAnalytics | None,
    ) -> None:
        """Fire `maro_model_1_new_shot` on the HA event bus for automations & blueprints."""
        if not shot:
            return
        shot_id = str(shot.get("shotId") or "")
        roaster = (shot.get("roaster") or {}).get("name") if isinstance(shot.get("roaster"), dict) else ""
        coffee = (shot.get("coffee") or {}).get("name") if isinstance(shot.get("coffee"), dict) else ""
        profile = (shot.get("profile") or {}).get("name") if isinstance(shot.get("profile"), dict) else ""
        ui_mode = UI_MODE_LABELS.get(int(shot.get("ui_mode", 0)), "explorer")

        raw_dose = shot.get("dose")
        raw_yield = shot.get("yield")
        raw_duration = shot.get("duration")
        share_url = (
            self.api.build_share_url(shot_id)
            if self.api is not None and shot.get("shared") and shot_id
            else None
        )
        payload: dict[str, Any] = {
            "entry_id": self.config_entry.entry_id,
            "shot_id": shot_id,
            "machine_id": shot.get("machineId", ""),
            "roaster": roaster or "",
            "coffee": coffee or "",
            "profile": profile or "",
            "ui_mode": ui_mode,
            "dose_g": raw_dose if raw_dose is not None else (analytics.dose_g if analytics else None),
            "yield_g": raw_yield if raw_yield is not None else (analytics.yield_g if analytics else None),
            "duration_s": raw_duration if raw_duration is not None else (analytics.duration_s if analytics else None),
            "brew_temp_c": shot.get("brew_temp"),
            "grind_size": shot.get("grind_size"),
            "share_url": share_url,
        }
        if analytics:
            payload.update(
                {
                    "brew_ratio": analytics.brew_ratio,
                    "ratio_category": analytics.ratio_category,
                    "first_drip_s": analytics.first_drip_s,
                    "peak_pressure_bar": analytics.peak_pressure_bar,
                    "peak_flow_gs": analytics.peak_flow_gs,
                    "grind_feedback": analytics.grind_feedback_label,
                    "grind_feedback_score": analytics.grind_feedback_score,
                    "channeling_score": analytics.channeling_score,
                    "channeling_level": analytics.channeling_level,
                    "channeling_suspected": analytics.channeling_suspected,
                    "target_match": analytics.target_match,
                    "summary_de": analytics.summary_de,
                    "summary_en": analytics.summary_en,
                }
            )
        _LOGGER.debug("Firing %s for shot %s", EVENT_NEW_SHOT, shot_id)
        self.hass.bus.async_fire(EVENT_NEW_SHOT, payload)

    def get_today_stats(self) -> tuple[int, float, float]:
        """Extract today's (shots, dose_g, yield_ml) from shotStat.daily."""
        if not self.data or not self.data.shot_stats:
            return 0, 0.0, 0.0
        today_str = dt_util.now().date().isoformat()
        for row in self.data.shot_stats.get("daily") or []:
            if isinstance(row, dict) and str(row.get("date", "")).startswith(today_str):
                return (
                    int(row.get("recordCount") or 0),
                    round(float(row.get("totalDose") or 0.0), 1),
                    round(float(row.get("totalOutput") or 0.0), 1),
                )
        return 0, 0.0, 0.0

    def get_30d_totals(self) -> tuple[int, float, float]:
        """Aggregate total (shots, dose_g, yield_ml) across shotStat.daily."""
        if not self.data or not self.data.shot_stats:
            return 0, 0.0, 0.0
        shots = 0
        dose = 0.0
        output = 0.0
        today = dt_util.now().date()
        start = (today - timedelta(days=29)).isoformat()
        end = today.isoformat()
        for row in self.data.shot_stats.get("daily") or []:
            if isinstance(row, dict) and start <= str(row.get("date", ""))[:10] <= end:
                shots += int(row.get("recordCount") or 0)
                dose += float(row.get("totalDose") or 0.0)
                output += float(row.get("totalOutput") or 0.0)
        return shots, round(dose, 1), round(output, 1)

    def get_top_rankings(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Return (roasters, coffees, profiles) count lists from shotStat.coffee."""
        if not self.data or not self.data.shot_stats:
            return [], [], []
        coffee_arr = self.data.shot_stats.get("coffee")
        if not isinstance(coffee_arr, list) or not coffee_arr or not isinstance(coffee_arr[0], dict):
            return [], [], []
        bucket = coffee_arr[0]
        return (
            list(bucket.get("roasterCounts") or []),
            list(bucket.get("coffeeCounts") or []),
            list(bucket.get("profileCounts") or []),
        )
