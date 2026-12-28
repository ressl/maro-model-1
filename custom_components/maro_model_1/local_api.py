"""Local HTTPS transport for both the original 2.2 API and the versioned API."""

from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass
import errno
import logging
import re
import ssl
import sys
import time
from typing import Any
from urllib.parse import urlparse

import aiohttp

if sys.version_info >= (3, 13):
    import maro_api

from .const import (
    INTEGRATION_VERSION,
    LOCAL_ACTION_PREHEAT,
    LOCAL_ACTION_SET_CUP_TRAY,
    LOCAL_ACTION_SLEEP,
    LOCAL_ACTIONS,
    LOCAL_REQUEST_TIMEOUT_SECONDS,
)
from .tls import MARO_CERT_HOSTNAME, split_host_port

_LOGGER = logging.getLogger(__name__)

PROFILE_ID_RE = re.compile(r"^[0-9]+/[0-9]+/[0-9]+$")
UPDATE_STATES = ("downloading", "ready", "installing")


class _MovedToV1(Exception):
    """The machine returned its documented 308 for this exact operation."""


class MaroLocalApiError(Exception):
    """Base error for MARO Model 1 local REST API requests."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class MaroLocalAuthError(MaroLocalApiError):
    """Raised on HTTP 401 (missing or invalid Bearer API token)."""


class MaroLocalBadRequestError(MaroLocalApiError):
    """Raised on HTTP 400 (invalid JSON payload or parameters)."""


class MaroLocalNotFoundError(MaroLocalApiError):
    """Raised on HTTP 404 (unknown path or unknown/invalid profile ID)."""


class MaroLocalBusyError(MaroLocalApiError):
    """Raised on HTTP 409 (machine is busy: brewing, cleaning, steaming, ...)."""


class MaroLocalConnectionError(MaroLocalApiError):
    """Raised on LAN network, DNS, TLS, or timeout errors."""


class MaroLocalCertificateError(MaroLocalConnectionError):
    """Raised when the machine's TLS certificate does not match the pinned certificate."""


@dataclass(frozen=True, slots=True)
class LocalMachine:
    """Heater state and active profile reported with the status since firmware 2.2.2."""

    active_profile: str | None = None
    cup_tray_target: float | None = None
    preheat_percent: int | None = None

    @classmethod
    def from_status(cls, data: dict[str, Any]) -> LocalMachine | None:
        """Parse the optional `machine` object. Older firmware does not send it."""
        machine = data.get("machine")
        if not isinstance(machine, dict):
            return None
        heater = machine.get("heater")
        if not isinstance(heater, dict):
            heater = {}
        profile = machine.get("active_profile")
        target = heater.get("cup_tray_target")
        percent = heater.get("preheat_percent")
        return cls(
            active_profile=profile.strip() or None if isinstance(profile, str) else None,
            # A float like in the stream, or the entity state alternates between 45 and 45.0
            cup_tray_target=float(target) if type(target) in (int, float) else None,
            preheat_percent=percent if type(percent) is int else None,
        )


@dataclass(frozen=True, slots=True)
class LocalProfile:
    """Single brew profile returned by GET/POST /api/profiles."""

    id: str
    name: str
    coffee: str
    roaster: str
    mode: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LocalProfile:
        """Parse a profile dictionary from the local REST API."""
        return cls(
            id=str(data.get("id") or "").strip(),
            name=str(data.get("name") or "").strip(),
            coffee=str(data.get("coffee") or "").strip(),
            roaster=str(data.get("roaster") or "").strip(),
            mode=str(data.get("mode") or "explorer").strip().lower(),
        )

    @property
    def roaster_key(self) -> str:
        """An ID path is stable even when a name changes or is shared."""
        if PROFILE_ID_RE.fullmatch(self.id):
            return self.id.split("/", 1)[0]
        return f"name:{self.roaster}"

    @property
    def coffee_key(self) -> str:
        if PROFILE_ID_RE.fullmatch(self.id):
            return self.id.rsplit("/", 1)[0]
        return f"name:{self.coffee}"

    def base_label(self) -> str:
        """Human-readable label (without ID disambiguator)."""
        bean = " · ".join(part for part in (self.roaster, self.coffee) if part)
        mode_disp = self.mode.capitalize() if self.mode else ""
        base = f"{bean} — {self.name}" if bean and self.name else self.name or bean or self.id
        return f"{base} ({mode_disp})" if mode_disp else base

    def to_dict(self, *, label: str | None = None) -> dict[str, Any]:
        """Serialize profile for HA attributes, services, and WebSocket responses."""
        return {
            "id": self.id,
            "name": self.name,
            "coffee": self.coffee,
            "roaster": self.roaster,
            "mode": self.mode,
            "label": label if label is not None else self.base_label(),
        }


