"""OAuth 2.0 Authorization Code + PKCE authentication & token manager for MARO Home."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import hashlib
import json
import logging
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import aiohttp

from .const import (
    AUTH_METHOD_DEVICE_CODE,
    AUTH_METHOD_PKCE_SPA,
    CONF_AUTH_METHOD,
    ENTRA_AUTHORIZE_URL,
    ENTRA_CLIENT_ID,
    ENTRA_DEVICE_CODE_URL,
    ENTRA_REDIRECT_URI,
    ENTRA_SCOPES,
    ENTRA_SPA_ORIGIN,
    ENTRA_TOKEN_URL,
    REQUEST_TIMEOUT_SECONDS,
    TOKEN_REFRESH_BUFFER_SECONDS,
)

_LOGGER = logging.getLogger(__name__)


class MaroAuthError(Exception):
    """Base authentication error for MARO Home."""


class MaroAuthExpiredError(MaroAuthError):
    """Raised when tokens cannot be refreshed and re-authentication is required."""


class MaroAuthDeviceExpiredError(MaroAuthError):
    """Raised when a Device Code login expires before the user completes sign-in."""


class MaroAuthDeniedError(MaroAuthError):
    """Raised when the user cancels or denies the Device Code login."""


class MaroAuthInvalidCallbackError(MaroAuthError):
    """Raised when the user-provided callback URL or code is invalid."""


class MaroAuthStateMismatchError(MaroAuthInvalidCallbackError):
    """Raised when the OAuth state in the pasted URL does not match the open flow."""


@dataclass(slots=True)
class DeviceCodeResponse:
    """OAuth 2.0 Device Authorization Grant response from MARO Entra CIAM."""

    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int = 900
    interval: int = 5
    message: str = ""


@dataclass(slots=True)
class PkceAuthRequest:
    """PKCE challenge parameters & authorization URL for Entra SPA login."""

    authorize_url: str
    code_verifier: str
    code_challenge: str
    state: str
    redirect_uri: str = ENTRA_REDIRECT_URI


@dataclass(slots=True)
class TokenData:
    """OAuth 2.0 token bundle from Microsoft Entra External ID."""

    access_token: str
    refresh_token: str | None = None
    id_token: str | None = None
    expires_at: float = 0.0
    scope: str = ""
    token_type: str = "Bearer"
    auth_method: str = AUTH_METHOD_PKCE_SPA

    @property
    def is_expired(self) -> bool:
        """Return True if token is expired or within the refresh buffer."""
        return time.time() >= (self.expires_at - TOKEN_REFRESH_BUFFER_SECONDS)

    def to_dict(self) -> dict[str, Any]:
        """Serialize token bundle for Home Assistant config entry storage."""
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "id_token": self.id_token,
            "expires_at": self.expires_at,
            CONF_AUTH_METHOD: self.auth_method,
        }

    @classmethod
    def from_token_response(
        cls,
        payload: dict[str, Any],
        previous_refresh_token: str | None = None,
        previous_id_token: str | None = None,
        auth_method: str = AUTH_METHOD_PKCE_SPA,
    ) -> TokenData:
        """Create TokenData from an Entra /oauth2/v2.0/token JSON response."""
        expires_in = int(payload.get("expires_in", 3600))
        return cls(
            access_token=str(payload["access_token"]),
            refresh_token=payload.get("refresh_token") or previous_refresh_token,
            id_token=payload.get("id_token") or previous_id_token,
            expires_at=time.time() + expires_in,
            scope=str(payload.get("scope", "")),
            token_type=str(payload.get("token_type", "Bearer")),
            auth_method=auth_method,
        )


@dataclass(slots=True)
class AccountClaims:
    """Parsed identity claims from MARO Entra ID / access tokens."""

    sub: str = ""
    display_name: str = ""
    email: str = ""
    machine_ids: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)


def _b64url(raw: bytes) -> str:
    """Encode bytes using URL-safe base64 without padding."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def create_pkce_auth_request(
    *,
    redirect_uri: str = ENTRA_REDIRECT_URI,
    prompt: str | None = None,
) -> PkceAuthRequest:
    """Generate a fresh OAuth 2.0 Authorization Code + PKCE (S256) request."""
    code_verifier = _b64url(secrets.token_bytes(32))
    code_challenge = _b64url(hashlib.sha256(code_verifier.encode("ascii")).digest())
    state = _b64url(secrets.token_bytes(16))

    params: dict[str, str] = {
        "client_id": ENTRA_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "response_mode": "query",
        "scope": ENTRA_SCOPES,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    if prompt:
        params["prompt"] = prompt

    authorize_url = f"{ENTRA_AUTHORIZE_URL}?{urlencode(params)}"
    return PkceAuthRequest(
        authorize_url=authorize_url,
        code_verifier=code_verifier,
        code_challenge=code_challenge,
        state=state,
        redirect_uri=redirect_uri,
    )


def extract_code_from_callback(
    user_input: str,
    expected_state: str | None = None,
) -> str:
    """Extract the OAuth authorization code from a pasted callback URL or raw code string."""
    raw = "".join(user_input.split()).strip("<>\"'`").rstrip(".")
    if not raw:
        raise MaroAuthInvalidCallbackError("Empty callback URL or authorization code")

    if "://" in raw or "?" in raw or "#" in raw or raw.startswith("code="):
        if raw.startswith("code="):
            raw = f"http://localhost:4200/?{raw}"
        parsed = urlparse(raw)
        query_params = parse_qs(parsed.query)
        if not query_params and parsed.fragment:
            query_params = parse_qs(parsed.fragment)

        if "error" in query_params:
            err = query_params["error"][0]
            desc = query_params.get("error_description", [""])[0]
            raise MaroAuthInvalidCallbackError(f"OAuth error: {err} ({desc})")

        if expected_state and "state" in query_params:
            received_state = query_params["state"][0]
            if received_state != expected_state:
                raise MaroAuthStateMismatchError(
                    "OAuth state mismatch; keep the Home Assistant dialog open and open the login link in a new tab"
                )

        codes = query_params.get("code")
        if not codes or not codes[0].strip():
            raise MaroAuthInvalidCallbackError("No 'code' parameter found in pasted URL")
        return codes[0].strip()

    # Allow pasting the raw authorization code directly
    if len(raw) < 10:
        raise MaroAuthInvalidCallbackError("Invalid callback URL or authorization code")
    return raw


def parse_jwt_claims(token: str | None) -> dict[str, Any]:
    """Decode the JWT payload segment without external crypto dependencies."""
    if not token or token.count(".") < 2:
        return {}
    try:
        payload_b64 = token.split(".")[1]
        padding = "=" * (-len(payload_b64) % 4)
        decoded = base64.urlsafe_b64decode(payload_b64 + padding)
        parsed = json.loads(decoded.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as err:
        _LOGGER.debug("Unable to decode JWT payload: %s", err)
        return {}


def normalize_claim_list(raw: Any) -> list[str]:
    """Normalize MARO claim lists (array, JSON string, CSV string, or scalar)."""
    if raw is None:
        return []
    if isinstance(raw, list):
        result: list[str] = []
        for item in raw:
            val = str(item).strip()
            if val and val not in result:
                result.append(val)
        return result
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                return normalize_claim_list(loaded)
        except json.JSONDecodeError:
            pass
        result = []
        for part in text.split(","):
            val = part.strip()
            if val and val not in result:
                result.append(val)
        return result
    val = str(raw).strip()
    return [val] if val else []


def extract_account_claims(
    id_token: str | None,
    access_token: str | None = None,
) -> AccountClaims:
    """Extract account identity and linked MARO machine IDs from JWT claims."""
    id_claims = parse_jwt_claims(id_token)
    access_claims = parse_jwt_claims(access_token)
    merged = {**access_claims, **id_claims}

    raw_machines = (
        merged.get("equipment")
        if merged.get("equipment") is not None
        else merged.get("machineId")
    )
    machine_ids = normalize_claim_list(raw_machines)
    groups = normalize_claim_list(merged.get("groups"))

    email = str(
        merged.get("email") or merged.get("preferred_username") or merged.get("upn") or ""
    ).strip()
    display_name = str(merged.get("name") or "").strip()
    sub = str(merged.get("sub") or merged.get("oid") or "").strip()

    return AccountClaims(
        sub=sub,
        display_name=display_name,
        email=email,
        machine_ids=machine_ids,
        groups=groups,
    )


class MaroAuthClient:
    """Handles OAuth 2.0 PKCE code exchange & automatic refresh against MARO Entra CIAM."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token_data: TokenData | None = None,
        on_token_update: Callable[[TokenData], Awaitable[None]] | None = None,
    ) -> None:
        """Initialize the auth client."""
        self._session = session
        self._token_data = token_data
        self._on_token_update = on_token_update
        self._lock = asyncio.Lock()

    @property
    def token_data(self) -> TokenData | None:
        """Return current token bundle."""
        return self._token_data

    @property
    def claims(self) -> AccountClaims:
        """Return parsed claims from the current tokens."""
        if not self._token_data:
            return AccountClaims()
        return extract_account_claims(
            self._token_data.id_token,
            self._token_data.access_token,
        )

    async def async_request_device_code(self) -> DeviceCodeResponse:
        """Start an OAuth 2.0 Device Authorization Grant against MARO Entra CIAM.

        Uses the public-client device flow (no SPA Origin header), which issues
        long-lived sliding refresh tokens instead of 24-hour fixed SPA tokens.
        """
        data = {
            "client_id": ENTRA_CLIENT_ID,
            "scope": ENTRA_SCOPES,
        }
        headers = {"Accept": "application/json"}
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        try:
            async with self._session.post(
                ENTRA_DEVICE_CODE_URL,
                data=data,
                headers=headers,
                timeout=timeout,
            ) as resp:
                payload = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MaroAuthError(f"Network error requesting device code: {err}") from err

        if (
            resp.status == 200
            and isinstance(payload, dict)
            and payload.get("device_code")
            and payload.get("user_code")
        ):
            return DeviceCodeResponse(
                device_code=str(payload["device_code"]),
                user_code=str(payload["user_code"]),
                verification_uri=str(
                    payload.get("verification_uri")
                    or "https://maroverse.ciamlogin.com/device"
                ),
                expires_in=int(payload.get("expires_in", 900)),
                interval=max(1, int(payload.get("interval", 5))),
                message=str(payload.get("message", "")),
            )

        desc = (
            payload.get("error_description") or payload.get("error")
            if isinstance(payload, dict)
            else f"HTTP {resp.status}"
        )
        raise MaroAuthError(f"Device code request failed: {desc}")

    async def async_poll_device_code(
        self,
        device_code: str,
        *,
        interval: int = 5,
        expires_in: int = 900,
    ) -> TokenData:
        """Poll Entra /oauth2/v2.0/token until the user completes device login."""
        deadline = time.monotonic() + max(10, int(expires_in))
        poll_interval = max(1, int(interval))
        data = {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": ENTRA_CLIENT_ID,
            "device_code": device_code,
        }
        headers = {"Accept": "application/json"}
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)

        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise MaroAuthDeviceExpiredError("Device login code expired")

            await asyncio.sleep(min(poll_interval, remaining))

            try:
                async with self._session.post(
                    ENTRA_TOKEN_URL,
                    data=data,
                    headers=headers,
                    timeout=timeout,
                ) as resp:
                    payload = await resp.json(content_type=None)
            except (aiohttp.ClientError, TimeoutError) as err:
                _LOGGER.debug("Transient error polling device token: %s", err)
                continue

            if resp.status == 200 and isinstance(payload, dict) and "access_token" in payload:
                token = TokenData.from_token_response(
                    payload,
                    auth_method=AUTH_METHOD_DEVICE_CODE,
                )
                self._token_data = token
                if self._on_token_update:
                    await self._on_token_update(token)
                return token

            error = payload.get("error", "") if isinstance(payload, dict) else ""
            desc = (
                payload.get("error_description") or error or f"HTTP {resp.status}"
                if isinstance(payload, dict)
                else f"HTTP {resp.status}"
            )
            if error == "authorization_pending":
                continue
            if error == "slow_down":
                poll_interval += 5
                continue
            if error == "expired_token":
                raise MaroAuthDeviceExpiredError(f"Device login code expired: {desc}")
            if error in ("authorization_declined", "access_denied"):
                raise MaroAuthDeniedError(f"Device login declined: {desc}")
            raise MaroAuthError(f"Device token polling failed: {desc}")

    async def async_exchange_code(
        self,
        code: str,
        code_verifier: str,
        *,
        redirect_uri: str = ENTRA_REDIRECT_URI,
    ) -> TokenData:
        """Exchange an OAuth 2.0 authorization code + PKCE verifier for tokens (legacy SPA flow)."""
        data = {
            "grant_type": "authorization_code",
            "client_id": ENTRA_CLIENT_ID,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
            "scope": ENTRA_SCOPES,
        }
        headers = {
            "Accept": "application/json",
            "Origin": ENTRA_SPA_ORIGIN,
        }
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        try:
            async with self._session.post(
                ENTRA_TOKEN_URL,
                data=data,
                headers=headers,
                timeout=timeout,
            ) as resp:
                payload = await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise MaroAuthError(f"Network error exchanging authorization code: {err}") from err

        if resp.status == 200 and isinstance(payload, dict) and "access_token" in payload:
            token = TokenData.from_token_response(
                payload,
                auth_method=AUTH_METHOD_PKCE_SPA,
            )
            self._token_data = token
            if self._on_token_update:
                await self._on_token_update(token)
            return token

        desc = (
            payload.get("error_description") or payload.get("error")
            if isinstance(payload, dict)
            else str(resp.status)
        )
        raise MaroAuthError(f"Token exchange failed: {desc}")

    async def async_refresh_tokens(self) -> TokenData:
        """Refresh access & ID tokens using the stored refresh token."""
        if not self._token_data or not self._token_data.refresh_token:
            raise MaroAuthExpiredError("No refresh token available; re-authentication required")

        auth_method = self._token_data.auth_method or AUTH_METHOD_PKCE_SPA
        data = {
            "grant_type": "refresh_token",
            "client_id": ENTRA_CLIENT_ID,
            "refresh_token": self._token_data.refresh_token,
            "scope": ENTRA_SCOPES,
        }
        # Only send Origin for legacy SPA tokens. Public-client Device Code tokens
        # must NOT include Origin so Entra preserves their long-lived sliding lifetime.
        headers = {"Accept": "application/json"}
        if auth_method == AUTH_METHOD_PKCE_SPA:
            headers["Origin"] = ENTRA_SPA_ORIGIN

        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        try:
            async with self._session.post(
                ENTRA_TOKEN_URL,
                data=data,
                headers=headers,
                timeout=timeout,
            ) as resp:
                payload = await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise MaroAuthError(f"Network error refreshing token: {err}") from err

        if resp.status == 200 and isinstance(payload, dict) and "access_token" in payload:
            new_token = TokenData.from_token_response(
                payload,
                previous_refresh_token=self._token_data.refresh_token,
                previous_id_token=self._token_data.id_token,
                auth_method=auth_method,
            )
            self._token_data = new_token
            if self._on_token_update:
                await self._on_token_update(new_token)
            return new_token

        error = payload.get("error", "") if isinstance(payload, dict) else ""
        desc = (
            payload.get("error_description") or error or f"HTTP {resp.status}"
            if isinstance(payload, dict)
            else f"HTTP {resp.status}"
        )
        if error in {
            "invalid_grant",
            "interaction_required",
            "invalid_client",
            "unauthorized_client",
        } or resp.status in (400, 401):
            raise MaroAuthExpiredError(f"Refresh token invalid or expired: {desc}")
        raise MaroAuthError(f"Token refresh failed: {desc}")

    async def async_get_valid_access_token(self, *, force_refresh: bool = False) -> str:
        """Return a valid Bearer access token, refreshing automatically when needed."""
        async with self._lock:
            if not self._token_data:
                raise MaroAuthExpiredError("Not authenticated")
            if force_refresh or self._token_data.is_expired:
                _LOGGER.debug("Refreshing MARO access token (force=%s)", force_refresh)
                await self.async_refresh_tokens()
            return self._token_data.access_token
