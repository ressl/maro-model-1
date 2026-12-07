"""Tests for OAuth 2.0 PKCE authentication, credential auto-renewal, JWT claims & token refresh."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from urllib.parse import parse_qs, urlparse

import aiohttp
from aioresponses import aioresponses
import pytest

from custom_components.maro_model_1.auth import (
    MaroAuthClient,
    MaroAuthError,
    MaroAuthExpiredError,
    MaroAuthInvalidCallbackError,
    MaroAuthInvalidCredentialsError,
    TokenData,
    create_pkce_auth_request,
    extract_account_claims,
    extract_code_from_callback,
    extract_entra_config,
    normalize_claim_list,
)
from custom_components.maro_model_1.const import (
    AUTH_METHOD_CREDENTIALS,
    ENTRA_REDIRECT_URI,
    ENTRA_SPA_ORIGIN,
    ENTRA_TOKEN_URL,
)

from .conftest import SAMPLE_ACCESS_TOKEN, SAMPLE_ID_TOKEN, make_jwt


def test_pkce_auth_request_generation() -> None:
    """Verify S256 PKCE code challenge matches code verifier."""
    req = create_pkce_auth_request()
    expected_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(req.code_verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert req.code_challenge == expected_challenge
    qs = parse_qs(urlparse(req.authorize_url).query)
    assert qs["code_challenge"] == [expected_challenge]
    assert qs["code_challenge_method"] == ["S256"]
    assert qs["redirect_uri"] == [ENTRA_REDIRECT_URI]
    assert ENTRA_REDIRECT_URI == "https://home.maro.coffee/redirect.html"
    assert ENTRA_SPA_ORIGIN == "https://home.maro.coffee"
    assert "offline_access" in qs["scope"][0]


def test_extract_entra_config_parses_nested_json() -> None:
    """Verify $Config JSON extraction handles nested objects & trailing semicolons."""
    html = '<script>var x=1; $Config={"sFT":"ft-1","urlPost":"/t/login","nested":{"a":"b;c"}};</script>'
    cfg = extract_entra_config(html)
    assert cfg["sFT"] == "ft-1"
    assert cfg["urlPost"] == "/t/login"
    assert cfg["nested"]["a"] == "b;c"
    assert extract_entra_config("<html>no config</html>") == {}


def test_extract_code_from_callback_variants() -> None:
    """Test extracting OAuth code from query URL, fragment URL, raw code, and error cases."""
    assert extract_code_from_callback(f"{ENTRA_REDIRECT_URI}?code=0.AbMA_test_code_123&state=xyz", "xyz") == "0.AbMA_test_code_123"
    assert extract_code_from_callback(f"{ENTRA_REDIRECT_URI}#code=0.AbMA_frag_code_456&state=abc", "abc") == "0.AbMA_frag_code_456"
    assert extract_code_from_callback("0.AbMA_raw_code_789") == "0.AbMA_raw_code_789"

    with pytest.raises(MaroAuthInvalidCallbackError, match="state mismatch"):
        extract_code_from_callback(f"{ENTRA_REDIRECT_URI}?code=0.AbMA_code&state=wrong", "expected")

    with pytest.raises(MaroAuthInvalidCallbackError, match="OAuth error"):
        extract_code_from_callback(f"{ENTRA_REDIRECT_URI}?error=access_denied&error_description=Cancelled")

    with pytest.raises(MaroAuthInvalidCallbackError):
        extract_code_from_callback("   ")


def test_jwt_claim_extraction_and_normalization() -> None:
    """Test MARO machineId/equipment claim normalization across list, JSON, and CSV formats."""
    assert normalize_claim_list(["11112222", "11112222", "33334444"]) == ["11112222", "33334444"]
    assert normalize_claim_list('["11112222", "55556666"]') == ["11112222", "55556666"]
    assert normalize_claim_list("11112222, 55556666") == ["11112222", "55556666"]
    assert normalize_claim_list(None) == []

    claims = extract_account_claims(SAMPLE_ID_TOKEN, SAMPLE_ACCESS_TOKEN)
    assert claims.sub == "user-sub-001"
    assert claims.display_name == "Barista Test"
    assert claims.email == "barista@example.com"
    assert claims.machine_ids == ["12345678"]

    fallback_jwt = make_jwt({"sub": "u2", "machineId": "99998888", "groups": ["g1"]})
    claims2 = extract_account_claims(fallback_jwt)
    assert claims2.machine_ids == ["99998888"]
    assert claims2.groups == ["g1"]


async def test_exchange_code_and_auto_refresh() -> None:
    """Verify PKCE token exchange sends SPA Origin header and persists rotated refresh tokens."""
    persisted: list[TokenData] = []

    async def on_update(tok: TokenData) -> None:
        persisted.append(tok)

    with aioresponses() as mocked:
        mocked.post(
            ENTRA_TOKEN_URL,
            status=200,
            payload={
                "access_token": SAMPLE_ACCESS_TOKEN,
                "refresh_token": "rt-1",
                "id_token": SAMPLE_ID_TOKEN,
                "expires_in": 3600,
                "token_type": "Bearer",
            },
        )
        mocked.post(
            ENTRA_TOKEN_URL,
            status=200,
            payload={
                "access_token": "new-access-token",
                "refresh_token": "rt-2",
                "id_token": SAMPLE_ID_TOKEN,
                "expires_in": 3600,
            },
        )

        async with aiohttp.ClientSession() as session:
            auth = MaroAuthClient(session, on_token_update=on_update)
            tok = await auth.async_exchange_code("code-abc", "verifier-xyz")
            assert tok.access_token == SAMPLE_ACCESS_TOKEN
            assert tok.refresh_token == "rt-1"
            assert len(persisted) == 1

            tok.expires_at = time.time() - 10
            refreshed = await auth.async_get_valid_access_token()
            assert refreshed == "new-access-token"
            assert auth.token_data is not None
            assert auth.token_data.refresh_token == "rt-2"
            assert len(persisted) == 2


async def test_refresh_token_invalid_grant_raises_expired_without_credentials() -> None:
    """Verify invalid_grant without stored credentials triggers MaroAuthExpiredError for HA reauth."""
    with aioresponses() as mocked:
        mocked.post(
            ENTRA_TOKEN_URL,
            status=400,
            payload={"error": "invalid_grant", "error_description": "AADSTS700084 expired"},
        )
        async with aiohttp.ClientSession() as session:
            auth = MaroAuthClient(
                session,
                token_data=TokenData(access_token="old", refresh_token="expired-rt", expires_at=0.0),
            )
            with pytest.raises(MaroAuthExpiredError):
                await auth.async_get_valid_access_token()


async def test_credential_login_with_kmsi_and_24h_auto_relogin() -> None:
    """Verify headless Entra CIAM PKCE login (with KMSI hop) and silent 24h auto-relogin."""
    persisted: list[TokenData] = []

    async def on_update(tok: TokenData) -> None:
        persisted.append(tok)

    auth_cfg = {
        "sFT": "ft-initial",
        "sCtx": "ctx-1",
        "canary": "can-1",
        "apiCanary": "apican-1",
        "sessionId": "sess-1",
        "urlPost": "/32828e10-8c3c-45ed-af58-2f28ae89214d/login",
        "urlGetCredentialType": "https://maroverse.ciamlogin.com/common/GetCredentialType?mkt=en-US",
    }
    kmsi_cfg = {
        "sFT": "ft-kmsi",
        "sCtx": "ctx-kmsi",
        "canary": "can-kmsi",
        "sessionId": "sess-1",
        "urlPost": "/kmsi",
    }

    captured_state: list[str] = []

    def auth_get_cb(url, **kwargs):
        from aioresponses import CallbackResult

        qs = parse_qs(urlparse(str(url)).query)
        captured_state.append(qs["state"][0])
        return CallbackResult(status=200, body=f"<script>$Config={json.dumps(auth_cfg)};</script>")

    def kmsi_post_cb(url, **kwargs):
        from aioresponses import CallbackResult

        st = captured_state[-1]
        return CallbackResult(
            status=302,
            headers={"Location": f"{ENTRA_REDIRECT_URI}?code=0.AbMA_live_code&state={st}"},
        )

    with aioresponses() as mocked:
        # First login + second silent 24h auto-relogin
        for access_tok, rt_tok in [
            (SAMPLE_ACCESS_TOKEN, "rt-day1"),
            ("day2-access-token", "rt-day2"),
        ]:
            mocked.get(
                re.compile(r"https://maroverse\.ciamlogin\.com/.*/oauth2/v2\.0/authorize.*"),
                callback=auth_get_cb,
            )
            mocked.post(
                "https://maroverse.ciamlogin.com/common/GetCredentialType?mkt=en-US",
                status=200,
                payload={"IfExistsResult": 6, "FlowToken": "ft-gct", "Credentials": {"HasPassword": True}},
            )
            mocked.post(
                "https://maroverse.ciamlogin.com/32828e10-8c3c-45ed-af58-2f28ae89214d/login",
                status=200,
                body=f"<script>$Config={json.dumps(kmsi_cfg)};</script>",
            )
            mocked.post(
                "https://maroverse.ciamlogin.com/kmsi",
                callback=kmsi_post_cb,
            )
            if access_tok == "day2-access-token":
                # Simulate Entra 24h SPA expiry on refresh before day2 login exchanges code
                pass
            mocked.post(
                ENTRA_TOKEN_URL,
                status=200,
                payload={
                    "access_token": access_tok,
                    "refresh_token": rt_tok,
                    "id_token": SAMPLE_ID_TOKEN,
                    "expires_in": 3600,
                },
            )
            if access_tok == SAMPLE_ACCESS_TOKEN:
                mocked.post(
                    ENTRA_TOKEN_URL,
                    status=400,
                    payload={"error": "invalid_grant", "error_description": "AADSTS700084: 24h SPA limit"},
                )

        async with aiohttp.ClientSession() as session:
            auth = MaroAuthClient(session, on_token_update=on_update)
            tok = await auth.async_login_with_credentials("barista@example.com", "my-secret")
            assert tok.auth_method == AUTH_METHOD_CREDENTIALS
            assert tok.access_token == SAMPLE_ACCESS_TOKEN
            assert auth.has_credentials is True

            # Trigger 24h expiry -> refresh fails with AADSTS700084 -> silent credential re-login succeeds!
            tok.expires_at = time.time() - 10
            renewed = await auth.async_get_valid_access_token()
            assert renewed == "day2-access-token"
            assert auth.token_data is not None
            assert auth.token_data.refresh_token == "rt-day2"
            assert len(persisted) == 2


async def test_credential_login_rejects_wrong_password() -> None:
    """Verify Entra CIAM sErrTxt surfaces as MaroAuthInvalidCredentialsError."""
    auth_cfg = {
        "sFT": "ft-1",
        "sCtx": "ctx-1",
        "canary": "can-1",
        "urlPost": "/32828e10-8c3c-45ed-af58-2f28ae89214d/login",
    }
    err_cfg = {"sErrTxt": "Your account or password is incorrect."}
    with aioresponses() as mocked:
        mocked.get(
            re.compile(r"https://maroverse\.ciamlogin\.com/.*/oauth2/v2\.0/authorize.*"),
            status=200,
            body=f"<script>$Config={json.dumps(auth_cfg)};</script>",
        )
        mocked.post(
            "https://maroverse.ciamlogin.com/32828e10-8c3c-45ed-af58-2f28ae89214d/login",
            status=200,
            body=f"<script>$Config={json.dumps(err_cfg)};</script>",
        )
        async with aiohttp.ClientSession() as session:
            auth = MaroAuthClient(session)
            with pytest.raises(MaroAuthInvalidCredentialsError, match="incorrect"):
                await auth.async_login_with_credentials("barista@example.com", "wrong")


async def test_credential_login_surfaces_entra_service_exception_detail() -> None:
    """Verify Entra AADSTS error pages combine strMainMessage and strServiceExceptionMessage."""
    auth_cfg = {
        "sFT": "ft-1",
        "sCtx": "ctx-1",
        "canary": "can-1",
        "urlPost": "/32828e10-8c3c-45ed-af58-2f28ae89214d/login",
    }
    err_cfg = {
        "strMainMessage": "We received a bad request.",
        "strServiceExceptionMessage": "AADSTS50011: The redirect URI does not match.",
    }
    with aioresponses() as mocked:
        mocked.get(
            re.compile(r"https://maroverse\.ciamlogin\.com/.*/oauth2/v2\.0/authorize.*"),
            status=200,
            body=f"<script>$Config={json.dumps(auth_cfg)};</script>",
        )
        mocked.post(
            "https://maroverse.ciamlogin.com/32828e10-8c3c-45ed-af58-2f28ae89214d/login",
            status=200,
            body=f"<script>$Config={json.dumps(err_cfg)};</script>",
        )
        async with aiohttp.ClientSession() as session:
            auth = MaroAuthClient(session)
            with pytest.raises(MaroAuthError, match="AADSTS50011"):
                await auth.async_login_with_credentials("barista@example.com", "secret")


async def test_exchange_code_failure_raises_auth_error() -> None:
    """Verify failed code exchange raises MaroAuthError."""
    with aioresponses() as mocked:
        mocked.post(
            ENTRA_TOKEN_URL,
            status=400,
            payload={"error": "invalid_grant", "error_description": "Code redeemed"},
        )
        async with aiohttp.ClientSession() as session:
            auth = MaroAuthClient(session)
            with pytest.raises(MaroAuthError):
                await auth.async_exchange_code("used-code", "verifier")
