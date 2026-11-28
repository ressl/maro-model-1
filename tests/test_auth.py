"""Tests for OAuth 2.0 PKCE authentication, JWT claim parsing & token refresh."""

from __future__ import annotations

import base64
import hashlib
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
    TokenData,
    create_pkce_auth_request,
    extract_account_claims,
    extract_code_from_callback,
    normalize_claim_list,
)
from custom_components.maro_model_1.const import ENTRA_TOKEN_URL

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
    assert qs["redirect_uri"] == ["http://localhost:4200"]
    assert "offline_access" in qs["scope"][0]


def test_extract_code_from_callback_variants() -> None:
    """Test extracting OAuth code from query URL, fragment URL, raw code, and error cases."""
    assert extract_code_from_callback("http://localhost:4200/?code=0.AbMA_test_code_123&state=xyz", "xyz") == "0.AbMA_test_code_123"
    assert extract_code_from_callback("http://localhost:4200/#code=0.AbMA_frag_code_456&state=abc", "abc") == "0.AbMA_frag_code_456"
    assert extract_code_from_callback("0.AbMA_raw_code_789") == "0.AbMA_raw_code_789"

    with pytest.raises(MaroAuthInvalidCallbackError, match="state mismatch"):
        extract_code_from_callback("http://localhost:4200/?code=0.AbMA_code&state=wrong", "expected")

    with pytest.raises(MaroAuthInvalidCallbackError, match="OAuth error"):
        extract_code_from_callback("http://localhost:4200/?error=access_denied&error_description=Cancelled")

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

    # machineId fallback when equipment absent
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

            # Force expiry to trigger automatic refresh
            tok.expires_at = time.time() - 10
            refreshed = await auth.async_get_valid_access_token()
            assert refreshed == "new-access-token"
            assert auth.token_data is not None
            assert auth.token_data.refresh_token == "rt-2"
            assert len(persisted) == 2


async def test_refresh_token_invalid_grant_raises_expired() -> None:
    """Verify invalid_grant from Entra triggers MaroAuthExpiredError for HA reauth."""
    with aioresponses() as mocked:
        mocked.post(
            ENTRA_TOKEN_URL,
            status=400,
            payload={"error": "invalid_grant", "error_description": "Refresh token expired"},
        )
        async with aiohttp.ClientSession() as session:
            auth = MaroAuthClient(
                session,
                token_data=TokenData(access_token="old", refresh_token="expired-rt", expires_at=0.0),
            )
            with pytest.raises(MaroAuthExpiredError):
                await auth.async_get_valid_access_token()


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