def choice_labels(names: dict[str, str]) -> dict[str, str]:
    """Map labels to IDs, reserving literal names before adding qualifiers."""
    counts = Counter(names.values())
    result = {}
    for key, name in names.items():
        label = name
        if counts[name] > 1:
            qualified = f"{name} [{key}]"
            label = qualified
            number = 2
            while label in counts or label in result:
                label = f"{qualified} ({number})"
                number += 1
        result[label] = key
    return result


@dataclass(frozen=True, slots=True)
class LocalProfilesResponse:
    """Response payload from GET/POST /api/profiles."""

    active: str | None
    profiles: list[LocalProfile]

    @property
    def active_profile(self) -> LocalProfile | None:
        """Return the active LocalProfile object if found."""
        if not self.active:
            return None
        for profile in self.profiles:
            if profile.id == self.active:
                return profile
        return None

    def label_map(self) -> dict[str, LocalProfile]:
        """Return a deterministic, collision-free mapping of display label -> LocalProfile."""
        by_id = {profile.id: profile for profile in self.profiles}
        labels = choice_labels({key: profile.base_label() for key, profile in by_id.items()})
        return {label: by_id[key] for label, key in labels.items()}

    def to_dict(self) -> dict[str, Any]:
        """Serialize active profile ID and profiles list with unique labels."""
        lmap = self.label_map()
        label_by_id = {prof.id: lbl for lbl, prof in lmap.items()}
        return {
            "active": self.active,
            "active_profile": (
                self.active_profile.to_dict(label=label_by_id.get(self.active_profile.id))
                if self.active_profile is not None
                else None
            ),
            "profiles": [
                prof.to_dict(label=label_by_id.get(prof.id)) for prof in self.profiles
            ],
        }


def normalize_local_host(raw_host: str) -> str:
    """Normalize and validate a user-entered IP, hostname, IPv6 literal, or URL to `host[:port]`."""
    cleaned = raw_host.strip()
    if not cleaned:
        raise ValueError("Host must not be empty")
    if "://" in cleaned:
        parsed = urlparse(cleaned)
        netloc = (parsed.netloc or "").strip()
        if not netloc:
            raise ValueError(f"Invalid host URL: {raw_host}")
        candidate = netloc.rstrip("/")
    else:
        candidate = cleaned.split("/", 1)[0].strip()
    # Validate host & optional port syntax (catches invalid ports and malformed IPv6)
    hostname, _ = split_host_port(candidate)
    try:
        # The resolver encodes names the same way and fails on empty or overlong labels.
        hostname.encode("idna")
    except UnicodeError as err:
        raise ValueError(f"Invalid host name: {hostname}") from err
    return candidate


def transport_errno(err: BaseException) -> int | None:
    """Extract the socket error number, including errors wrapped by aiohttp."""
    os_err = getattr(err, "os_error", None) or err
    code = getattr(os_err, "errno", None)
    return code if isinstance(code, int) and code != 0 else None


def transport_error_label(err: BaseException) -> str:
    """Describe a transport failure without including the URL or request details."""
    name = type(err).__name__
    code = transport_errno(err)
    if code is None:
        return name
    symbol = errno.errorcode.get(code)
    return f"{name} [errno {code}/{symbol}]" if symbol else f"{name} [errno {code}]"


def _format_transport_error(err: BaseException) -> str:
    """Include the original exception details in the API error."""
    label = transport_error_label(err)
    detail = str(err).strip()
    return f"{label}: {detail}" if detail else label


