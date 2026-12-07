"""OAuth 2.0 Authorization Code + PKCE & automatic credential sign-in for MARO Home."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import hashlib
import json
import logging
import re
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import aiohttp

from .const import (
    AUTH_METHOD_CREDENTIALS,
    AUTH_METHOD_PKCE_SPA,
    CONF_AUTH_METHOD,
    ENTRA_AUTHORIZE_URL,
    ENTRA_CLIENT_ID,
    ENTRA_REDIRECT_URI,
    ENTRA_SCOPES,
    ENTRA_SPA_ORIGIN,
    ENTRA_TOKEN_URL,
    REQUEST_TIMEOUT_SECONDS,
    TOKEN_REFRESH_BUFFER_SECONDS,
)

_LOGGER = logging.getLogger(__name__)

_CIAM_ORIGIN = "https://maroverse.ciamlogin.com"
_BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_CONFIG_MARKER_RE = re.compile(r"\$Config\s*=\s*")


class MaroAuthError(Exception):
    """Base authentication error for MARO Home."""


class MaroAuthExpiredError(MaroAuthError):
    """Raised when tokens cannot be refreshed and re-authentication is required."""


class MaroAuthInvalidCredentialsError(MaroAuthError):
    """Raised when MARO email/password sign-in is rejected by Entra CIAM."""


class MaroAuthInvalidCallbackError(MaroAuthError):
    """Raised when the user-provided callback URL or code is invalid."""


class MaroAuthStateMismatchError(MaroAuthInvalidCallbackError):
    """Raised when the OAuth state in the pasted URL does not match the open flow."""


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


def extract_entra_config(html: str) -> dict[str, Any]:
    """Extract the JSON object assigned to `$Config = {...};` in an Entra CIAM page."""
    match = _CONFIG_MARKER_RE.search(html)
    if not match:
        return {}
    decoder = json.JSONDecoder()
    try:
        obj, _ = decoder.raw_decode(html, match.end())
    except json.JSONDecodeError:
        return {}
    return obj if isinstance(obj, dict) else {}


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
            raw = f"{ENTRA_REDIRECT_URI}?{raw}"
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
    """Handles OAuth 2.0 PKCE code exchange, credential sign-in & automatic 24h renewal."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token_data: TokenData | None = None,
        on_token_update: Callable[[TokenData], Awaitable[None]] | None = None,
        *,
        email: str | None = None,
        password: str | None = None,
    ) -> None:
        """Initialize the auth client."""
        self._session = session
        self._token_data = token_data
        self._on_token_update = on_token_update
        self._email = (email or "").strip() or None
        self._password = password or None
        self._lock = asyncio.Lock()

    @property
    def token_data(self) -> TokenData | None:
        """Return current token bundle."""
        return self._token_data

    @property
    def has_credentials(self) -> bool:
        """Return True when MARO email + password are available for silent 24h renewal."""
        return bool(self._email and self._password)

    @property
    def claims(self) -> AccountClaims:
        """Return parsed claims from the current tokens."""
        if not self._token_data:
            return AccountClaims()
        return extract_account_claims(
            self._token_data.id_token,
            self._token_data.access_token,
        )

    async def async_login_with_credentials(
        self,
        email: str,
        password: str,
    ) -> TokenData:
        """Perform headless Entra CIAM PKCE sign-in with MARO email & password.

        MARO's Entra app registration is SPA-only, so refresh tokens expire after
        a hard 24-hour Microsoft Entra ceiling (AADSTS700084). This flow completes
        the standard Entra CIAM authorization-code + PKCE handshake over HTTPS in
        an isolated cookie jar and automatically re-establishes a fresh session
        whenever the 24-hour SPA refresh token expires.
        """
        clean_email = email.strip()
        if not clean_email or not password:
            raise MaroAuthInvalidCredentialsError("Email and password are required")

        pkce = create_pkce_auth_request()
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        browser_headers = {
            "User-Agent": _BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
        }

        code: str | None = None
        jar = aiohttp.CookieJar(unsafe=True)
        try:
            async with aiohttp.ClientSession(cookie_jar=jar, timeout=timeout) as auth_session:
                # 1. Fetch Entra CIAM /authorize page to obtain flowToken, canary, ctx & cookies
                async with auth_session.get(
                    pkce.authorize_url,
                    headers=browser_headers,
                    allow_redirects=True,
                ) as resp:
                    auth_page_url = str(resp.url)
                    html = await resp.text()

                cfg = extract_entra_config(html)
                flow_token = str(cfg.get("sFT") or "")
                ctx = str(cfg.get("sCtx") or "")
                canary = str(cfg.get("canary") or "")
                api_canary = str(cfg.get("apiCanary") or "")
                session_id = str(cfg.get("sessionId") or "")
                url_post = str(cfg.get("urlPost") or "")
                url_gct = str(cfg.get("urlGetCredentialType") or "")

                if not flow_token or not url_post:
                    raise MaroAuthError(
                        "MARO login page format changed (missing Entra flowToken/urlPost); "
                        "please use Manual Browser PKCE"
                    )

                # 2. Query GetCredentialType (mirrors browser flow and rotates flowToken)
                if url_gct:
                    gct_payload = {
                        "username": clean_email,
                        "isOtherIdpSupported": True,
                        "checkPhones": False,
                        "isRemoteNGCSupported": True,
                        "isCookieBannerShown": False,
                        "isFidoSupported": False,
                        "originalRequest": ctx,
                        "flowToken": flow_token,
                    }
                    gct_headers = {
                        "User-Agent": _BROWSER_UA,
                        "Accept": "application/json",
                        "Content-Type": "application/json; charset=UTF-8",
                        "Origin": _CIAM_ORIGIN,
                        "Referer": auth_page_url,
                    }
                    if api_canary:
                        gct_headers["canary"] = api_canary
                    async with auth_session.post(
                        url_gct,
                        json=gct_payload,
                        headers=gct_headers,
                    ) as gct_resp:
                        if gct_resp.status == 200:
                            gct = await gct_resp.json(content_type=None)
                            if isinstance(gct, dict):
                                if gct.get("FlowToken"):
                                    flow_token = str(gct["FlowToken"])
                                if gct.get("IfExistsResult") == 1:
                                    raise MaroAuthInvalidCredentialsError(
                                        "No MARO Home account found for this email address"
                                    )
                                creds = gct.get("Credentials")
                                if isinstance(creds, dict) and creds.get("HasPassword") is False:
                                    raise MaroAuthError(
                                        "This MARO account does not use password login "
                                        "(e.g. email code / social login); use Manual Browser PKCE"
                                    )

                # 3. Submit email + password to Entra CIAM /login and handle optional KMSI
                post_url = urljoin(_CIAM_ORIGIN, url_post)
                form_data: dict[str, str] = {
                    "i13": "0",
                    "login": clean_email,
                    "loginfmt": clean_email,
                    "type": "11",
                    "LoginOptions": "3",
                    "passwd": password,
                    "ps": "2",
                    "canary": canary,
                    "ctx": ctx,
                    "hpgrequestid": session_id,
                    "flowToken": flow_token,
                    "NewUser": "1",
                    "fspost": "0",
                    "i21": "0",
                    "CookieDisclosure": "0",
                    "IsFidoSupported": "0",
                    "isSignupPost": "0",
                }
                post_headers = {
                    **browser_headers,
                    "Origin": _CIAM_ORIGIN,
                    "Referer": auth_page_url,
                }

                current_url = post_url
                current_form: dict[str, str] | None = form_data
                for _ in range(5):
                    if current_form is not None:
                        req_ctx = auth_session.post(
                            current_url,
                            data=current_form,
                            headers=post_headers,
                            allow_redirects=False,
                        )
                    else:
                        req_ctx = auth_session.get(
                            current_url,
                            headers=browser_headers,
                            allow_redirects=False,
                        )

                    async with req_ctx as step_resp:
                        location = step_resp.headers.get("Location", "")
                        if step_resp.status in (301, 302, 303, 307, 308) and location:
                            if location.startswith(ENTRA_REDIRECT_URI):
                                code = extract_code_from_callback(
                                    location, expected_state=pkce.state
                                )
                                break
                            current_url = urljoin(current_url, location)
                            current_form = None
                            continue

                        step_html = await step_resp.text()

                    step_cfg = extract_entra_config(step_html)
                    err_txt = step_cfg.get("sErrTxt")
                    if err_txt:
                        raise MaroAuthInvalidCredentialsError(str(err_txt))

                    main_msg = str(step_cfg.get("strMainMessage") or "").strip()
                    svc_msg = str(step_cfg.get("strServiceExceptionMessage") or "").strip()
                    if main_msg or svc_msg:
                        combined = (
                            f"{main_msg} ({svc_msg})"
                            if (main_msg and svc_msg and svc_msg not in main_msg)
                            else (svc_msg or main_msg)
                        )
                        raise MaroAuthError(combined)

                    next_post = str(step_cfg.get("urlPost") or "")
                    if next_post and "kmsi" in next_post.lower():
                        current_url = urljoin(_CIAM_ORIGIN, next_post)
                        current_form = {
                            "LoginOptions": "1",
                            "type": "28",
                            "ctx": str(step_cfg.get("sCtx") or ""),
                            "hpgrequestid": str(step_cfg.get("sessionId") or ""),
                            "flowToken": str(step_cfg.get("sFT") or ""),
                            "canary": str(step_cfg.get("canary") or ""),
                            "DontShowAgain": "true",
                        }
                        continue

                    pgid = step_cfg.get("pgid") or step_cfg.get("hpgid") or "unknown"
                    raise MaroAuthError(
                        f"MARO sign-in required additional interaction (Entra page: {pgid}); "
                        "please use Manual Browser PKCE"
                    )
        except MaroAuthError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MaroAuthError(f"Network error signing into MARO Home: {err}") from err

        if not code:
            raise MaroAuthError("MARO sign-in did not yield an authorization code")

        self._email = clean_email
        self._password = password
        return await self.async_exchange_code(
            code=code,
            code_verifier=pkce.code_verifier,
            redirect_uri=pkce.redirect_uri,
            auth_method=AUTH_METHOD_CREDENTIALS,
        )

    async def async_exchange_code(
        self,
        code: str,
        code_verifier: str,
        *,
        redirect_uri: str = ENTRA_REDIRECT_URI,
        auth_method: str = AUTH_METHOD_PKCE_SPA,
    ) -> TokenData:
        """Exchange an OAuth 2.0 authorization code + PKCE verifier for tokens."""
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
                auth_method=auth_method,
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
        """Refresh access & ID tokens, falling back to silent credential login past 24h."""
        if not self._token_data or not self._token_data.refresh_token:
            if self._email and self._password:
                return await self.async_login_with_credentials(self._email, self._password)
            raise MaroAuthExpiredError("No refresh token available; re-authentication required")

        auth_method = self._token_data.auth_method or AUTH_METHOD_PKCE_SPA
        data = {
            "grant_type": "refresh_token",
            "client_id": ENTRA_CLIENT_ID,
            "refresh_token": self._token_data.refresh_token,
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
            if self._email and self._password:
                _LOGGER.info(
                    "MARO SPA refresh token expired (%s); silently re-authenticating with stored credentials",
                    error or f"HTTP {resp.status}",
                )
                try:
                    return await self.async_login_with_credentials(self._email, self._password)
                except MaroAuthError as relogin_err:
                    raise MaroAuthExpiredError(
                        f"Automatic credential re-login failed after token expiry: {relogin_err}"
                    ) from relogin_err
            raise MaroAuthExpiredError(f"Refresh token invalid or expired: {desc}")
        raise MaroAuthError(f"Token refresh failed: {desc}")

    async def async_get_valid_access_token(self, *, force_refresh: bool = False) -> str:
        """Return a valid Bearer access token, refreshing automatically when needed."""
        async with self._lock:
            if not self._token_data:
                if self._email and self._password:
                    await self.async_login_with_credentials(self._email, self._password)
                else:
                    raise MaroAuthExpiredError("Not authenticated")
            assert self._token_data is not None
            if force_refresh or self._token_data.is_expired:
                _LOGGER.debug("Refreshing MARO access token (force=%s)", force_refresh)
                await self.async_refresh_tokens()
            return self._token_data.access_token
