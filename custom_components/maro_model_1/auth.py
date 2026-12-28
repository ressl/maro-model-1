"""OAuth 2.0 Authorization Code + PKCE & automatic credential sign-in for MARO Home."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
import hashlib
from html.parser import HTMLParser
import json
import logging
import re
import secrets
import time
from typing import Any
from urllib.parse import parse_qs, urlencode, urljoin, urlparse

import aiohttp
from yarl import URL

from .const import (
    AUTH_METHOD_CREDENTIALS,
    AUTH_METHOD_PKCE_SPA,
    CONF_AUTH_METHOD,
    CONF_SESSION_COOKIES,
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
_MAX_PERSISTED_COOKIES = 32
_MAX_COOKIE_VALUE_LEN = 4096
_OTP_CHALLENGE_TTL_SECONDS = 900  # 15 minutes
_OTP_PGID_MARKERS = (
    "authmethodcollection",
    "onetimecode",
    "credentialverification",
    "proofup",
    "otc",
)
_BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
_CONFIG_MARKER_RE = re.compile(r"\$Config\s*=\s*")


class MaroAuthError(Exception):
    """Base authentication error for MARO Home."""


class MaroAuthConnectionError(MaroAuthError):
    """Raised when sign-in could not be completed for now (network, timeout, outage)."""


class MaroAuthExpiredError(MaroAuthError):
    """Raised when tokens cannot be refreshed and re-authentication is required."""


class MaroAuthInvalidCredentialsError(MaroAuthError):
    """Raised when MARO email/password sign-in is rejected by Entra CIAM."""


class MaroAuthInvalidCallbackError(MaroAuthError):
    """Raised when the user-provided callback URL or code is invalid."""


class MaroAuthStateMismatchError(MaroAuthInvalidCallbackError):
    """Raised when the OAuth state in the pasted URL does not match the open flow."""


@dataclass(slots=True)
class PendingOtpChallenge:
    """In-flight Microsoft Entra CIAM email verification code (OTP) challenge."""

    pkce: PkceAuthRequest
    email: str
    password: str
    cookies: dict[str, str]
    post_url: str
    referer_url: str
    pgid: str
    step_cfg: dict[str, Any]
    hidden_inputs: dict[str, str] = field(default_factory=dict)
    code_field_name: str = "otc"
    masked_email: str = ""
    is_no_password: bool = False
    created_at: float = field(default_factory=time.monotonic)
    expires_in_seconds: int = _OTP_CHALLENGE_TTL_SECONDS

    @property
    def is_expired(self) -> bool:
        """Return True when the pending verification challenge has exceeded its TTL."""
        return (time.monotonic() - self.created_at) > self.expires_in_seconds


class MaroAuthOtpRequiredError(MaroAuthError):
    """Raised when Entra CIAM requires the user to enter an emailed verification code."""

    def __init__(self, challenge: PendingOtpChallenge, message: str | None = None) -> None:
        self.challenge = challenge
        target = challenge.masked_email or challenge.email
        super().__init__(
            message
            or (
                f"Microsoft Entra requested an email verification code for {target} "
                f"(Entra page: {challenge.pgid})"
            )
        )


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
    session_cookies: dict[str, str] | None = None

    @property
    def is_expired(self) -> bool:
        """Return True if token is expired or within the refresh buffer."""
        return time.time() >= (self.expires_at - TOKEN_REFRESH_BUFFER_SECONDS)

    def to_dict(self) -> dict[str, Any]:
        """Serialize token bundle for Home Assistant config entry storage."""
        out: dict[str, Any] = {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "id_token": self.id_token,
            "expires_at": self.expires_at,
            CONF_AUTH_METHOD: self.auth_method,
        }
        if self.session_cookies:
            out[CONF_SESSION_COOKIES] = dict(self.session_cookies)
        return out

    @classmethod
    def from_token_response(
        cls,
        payload: dict[str, Any],
        previous_refresh_token: str | None = None,
        previous_id_token: str | None = None,
        auth_method: str = AUTH_METHOD_PKCE_SPA,
        session_cookies: dict[str, str] | None = None,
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
            session_cookies=dict(session_cookies) if session_cookies else None,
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


class _EntraFormParser(HTMLParser):
    """Minimal safe HTML parser to extract form action, hidden inputs, and OTP input name."""

    def __init__(self) -> None:
        super().__init__()
        self.form_action: str = ""
        self.hidden_inputs: dict[str, str] = {}
        self.code_input_name: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag.lower() == "form" and not self.form_action:
            action = attr_map.get("action", "").strip()
            if action:
                self.form_action = action
        elif tag.lower() == "input":
            name = attr_map.get("name", "").strip()
            itype = attr_map.get("type", "text").strip().lower()
            if not name:
                return
            if itype == "hidden":
                self.hidden_inputs[name] = attr_map.get("value", "")
            elif not self.code_input_name and any(
                key in name.lower() for key in ("otc", "code", "otp", "token")
            ):
                self.code_input_name = name


def extract_entra_form(html: str) -> tuple[str, dict[str, str], str]:
    """Extract `(form_action, hidden_inputs, code_input_name)` from an Entra HTML response."""
    parser = _EntraFormParser()
    try:
        parser.feed(html)
    except Exception:  # noqa: BLE001
        return "", {}, ""
    return parser.form_action, parser.hidden_inputs, parser.code_input_name


def serialize_ciam_cookies(jar: aiohttp.CookieJar) -> dict[str, str]:
    """Snapshot Entra CIAM session and device-affinity cookies for maroverse.ciamlogin.com."""
    result: dict[str, str] = {}
    for probe_url in (URL(f"{_CIAM_ORIGIN}/"), URL(ENTRA_AUTHORIZE_URL)):
        for name, morsel in jar.filter_cookies(probe_url).items():
            val = str(morsel.value or "")
            if (
                val
                and len(val) <= _MAX_COOKIE_VALUE_LEN
                and len(result) < _MAX_PERSISTED_COOKIES
            ):
                result[str(name)] = val
    return result


def restore_ciam_cookies(
    jar: aiohttp.CookieJar,
    saved: Mapping[str, Any] | None,
) -> None:
    """Restore persisted maroverse.ciamlogin.com cookies into an isolated CookieJar."""
    if not saved or not isinstance(saved, Mapping):
        return
    clean: dict[str, str] = {}
    for key, val in saved.items():
        if (
            isinstance(key, str)
            and isinstance(val, str)
            and key
            and val
            and len(val) <= _MAX_COOKIE_VALUE_LEN
        ):
            clean[key] = val
            if len(clean) >= _MAX_PERSISTED_COOKIES:
                break
    if clean:
        jar.update_cookies(clean, response_url=URL(f"{_CIAM_ORIGIN}/"))


def _absorb_ciam_response_cookies(
    jar: aiohttp.CookieJar,
    resp: aiohttp.ClientResponse,
) -> None:
    """Ensure Set-Cookie headers from maroverse.ciamlogin.com responses are stored in jar."""
    resp_url = resp.url
    if getattr(resp_url, "host", None) != "maroverse.ciamlogin.com":
        return
    if resp.cookies:
        jar.update_cookies(resp.cookies, response_url=resp_url)


def _mask_email(email: str) -> str:
    """Mask an email address for safe UI display if Entra did not provide a masked string."""
    cleaned = email.strip()
    if "@" not in cleaned:
        return cleaned
    local, domain = cleaned.split("@", 1)
    if len(local) <= 2:
        return f"{local[:1]}***@{domain}"
    return f"{local[:2]}***@{domain}"


def _extract_masked_email(step_cfg: dict[str, Any], fallback_email: str) -> str:
    """Extract the masked email or proof display string from Entra `$Config`."""
    for key in ("sMaskedEmail", "sEmail", "sPOST_Username"):
        val = str(step_cfg.get(key) or "").strip()
        if val:
            return val
    proof = step_cfg.get("oProof")
    if isinstance(proof, dict):
        disp = str(proof.get("display") or proof.get("data") or "").strip()
        if disp:
            return disp
    proofs = step_cfg.get("arrProofs")
    if isinstance(proofs, list):
        for item in proofs:
            if isinstance(item, dict):
                disp = str(item.get("display") or item.get("data") or "").strip()
                if disp:
                    return disp
    return _mask_email(fallback_email)


def _is_otp_challenge_page(
    pgid: str,
    step_cfg: dict[str, Any],
    code_input_name: str,
) -> bool:
    """Return True if an Entra response page is requesting an email verification / OTP code."""
    pgid_lower = pgid.lower()
    if any(marker in pgid_lower for marker in _OTP_PGID_MARKERS):
        return True
    if code_input_name:
        return True
    return isinstance(step_cfg.get("oProof"), dict) or isinstance(
        step_cfg.get("arrProofs"), list
    )


def _raise_if_unavailable(status: int) -> None:
    """An overloaded or failing sign-in service says nothing about the credentials."""
    if status == 429 or status >= 500:
        raise MaroAuthConnectionError(f"MARO sign-in service unavailable (HTTP {status})")


def classify_auth_error(err: BaseException) -> tuple[str, str]:
    """Classify an auth exception into `(code, user_friendly_reason)`."""
    text = str(err).strip()
    lower = text.lower()
    if isinstance(err, MaroAuthOtpRequiredError) or any(
        marker in lower
        for marker in (
            "fabricauthmethodcollection",
            "email verification code",
            "onetimecode",
            "one-time",
            "does not use password login",
        )
    ):
        return (
            "email_verification_required",
            "Microsoft Entra requested an email verification code (account verification / OTP). "
            "Automatic background renewal cannot read emailed codes; sign in below to enter the code.",
        )
    if isinstance(err, MaroAuthInvalidCredentialsError) or "password is incorrect" in lower:
        return (
            "invalid_credentials",
            text or "MARO Home rejected the email address or password.",
        )
    if any(
        marker in lower
        for marker in ("aadsts700084", "invalid_grant", "refresh token", "24h", "expired")
    ):
        return (
            "token_expired",
            "The 24-hour MARO Home Cloud session expired and could not be renewed silently.",
        )
    return (
        "auth_failed",
        text or "MARO Home Cloud authentication failed.",
    )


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
    """Handles OAuth 2.0 PKCE code exchange, silent SSO, OTP & automatic 24h renewal."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token_data: TokenData | None = None,
        on_token_update: Callable[[TokenData], Awaitable[None]] | None = None,
        *,
        email: str | None = None,
        password: str | None = None,
        session_cookies: Mapping[str, Any] | None = None,
    ) -> None:
        """Initialize the auth client."""
        self._session = session
        self._token_data = token_data
        self._on_token_update = on_token_update
        self._email = (email or "").strip() or None
        self._password = password or None
        raw_cookies = (
            session_cookies
            if session_cookies is not None
            else (token_data.session_cookies if token_data is not None else None)
        )
        self._session_cookies: dict[str, str] = (
            {
                str(k): str(v)
                for k, v in raw_cookies.items()
                if isinstance(k, str) and isinstance(v, str) and k and v
            }
            if isinstance(raw_cookies, Mapping)
            else {}
        )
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
    def session_cookies(self) -> dict[str, str]:
        """Return persisted Entra CIAM session cookies (copy)."""
        return dict(self._session_cookies)

    @property
    def email(self) -> str | None:
        """Return configured MARO Home email address if known."""
        return self._email

    @property
    def claims(self) -> AccountClaims:
        """Return parsed claims from the current tokens."""
        if not self._token_data:
            return AccountClaims()
        return extract_account_claims(
            self._token_data.id_token,
            self._token_data.access_token,
        )

    async def async_silent_sso_login(self) -> TokenData | None:
        """Attempt silent OIDC SSO renewal via `/authorize?prompt=none` using saved Entra cookies.

        Mirrors how `home.maro.coffee` (MSAL.js) silently renews past Entra's 24-hour SPA
        refresh-token ceiling without re-submitting the password or triggering a new-device
        email verification challenge. Returns fresh `TokenData` on success, or `None` when
        Entra requires interactive sign-in again. Raises `MaroAuthConnectionError` when the
        sign-in service cannot be reached, because the saved session may still be valid.
        """
        if not self._session_cookies:
            return None

        pkce = create_pkce_auth_request(prompt="none")
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        browser_headers = {
            "User-Agent": _BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
        }

        jar = aiohttp.CookieJar(unsafe=True)
        restore_ciam_cookies(jar, self._session_cookies)
        code: str | None = None
        updated_cookies: dict[str, str] = {}

        try:
            async with aiohttp.ClientSession(cookie_jar=jar, timeout=timeout) as auth_session:
                current_url = pkce.authorize_url
                for _ in range(6):
                    async with auth_session.get(
                        current_url,
                        headers=browser_headers,
                        allow_redirects=False,
                    ) as resp:
                        _absorb_ciam_response_cookies(jar, resp)
                        location = resp.headers.get("Location", "")
                        if resp.status in (301, 302, 303, 307, 308) and location:
                            if location.startswith(ENTRA_REDIRECT_URI):
                                try:
                                    code = extract_code_from_callback(
                                        location, expected_state=pkce.state
                                    )
                                except MaroAuthInvalidCallbackError as err:
                                    _LOGGER.debug(
                                        "Entra silent SSO did not return a code: %s", err
                                    )
                                    return None
                                break
                            current_url = urljoin(current_url, location)
                            continue
                        _raise_if_unavailable(resp.status)
                        _LOGGER.debug(
                            "Entra silent SSO returned HTTP %s without redirect; falling back",
                            resp.status,
                        )
                        return None
                updated_cookies = serialize_ciam_cookies(jar)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MaroAuthConnectionError(
                f"Network error renewing the MARO Home session: {str(err) or type(err).__name__}"
            ) from err

        if not code:
            return None

        if updated_cookies:
            self._session_cookies = updated_cookies
        preferred_method = (
            self._token_data.auth_method
            if self._token_data and self._token_data.auth_method
            else (AUTH_METHOD_CREDENTIALS if self.has_credentials else AUTH_METHOD_PKCE_SPA)
        )
        try:
            return await self.async_exchange_code(
                code=code,
                code_verifier=pkce.code_verifier,
                redirect_uri=pkce.redirect_uri,
                auth_method=preferred_method,
                session_cookies=self._session_cookies or None,
            )
        except MaroAuthConnectionError:
            raise
        except MaroAuthError as err:
            _LOGGER.debug("Entra silent SSO code was not accepted: %s", err)
            return None

    def _build_otp_challenge(
        self,
        *,
        pkce: PkceAuthRequest,
        email: str,
        password: str,
        jar: aiohttp.CookieJar,
        referer_url: str,
        pgid: str,
        step_cfg: dict[str, Any],
        step_html: str,
        is_no_password: bool = False,
    ) -> PendingOtpChallenge:
        """Build a PendingOtpChallenge from an Entra verification page."""
        form_action, hidden_inputs, code_input_name = extract_entra_form(step_html)
        raw_post = str(
            step_cfg.get("urlPost")
            or step_cfg.get("urlVerifyCode")
            or form_action
            or ""
        ).strip()
        post_url = urljoin(_CIAM_ORIGIN, raw_post) if raw_post else referer_url
        masked_email = _extract_masked_email(step_cfg, email)

        safe_keys = sorted(
            k
            for k in step_cfg
            if any(w in k.lower() for w in ("url", "pgid", "otc", "proof", "method", "email"))
        )
        _LOGGER.debug(
            "Entra OTP challenge detected (pgid=%s, hpgid=%s, post_path=%s, code_field=%s, cfg_keys=%s)",
            pgid,
            step_cfg.get("hpgid"),
            urlparse(post_url).path,
            code_input_name or "otc",
            safe_keys,
        )

        return PendingOtpChallenge(
            pkce=pkce,
            email=email,
            password=password,
            cookies=serialize_ciam_cookies(jar),
            post_url=post_url,
            referer_url=referer_url,
            pgid=pgid,
            step_cfg=step_cfg,
            hidden_inputs=hidden_inputs,
            code_field_name=code_input_name or "otc",
            masked_email=masked_email,
            is_no_password=is_no_password,
        )

    async def _async_follow_entra_steps(
        self,
        *,
        auth_session: aiohttp.ClientSession,
        jar: aiohttp.CookieJar,
        pkce: PkceAuthRequest,
        email: str,
        password: str,
        start_url: str,
        start_form: dict[str, str] | None,
        referer_url: str,
        browser_headers: dict[str, str],
        allow_otp_challenge: bool,
        active_challenge: PendingOtpChallenge | None = None,
    ) -> str:
        """Drive Entra CIAM form/redirect steps until an OAuth authorization code is received."""
        post_headers = {
            **browser_headers,
            "Origin": _CIAM_ORIGIN,
            "Referer": referer_url,
        }
        current_url = start_url
        current_form: dict[str, str] | None = start_form

        for _ in range(6):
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
                _absorb_ciam_response_cookies(jar, step_resp)
                location = step_resp.headers.get("Location", "")
                if step_resp.status in (301, 302, 303, 307, 308) and location:
                    if location.startswith(ENTRA_REDIRECT_URI):
                        return extract_code_from_callback(
                            location, expected_state=pkce.state
                        )
                    current_url = urljoin(current_url, location)
                    current_form = None
                    continue

                _raise_if_unavailable(step_resp.status)
                step_html = await step_resp.text()
                step_url = str(step_resp.url)

            step_cfg = extract_entra_config(step_html)
            err_txt = step_cfg.get("sErrTxt")
            if err_txt:
                if active_challenge is not None:
                    # Rotate flowToken/ctx/canary/cookies in place so the user can retry cleanly
                    _, new_hidden, new_code_name = extract_entra_form(step_html)
                    if step_cfg:
                        active_challenge.step_cfg = {**active_challenge.step_cfg, **step_cfg}
                    if new_hidden:
                        active_challenge.hidden_inputs = new_hidden
                    if new_code_name:
                        active_challenge.code_field_name = new_code_name
                    new_cookies = serialize_ciam_cookies(jar)
                    if new_cookies:
                        active_challenge.cookies = new_cookies
                    next_url_raw = str(step_cfg.get("urlPost") or "").strip()
                    if next_url_raw:
                        active_challenge.post_url = urljoin(_CIAM_ORIGIN, next_url_raw)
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

            pgid = str(step_cfg.get("pgid") or step_cfg.get("hpgid") or "unknown")
            _, _, code_input_name = extract_entra_form(step_html)
            if _is_otp_challenge_page(pgid, step_cfg, code_input_name):
                challenge = self._build_otp_challenge(
                    pkce=pkce,
                    email=email,
                    password=password,
                    jar=jar,
                    referer_url=step_url,
                    pgid=pgid,
                    step_cfg=step_cfg,
                    step_html=step_html,
                )
                if allow_otp_challenge:
                    raise MaroAuthOtpRequiredError(challenge)
                raise MaroAuthError(
                    f"Microsoft Entra requested an email verification code (Entra page: {pgid}); "
                    "re-authenticate in Home Assistant to enter the code"
                )

            raise MaroAuthError(
                f"MARO sign-in required additional interaction (Entra page: {pgid}); "
                "please use Manual Browser PKCE"
            )

        raise MaroAuthError("MARO sign-in did not yield an authorization code")

    async def async_login_with_credentials(
        self,
        email: str,
        password: str,
        *,
        allow_otp_challenge: bool = False,
    ) -> TokenData:
        """Perform Entra CIAM PKCE sign-in with MARO email & password.

        MARO's Entra app registration is SPA-only, so refresh tokens expire after
        a hard 24-hour Microsoft Entra ceiling (AADSTS700084). This flow reuses
        persisted Entra session/affinity cookies when available, completes the
        standard Entra CIAM authorization-code + PKCE handshake over HTTPS in an
        isolated cookie jar, and raises `MaroAuthOtpRequiredError` when interactive
        callers (`allow_otp_challenge=True`) need to collect an emailed verification code.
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
        updated_cookies: dict[str, str] = {}
        jar = aiohttp.CookieJar(unsafe=True)
        restore_ciam_cookies(jar, self._session_cookies)
        try:
            async with aiohttp.ClientSession(cookie_jar=jar, timeout=timeout) as auth_session:
                # 1. Fetch Entra CIAM /authorize page (or capture immediate SSO code redirect)
                auth_page_url = pkce.authorize_url
                html = ""
                for _ in range(6):
                    async with auth_session.get(
                        auth_page_url,
                        headers=browser_headers,
                        allow_redirects=False,
                    ) as resp:
                        _absorb_ciam_response_cookies(jar, resp)
                        location = resp.headers.get("Location", "")
                        if resp.status in (301, 302, 303, 307, 308) and location:
                            if location.startswith(ENTRA_REDIRECT_URI):
                                code = extract_code_from_callback(
                                    location, expected_state=pkce.state
                                )
                                break
                            auth_page_url = urljoin(auth_page_url, location)
                            continue
                        _raise_if_unavailable(resp.status)
                        auth_page_url = str(resp.url)
                        html = await resp.text()
                        break

                if code is None:
                    cfg = extract_entra_config(html)
                    flow_token = str(cfg.get("sFT") or "")
                    ctx = str(cfg.get("sCtx") or "")
                    canary = str(cfg.get("canary") or "")
                    api_canary = str(cfg.get("apiCanary") or "")
                    session_id = str(cfg.get("sessionId") or "")
                    url_post = str(cfg.get("urlPost") or "")
                    url_gct = str(cfg.get("urlGetCredentialType") or "")
                    url_otc = str(cfg.get("urlGetOneTimeCode") or "")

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
                            _absorb_ciam_response_cookies(jar, gct_resp)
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
                                        otc_proofs = creds.get("OtcLoginEligibleProofs")
                                        if allow_otp_challenge and url_otc and otc_proofs:
                                            otc_req = {
                                                "login": clean_email,
                                                "flowToken": flow_token,
                                                "purpose": "eOTT_OtcLogin",
                                                "channel": "Email",
                                                "originalRequest": ctx,
                                                "isOtherIdpSupported": True,
                                            }
                                            async with auth_session.post(
                                                url_otc,
                                                json=otc_req,
                                                headers=gct_headers,
                                            ) as otc_resp:
                                                if otc_resp.status == 200:
                                                    otc_data = await otc_resp.json(content_type=None)
                                                    if isinstance(otc_data, dict) and otc_data.get("FlowToken"):
                                                        flow_token = str(otc_data["FlowToken"])
                                            step_cfg = {
                                                **cfg,
                                                "sFT": flow_token,
                                                "sCtx": ctx,
                                                "canary": canary,
                                                "sessionId": session_id,
                                                "urlPost": url_post,
                                                "arrProofs": otc_proofs,
                                            }
                                            challenge = self._build_otp_challenge(
                                                pkce=pkce,
                                                email=clean_email,
                                                password=password,
                                                jar=jar,
                                                referer_url=auth_page_url,
                                                pgid="OneTimeCode",
                                                step_cfg=step_cfg,
                                                step_html="",
                                                is_no_password=True,
                                            )
                                            raise MaroAuthOtpRequiredError(challenge)
                                        raise MaroAuthError(
                                            "This MARO account does not use password login "
                                            "(e.g. email code / social login); use Manual Browser PKCE"
                                        )

                    # 3. Submit email + password to Entra CIAM /login and handle KMSI / OTP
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
                    code = await self._async_follow_entra_steps(
                        auth_session=auth_session,
                        jar=jar,
                        pkce=pkce,
                        email=clean_email,
                        password=password,
                        start_url=post_url,
                        start_form=form_data,
                        referer_url=auth_page_url,
                        browser_headers=browser_headers,
                        allow_otp_challenge=allow_otp_challenge,
                    )

                updated_cookies = serialize_ciam_cookies(jar)
        except MaroAuthError:
            raise
        except (aiohttp.ClientError, TimeoutError, json.JSONDecodeError) as err:
            raise MaroAuthConnectionError(
                f"Network error signing into MARO Home: {str(err) or type(err).__name__}"
            ) from err

        if not code:
            raise MaroAuthError("MARO sign-in did not yield an authorization code")

        self._email = clean_email
        self._password = password
        if updated_cookies:
            self._session_cookies = updated_cookies
        return await self.async_exchange_code(
            code=code,
            code_verifier=pkce.code_verifier,
            redirect_uri=pkce.redirect_uri,
            auth_method=AUTH_METHOD_CREDENTIALS,
            session_cookies=self._session_cookies or None,
        )

    async def async_submit_otp_code(
        self,
        challenge: PendingOtpChallenge,
        otp_code: str,
    ) -> TokenData:
        """Complete an interactive Entra CIAM email verification code challenge."""
        cleaned_code = "".join(otp_code.split()).strip()
        if not cleaned_code:
            raise MaroAuthInvalidCredentialsError("Verification code must not be empty")
        if challenge.is_expired:
            raise MaroAuthError(
                "Verification code session expired; please start the sign-in again"
            )

        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        browser_headers = {
            "User-Agent": _BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
        }

        cfg = challenge.step_cfg
        form_data: dict[str, str] = dict(challenge.hidden_inputs)
        form_data.setdefault("i13", "0")
        form_data.setdefault("login", challenge.email)
        form_data.setdefault("loginfmt", challenge.email)
        form_data.setdefault("type", "24" if challenge.is_no_password else "27")
        form_data.setdefault("LoginOptions", "3")
        form_data.setdefault("NewUser", "1")
        form_data.setdefault("fspost", "0")
        form_data.setdefault("i21", "0")
        form_data.setdefault("CookieDisclosure", "0")
        form_data.setdefault("IsFidoSupported", "0")
        form_data.setdefault("isSignupPost", "0")

        if cfg.get("sFT"):
            ft_name = str(cfg.get("sFTName") or "flowToken")
            form_data[ft_name] = str(cfg["sFT"])
            form_data["flowToken"] = str(cfg["sFT"])
        if cfg.get("sCtx"):
            form_data["ctx"] = str(cfg["sCtx"])
        if cfg.get("canary"):
            canary_name = str(cfg.get("sCanaryTokenName") or "canary")
            form_data[canary_name] = str(cfg["canary"])
            form_data["canary"] = str(cfg["canary"])
        if cfg.get("sessionId"):
            form_data["hpgrequestid"] = str(cfg["sessionId"])

        proof = cfg.get("oProof")
        if not isinstance(proof, dict):
            proofs = cfg.get("arrProofs")
            if isinstance(proofs, list) and proofs and isinstance(proofs[0], dict):
                proof = proofs[0]
        if isinstance(proof, dict):
            if proof.get("type") is not None:
                form_data.setdefault("ProofType", str(proof["type"]))
            proof_data = proof.get("data") or proof.get("display")
            if proof_data:
                form_data.setdefault("SentProofID", str(proof_data))

        form_data[challenge.code_field_name or "otc"] = cleaned_code

        jar = aiohttp.CookieJar(unsafe=True)
        restore_ciam_cookies(jar, challenge.cookies)
        updated_cookies: dict[str, str] = {}
        try:
            async with aiohttp.ClientSession(cookie_jar=jar, timeout=timeout) as auth_session:
                code = await self._async_follow_entra_steps(
                    auth_session=auth_session,
                    jar=jar,
                    pkce=challenge.pkce,
                    email=challenge.email,
                    password=challenge.password,
                    start_url=challenge.post_url,
                    start_form=form_data,
                    referer_url=challenge.referer_url,
                    browser_headers=browser_headers,
                    allow_otp_challenge=False,
                    active_challenge=challenge,
                )
                updated_cookies = serialize_ciam_cookies(jar)
        except MaroAuthError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MaroAuthConnectionError(
                f"Network error submitting verification code: {str(err) or type(err).__name__}"
            ) from err

        self._email = challenge.email
        self._password = challenge.password
        if updated_cookies:
            self._session_cookies = updated_cookies
        return await self.async_exchange_code(
            code=code,
            code_verifier=challenge.pkce.code_verifier,
            redirect_uri=challenge.pkce.redirect_uri,
            auth_method=AUTH_METHOD_CREDENTIALS,
            session_cookies=self._session_cookies or None,
        )

    async def async_exchange_code(
        self,
        code: str,
        code_verifier: str,
        *,
        redirect_uri: str = ENTRA_REDIRECT_URI,
        auth_method: str = AUTH_METHOD_PKCE_SPA,
        session_cookies: dict[str, str] | None = None,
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
                _raise_if_unavailable(resp.status)
                payload = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            # A proxy or captive portal can answer with HTML instead of JSON.
            raise MaroAuthConnectionError(
                f"Network error exchanging authorization code: {str(err) or type(err).__name__}"
            ) from err

        if resp.status == 200 and isinstance(payload, dict) and "access_token" in payload:
            effective_cookies = (
                dict(session_cookies)
                if session_cookies is not None
                else (dict(self._session_cookies) if self._session_cookies else None)
            )
            token = TokenData.from_token_response(
                payload,
                auth_method=auth_method,
                session_cookies=effective_cookies,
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
        """Refresh access & ID tokens, trying silent SSO then credential login past 24h."""
        if not self._token_data or not self._token_data.refresh_token:
            sso_token = await self.async_silent_sso_login()
            if sso_token is not None:
                return sso_token
            if self.has_credentials:
                return await self._async_relogin()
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
                _raise_if_unavailable(resp.status)
                payload = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            # A proxy or captive portal can answer with HTML instead of JSON.
            raise MaroAuthConnectionError(
                f"Network error refreshing token: {str(err) or type(err).__name__}"
            ) from err

        if resp.status == 200 and isinstance(payload, dict) and "access_token" in payload:
            new_token = TokenData.from_token_response(
                payload,
                previous_refresh_token=self._token_data.refresh_token,
                previous_id_token=self._token_data.id_token,
                auth_method=auth_method,
                session_cookies=self._session_cookies or None,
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
            if self._session_cookies:
                _LOGGER.info(
                    "MARO SPA refresh token expired (%s); attempting silent Entra SSO renewal",
                    error or f"HTTP {resp.status}",
                )
                sso_token = await self.async_silent_sso_login()
                if sso_token is not None:
                    return sso_token
            if self.has_credentials:
                _LOGGER.info(
                    "MARO SPA refresh token expired (%s); silently re-authenticating with stored credentials",
                    error or f"HTTP {resp.status}",
                )
                return await self._async_relogin()
            raise MaroAuthExpiredError(f"Refresh token invalid or expired: {desc}")
        raise MaroAuthConnectionError(f"Token refresh failed: {desc}")

    async def _async_relogin(self) -> TokenData:
        """Sign in with the saved credentials. Only a real rejection asks the user to act."""
        try:
            return await self.async_login_with_credentials(
                self._email or "", self._password or ""
            )
        except MaroAuthConnectionError:
            raise
        except MaroAuthError as err:
            raise MaroAuthExpiredError(
                f"Automatic credential re-login failed after token expiry: {err}"
            ) from err

    async def async_get_valid_access_token(self, *, force_refresh: bool = False) -> str:
        """Return a valid Bearer access token, refreshing automatically when needed."""
        async with self._lock:
            if not self._token_data:
                sso_token = await self.async_silent_sso_login()
                if sso_token is None:
                    if self.has_credentials:
                        await self._async_relogin()
                    else:
                        raise MaroAuthExpiredError("Not authenticated")
            assert self._token_data is not None
            if force_refresh or self._token_data.is_expired:
                _LOGGER.debug("Refreshing MARO access token (force=%s)", force_refresh)
                await self.async_refresh_tokens()
            return self._token_data.access_token