def build_local_base_url(host: str) -> str:
    """Build the HTTPS base URL for a normalized MARO Model 1 local host."""
    normalized = normalize_local_host(host)
    return f"https://{normalized}"


class MaroLocalApiClient:
    """Async client for MARO Model 1 Firmware 2.2+ Local REST API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        api_token: str,
        *,
        verify_ssl: bool = True,
        ssl_context: ssl.SSLContext | None = None,
        server_hostname: str | None = MARO_CERT_HOSTNAME,
        timeout_seconds: float = LOCAL_REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        """Initialize the local REST API client."""
        self._session = session
        self._host = normalize_local_host(host)
        self._base_url = f"https://{self._host}"
        self._api_token = api_token.strip()
        self._verify_ssl = verify_ssl or ssl_context is not None
        self._ssl_context = ssl_context
        self._server_hostname = server_hostname
        self.versioned = False
        self.info: dict[str, str | int] = {}
        self.update_state: str | None = None
        self.machine: LocalMachine | None = None
        self._next_info = 0.0
        self._timeout = aiohttp.ClientTimeout(
            total=timeout_seconds,
            connect=min(5.0, timeout_seconds),
        )

    @property
    def host(self) -> str:
        """Return the normalized local host/IP."""
        return self._host

    @property
    def base_url(self) -> str:
        """Return the HTTPS base URL of the machine."""
        return self._base_url

    @property
    def verify_ssl(self) -> bool:
        """Return whether TLS certificate verification is enforced."""
        return self._verify_ssl

    def set_ssl_context(
        self,
        ssl_context: ssl.SSLContext,
        *,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        """Upgrade this client in-place to pinned TLS 1.3 verification."""
        self._ssl_context = ssl_context
        self._verify_ssl = True
        if session is not None:
            self._session = session

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Learn the API from a real response, without probing legacy machines."""
        v1_path = path.replace("/api/", "/api/v1/", 1)
        try:
            return await self._request_path(
                method, v1_path if self.versioned else path, json_data=json_data
            )
        except _MovedToV1:
            use_v1 = True
        except MaroLocalNotFoundError:
            # Only a read of the status resource can detect a firmware rollback
            # or a v1-only machine. A 404 on a profile selection is final.
            if method != "GET" or path != "/api/status":
                raise
            use_v1 = not self.versioned
        try:
            data = await self._request_path(
                method, v1_path if use_v1 else path, json_data=json_data
            )
        except _MovedToV1 as err:
            raise MaroLocalApiError("Inconsistent API version response") from err
        self.versioned = use_v1
        self.info = {}
        self._next_info = 0.0
        return data

    async def _request_path(
        self, method: str, path: str, *, json_data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Execute one operation on the configured host. Only GETs can be retried."""
        url = f"{self._base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self._api_token}",
            "Accept": "application/json",
            "Connection": "close",
            "User-Agent": f"HomeAssistant-MaroModel1/{INTEGRATION_VERSION}",
        }
        request_kwargs: dict[str, Any] = {
            "json": json_data,
            "headers": headers,
            "timeout": self._timeout,
            "allow_redirects": False,
        }
        if self._ssl_context is not None:
            request_kwargs["ssl"] = self._ssl_context
            if self._server_hostname:
                request_kwargs["server_hostname"] = self._server_hostname
        elif self._verify_ssl:
            request_kwargs["ssl"] = None
        else:
            raise MaroLocalCertificateError(
                "Refusing to send Bearer token over unverified TLS; pin the certificate first"
            )
        max_attempts = 2 if method.upper() == "GET" else 1
        for attempt in range(1, max_attempts + 1):
            try:
                async with self._session.request(
                    method,
                    url,
                    **request_kwargs,
                ) as resp:
                    if 300 <= resp.status < 400:
                        moved = path.replace("/api/", "/api/v1/", 1)
                        if (
                            resp.status == 308
                            and path in {"/api/status", "/api/profiles", "/api/action"}
                            and resp.headers.get("Location") in (moved, self._base_url + moved)
                        ):
                            raise _MovedToV1
                        raise MaroLocalApiError("Unexpected local API redirect", status=resp.status)
                    if resp.status == 401:
                        raise MaroLocalAuthError(
                            "Local API rejected the Bearer token (HTTP 401)", status=401
                        )
                    if resp.status == 400:
                        body = (await resp.text()).strip()
                        raise MaroLocalBadRequestError(
                            f"Local API bad request (400) for {method} {path}"
                            + (f": {body[:200]}" if body else ""),
                            status=400,
                        )
                    if resp.status == 404:
                        body = (await resp.text()).strip()
                        raise MaroLocalNotFoundError(
                            f"Local API resource not found (404) for {method} {path}"
                            + (f": {body[:200]}" if body else ""),
                            status=404,
                        )
                    if resp.status == 409:
                        body = (await resp.text()).strip()
                        raise MaroLocalBusyError(
                            "MARO Model 1 is currently busy (HTTP 409)"
                            + (f": {body[:200]}" if body else ""),
                            status=409,
                        )
                    if resp.status >= 400:
                        body = (await resp.text()).strip()
                        raise MaroLocalApiError(
                            f"Local API error {resp.status} for {method} {path}"
                            + (f": {body[:200]}" if body else ""),
                            status=resp.status,
                        )

                    try:
                        payload = await resp.json(content_type=None)
                    except ValueError as err:
                        # Transport errors while reading the body are handled below.
                        raise MaroLocalApiError(
                            f"Invalid JSON response from local API {method} {path}: {err}",
                            status=resp.status,
                        ) from err

                    if not isinstance(payload, dict):
                        raise MaroLocalApiError(
                            f"Unexpected non-object JSON payload from {method} {path}",
                            status=resp.status,
                        )
                    return payload

            except (aiohttp.ClientConnectorCertificateError, ssl.SSLCertVerificationError) as err:
                raise MaroLocalCertificateError(
                    f"TLS certificate verification failed for MARO Model 1 at {self._base_url}{path}: "
                    f"{_format_transport_error(err)}"
                ) from err
            except (
                aiohttp.ServerDisconnectedError,
                aiohttp.ClientOSError,
                aiohttp.ClientPayloadError,
            ) as err:
                if attempt < max_attempts:
                    _LOGGER.debug(
                        "Transport error on %s %s (%s); retrying once",
                        method,
                        path,
                        transport_error_label(err),
                    )
                    await asyncio.sleep(0.25)
                    continue
                raise MaroLocalConnectionError(
                    f"Cannot connect to MARO Model 1 at {self._base_url}{path}: "
                    f"{_format_transport_error(err)}"
                ) from err
            except (aiohttp.ClientError, ssl.SSLError, TimeoutError) as err:
                raise MaroLocalConnectionError(
                    f"Cannot connect to MARO Model 1 at {self._base_url}{path}: "
                    f"{_format_transport_error(err)}"
                ) from err
        raise MaroLocalConnectionError(
            f"Cannot connect to MARO Model 1 at {self._base_url}{path}"
        )

    def invalidate_info(self) -> None:
        """Re-read versions after a restart or the end of an update."""
        self._next_info = 0.0

    def event_client(self, pinned_pem: str) -> maro_api.MaroClient:
        """Build the library's stream client in the executor using the same TLS pin."""
        host, port = split_host_port(self._host)
        return maro_api.MaroClient(
            host,
            self._api_token,
            session=self._session,
            port=port,
            ca_cert=pinned_pem,
            request_timeout=LOCAL_REQUEST_TIMEOUT_SECONDS,
            stream_read_timeout=80,
        )

    def observe_update(self, state: str | None) -> None:
        if self.update_state and not state:
            self.invalidate_info()
        self.update_state = state if state in UPDATE_STATES else None

    @property
    def info_due(self) -> bool:
        return self.versioned and time.monotonic() >= self._next_info

    async def async_refresh_info(self) -> None:
        """Read optional local metadata independently of MARO Home."""
        if not self.info_due:
            return
        self._next_info = time.monotonic() + 60
        try:
            data = await self._request_path("GET", "/api/v1/info")
        except (MaroLocalAuthError, MaroLocalCertificateError):
            raise
        except MaroLocalApiError as err:
            _LOGGER.debug("Machine information unavailable (%s)", type(err).__name__)
            return
        if data.get("model") != "mm1" or type(data.get("api_version")) is not int or data["api_version"] < 1:
            return
        self.info = {"api_version": data["api_version"]}
        for key in ("app_version", "os_version"):
            version = data.get(key)
            if isinstance(version, str) and version.strip():
                self.info[key] = version.strip()[:64]
        if len(self.info) == 3:
            self._next_info = time.monotonic() + 3600

    async def async_get_status(self) -> str:
        """GET /api/status — Return current machine status string."""
        data = await self._request("GET", "/api/status")
        status = str(data.get("status") or "").strip()
        if not status:
            raise MaroLocalApiError("Local API /api/status returned empty status")
        self.observe_update(data.get("update"))
        self.machine = LocalMachine.from_status(data)
        return status

    async def async_send_action(self, action: str) -> str:
        """POST /api/action — Send `preheat` or `sleep` and return new machine status."""
        normalized = action.strip().lower()
        if normalized not in LOCAL_ACTIONS:
            raise ValueError(f"Unsupported local action '{action}'; expected one of {LOCAL_ACTIONS}")
        return await self._async_post_action({"action": normalized})

    async def _async_post_action(self, payload: dict[str, Any]) -> str:
        data = await self._request("POST", "/api/action", json_data=payload)
        status = str(data.get("status") or "").strip()
        if not status:
            raise MaroLocalApiError("Local API /api/action returned empty status")
        self.observe_update(data.get("update"))
        self.machine = LocalMachine.from_status(data)
        return status

    async def async_set_cup_tray(self, temperature: int) -> str:
        """Set the cup tray target in °C (firmware 2.2.2+). 30 and below switch it off."""
        return await self._async_post_action(
            {"action": LOCAL_ACTION_SET_CUP_TRAY, "data": {"temperature": temperature}}
        )

    async def async_preheat(self) -> str:
        """Wake the machine from sleep and start preheating."""
        return await self.async_send_action(LOCAL_ACTION_PREHEAT)

    async def async_sleep(self) -> str:
        """Send the idle machine to sleep and switch off the display."""
        return await self.async_send_action(LOCAL_ACTION_SLEEP)

    async def async_get_profiles(self) -> LocalProfilesResponse:
        """GET /api/profiles — Fetch all diary brew profiles and the active profile ID."""
        data = await self._request("GET", "/api/profiles")
        return _parse_profiles_response(data)

    async def async_select_profile(self, profile_id: str) -> LocalProfilesResponse:
        """POST /api/profiles — Select the active brew profile (`roaster/coffee/profile`)."""
        pid = profile_id.strip()
        if not PROFILE_ID_RE.match(pid):
            raise ValueError(
                f"Invalid profile ID '{profile_id}'; expected format 'roaster/coffee/profile' (e.g. '0/0/0')"
            )
        data = await self._request("POST", "/api/profiles", json_data={"active": pid})
        return _parse_profiles_response(data)

    async def async_test_connection(self) -> tuple[str, LocalProfilesResponse]:
        """Validate connectivity and Bearer token by fetching status and profiles."""
        status = await self.async_get_status()
        try:
            profiles = await self.async_get_profiles()
        except (MaroLocalAuthError, MaroLocalCertificateError):
            raise
        except MaroLocalApiError as err:
            # Status already proved connectivity. The coordinator retries the diary.
            if err.status is not None and 400 <= err.status < 500:
                raise
            profiles = LocalProfilesResponse(active=None, profiles=[])
        return status, profiles


def _parse_profiles_response(data: dict[str, Any]) -> LocalProfilesResponse:
    """Parse GET/POST /api/profiles JSON response into LocalProfilesResponse."""
    raw_active = data.get("active")
    active = str(raw_active).strip() if isinstance(raw_active, str) and raw_active.strip() else None
    raw_profiles = data.get("profiles")
    profiles: list[LocalProfile] = []
    if not isinstance(raw_profiles, list):
        raise MaroLocalApiError("Local API returned no profile list")
    for item in raw_profiles:
        if isinstance(item, dict) and item.get("id") is not None:
            profiles.append(LocalProfile.from_dict(item))
    return LocalProfilesResponse(active=active, profiles=profiles)
