"""Tests for MaroApiClient covering all read & write endpoints and error handling."""

from __future__ import annotations

from datetime import date
import time

import aiohttp
from aioresponses import aioresponses
import pytest

from custom_components.maro_model_1.api import (
    MaroApiAuthError,
    MaroApiClient,
    MaroApiConnectionError,
    MaroApiError,
    MaroApiRateLimitError,
)
from custom_components.maro_model_1.auth import MaroAuthClient, TokenData
from custom_components.maro_model_1.const import API_BASE_URL, ENTRA_TOKEN_URL, FORUM_BASE_URL

from .conftest import (
    SAMPLE_ACCESS_TOKEN,
    SAMPLE_CHANGELOG,
    SAMPLE_COFFEES,
    SAMPLE_ID_TOKEN,
    SAMPLE_PROFILE_TEMPLATE,
    SAMPLE_ROASTERS,
    SAMPLE_STATS,
    SAMPLE_VIDEO,
    build_sample_shot,
    build_sample_shot_stats,
)


def _make_auth(session: aiohttp.ClientSession) -> MaroAuthClient:
    return MaroAuthClient(
        session,
        token_data=TokenData(
            access_token=SAMPLE_ACCESS_TOKEN,
            refresh_token="rt-1",
            id_token=SAMPLE_ID_TOKEN,
            expires_at=time.time() + 3600,
        ),
    )


async def test_all_read_endpoints() -> None:
    """Verify all MARO Home read endpoints parse correctly."""
    with aioresponses() as mocked:
        mocked.get(f"{API_BASE_URL}/api/v1/stats", payload=SAMPLE_STATS)
        mocked.get(
            f"{API_BASE_URL}/api/v1/shotStat?startDate=2026-11-01&endDate=2026-11-29",
            payload=build_sample_shot_stats(),
        )
        mocked.get(f"{API_BASE_URL}/api/v1/shots/latest", payload=build_sample_shot())
        mocked.get(
            f"{API_BASE_URL}/api/v2/shots/list?page=1&pageSize=10&search=&sortField=date&sortOrder=desc",
            payload={"items": [{"shotId": "geiwacu"}], "page": 1, "pageSize": 10, "totalCount": 1, "totalPages": 1},
        )
        mocked.get(f"{API_BASE_URL}/api/v1/shots/detail/geiwacu", payload=build_sample_shot())
        mocked.get(f"{API_BASE_URL}/api/v1/share/shots/geiwacu", payload=build_sample_shot(shared=True))
        mocked.get(f"{API_BASE_URL}/api/v1/share/template-app/geiwacu", payload=SAMPLE_PROFILE_TEMPLATE)
        mocked.get(
            f"{API_BASE_URL}/api/v2/share/search?curated=true&page=1&pageSize=5&q=MARO&recipesOnly=true",
            payload={"items": [{"shotId": "mixmixa"}], "page": 1, "pageSize": 5, "totalCount": 1, "totalPages": 1},
        )
        mocked.get(f"{API_BASE_URL}/api/v1/yourMaroYear", status=404)
        mocked.get(f"{API_BASE_URL}/api/v1/coffees", payload=SAMPLE_COFFEES)
        mocked.get(f"{API_BASE_URL}/api/v1/coffee-search?q=MIX", payload={"coffees": SAMPLE_COFFEES})
        mocked.get(f"{API_BASE_URL}/api/v1/roasters", payload=SAMPLE_ROASTERS)
        mocked.get(f"{API_BASE_URL}/api/v1/forum/changelog", payload=SAMPLE_CHANGELOG)
        mocked.get(f"{API_BASE_URL}/api/v1/events", payload=[])
        mocked.get(f"{API_BASE_URL}/api/v1/video/latest", payload=SAMPLE_VIDEO)
        mocked.get(f"{FORUM_BASE_URL}/posts.json", payload={"latest_posts": [{"id": 1, "topic_title": "Hi"}]})

        async with aiohttp.ClientSession() as session:
            client = MaroApiClient(session, _make_auth(session))
            assert len(await client.async_get_stats()) == 1
            stats_range = await client.async_get_shot_stats(
                start_date=date(2026, 11, 1), end_date=date(2026, 11, 28), force_refresh=True
            )
            assert "daily" in stats_range
            latest = await client.async_get_latest_shot(force_refresh=True)
            assert latest is not None and latest["shotId"] == "geiwacu"
            listed = await client.async_get_shots_list(page=1, page_size=10)
            assert listed["totalCount"] == 1
            assert (await client.async_get_shot_detail("geiwacu"))["shotId"] == "geiwacu"
            assert (await client.async_get_shared_shot("geiwacu"))["shared"] is True
            assert (await client.async_get_profile_template("geiwacu"))["name"] == "Espresso geiwacu"
            # Empty query returns cleanly without hitting API
            empty_search = await client.async_search_profiles(query="  ")
            assert empty_search["shots"] == []
            prof = await client.async_search_profiles(query="MARO", recipes_only=True, curated=True, page_size=5)
            assert prof["shots"][0]["shotId"] == "mixmixa"
            assert await client.async_get_maro_year() is None
            assert len(await client.async_get_coffees()) == 1
            assert len(await client.async_search_coffees("MIX")) == 1
            assert len(await client.async_get_roasters()) == 1
            assert len(await client.async_get_changelog()) == 1
            assert await client.async_get_events() == []
            assert (await client.async_get_latest_video())["videoId"] == "tekMsfDmRbs"
            assert len(await client.async_get_forum_posts()) == 1


@pytest.mark.parametrize(
    ("first", "last", "exclusive"),
    [
        ("2026-12-11", "2026-12-11", "2026-12-12"),
        ("2026-12-05", "2026-12-11", "2026-12-12"),
        ("2026-11-12", "2026-12-11", "2026-12-12"),
        ("2026-12-31", "2026-12-31", "2027-01-01"),
        ("2028-02-28", "2028-02-29", "2028-03-01"),
        ("2026-01-01", "2026-04-10", "2026-04-11"),
    ],
)
async def test_stats_include_final_calendar_day(first: str, last: str, exclusive: str) -> None:
    """Only the outgoing HTTP request uses an exclusive stop date."""
    daily = [{"date": last, "recordCount": 3, "totalDose": 54}]
    with aioresponses() as mocked:
        mocked.get(
            f"{API_BASE_URL}/api/v1/shotStat?startDate={first}&endDate={exclusive}",
            payload={"daily": daily},
        )
        async with aiohttp.ClientSession() as session:
            api = MaroApiClient(session, _make_auth(session))
            assert await api.async_get_shot_stats(start_date=first, end_date=last) == {"daily": daily}


async def test_all_write_endpoints_and_validation() -> None:
    """Verify non-destructive MARO Home write endpoints & client-side input validation."""
    with aioresponses() as mocked:
        mocked.patch(f"{API_BASE_URL}/api/v1/share/shots/geiwacu", payload={"shotId": "geiwacu", "shared": True})
        mocked.patch(f"{API_BASE_URL}/api/v1/share/recipe/geiwacu", payload={"shotId": "geiwacu", "markedAsRecipe": True})
        mocked.post(f"{API_BASE_URL}/api/v1/coffees", payload={"id": "c1", "name": "Ethiopia"})
        mocked.patch(f"{API_BASE_URL}/api/v1/users/my-displayname", payload={"newName": "Max Barista"})

        async with aiohttp.ClientSession() as session:
            client = MaroApiClient(session, _make_auth(session))
            assert (await client.async_set_shot_shared("geiwacu", True))["shared"] is True
            assert (await client.async_set_shot_recipe("geiwacu", True))["markedAsRecipe"] is True
            assert (await client.async_create_coffee({"name": "Ethiopia"}))["id"] == "c1"
            assert (await client.async_change_display_name("  Max   Barista  "))["newName"] == "Max Barista"

            with pytest.raises(ValueError):
                await client.async_change_display_name("   ")

            # Destructive methods intentionally removed
            assert not hasattr(client, "async_delete_shot")
            assert not hasattr(client, "async_register_machine")
            assert not hasattr(client, "async_remove_machine")


async def test_latest_shot_enrichment_does_not_change_etag_snapshot() -> None:
    """The list's flags must be reconstructed on every 304 response."""
    url = f"{API_BASE_URL}/api/v1/shots/latest"
    with aioresponses() as mocked:
        mocked.get(url, payload={"shotId": "one"}, headers={"ETag": '"v1"'})
        mocked.get(url, status=304)
        async with aiohttp.ClientSession() as session:
            api = MaroApiClient(session, _make_auth(session))
            first = await api.async_get_latest_shot()
            assert first is not None
            first.update(markedAsRecipe=True, shared=True)
            assert await api.async_get_latest_shot() == {"shotId": "one"}
            with pytest.raises(ValueError):
                await api.async_get_shot_stats(start_date="2026-12-01")


async def test_api_etag_304_and_429_retry_after() -> None:
    """Verify conditional GET ETag/304 caching and HTTP 429 Retry-After backoff."""
    with aioresponses() as mocked:
        mocked.get(
            f"{API_BASE_URL}/api/v1/stats",
            status=200,
            payload=SAMPLE_STATS,
            headers={"ETag": '"stats-v1"'},
        )
        mocked.get(f"{API_BASE_URL}/api/v1/stats", status=304)
        mocked.get(
            f"{API_BASE_URL}/api/v1/coffees",
            status=429,
            headers={"Retry-After": "120"},
        )

        async with aiohttp.ClientSession() as session:
            client = MaroApiClient(session, _make_auth(session))
            first = await client.async_get_stats()
            second = await client.async_get_stats()
            assert first == second
            assert second[0]["version"] == "2.1.37"

            # Verify second call sent If-None-Match header
            stats_calls = [
                call for key, calls in mocked.requests.items() if str(key[1]).endswith("/api/v1/stats") for call in calls
            ]
            assert len(stats_calls) == 2
            assert stats_calls[1].kwargs["headers"].get("If-None-Match") == '"stats-v1"'

            # HTTP 429 parses Retry-After and records client backoff window
            with pytest.raises(MaroApiRateLimitError) as exc_info:
                await client.async_get_coffees()
            assert exc_info.value.retry_after == 120.0
            assert client.rate_limited_remaining > 100.0


async def test_api_401_triggers_refresh_and_retry() -> None:
    """Verify a 401 response refreshes the token once and succeeds on retry."""
    with aioresponses() as mocked:
        mocked.get(f"{API_BASE_URL}/api/v1/stats", status=401)
        mocked.post(
            ENTRA_TOKEN_URL,
            status=200,
            payload={"access_token": "fresh-token", "refresh_token": "rt-2", "expires_in": 3600},
        )
        mocked.get(f"{API_BASE_URL}/api/v1/stats", status=200, payload=SAMPLE_STATS)

        async with aiohttp.ClientSession() as session:
            client = MaroApiClient(session, _make_auth(session))
            res = await client.async_get_stats()
            assert res[0]["version"] == "2.1.37"


async def test_api_403_and_500_error_types() -> None:
    """Verify 403 maps to MaroApiAuthError and 500 to MaroApiError."""
    with aioresponses() as mocked:
        mocked.get(f"{API_BASE_URL}/api/v1/stats", status=403)
        mocked.get(f"{API_BASE_URL}/api/v1/coffees", status=500, body="Server down")

        async with aiohttp.ClientSession() as session:
            client = MaroApiClient(session, _make_auth(session))
            with pytest.raises(MaroApiAuthError):
                await client.async_get_stats()
            with pytest.raises(MaroApiError):
                await client.async_get_coffees()


@pytest.mark.parametrize(
    "outage",
    [
        pytest.param({"exception": aiohttp.ClientConnectionError("down")}, id="network"),
        pytest.param({"exception": TimeoutError()}, id="timeout"),
        pytest.param({"status": 502, "body": "<html>bad gateway</html>"}, id="html-502"),
        pytest.param({"status": 200, "body": "<html>captive portal</html>"}, id="html-200"),
    ],
)
@pytest.mark.parametrize("rejected_token", [False, True], ids=["expired", "after-401"])
async def test_token_refresh_outage_is_a_connection_error(outage, rejected_token) -> None:
    """Every caller handles MaroApiError. Nothing else may escape from a request."""
    async with aiohttp.ClientSession() as session:
        auth = _make_auth(session)
        if not rejected_token:
            auth.token_data.expires_at = 0.0
        with aioresponses() as mocked:
            if rejected_token:
                mocked.get(f"{API_BASE_URL}/api/v1/stats", status=401)
            mocked.post(ENTRA_TOKEN_URL, **outage)
            with pytest.raises(MaroApiConnectionError):
                await MaroApiClient(session, auth).async_get_stats()


async def test_malformed_json_is_an_api_error() -> None:
    """A truncated answer must not surface as a JSON parser exception."""
    async with aiohttp.ClientSession() as session:
        with aioresponses() as mocked:
            mocked.get(f"{API_BASE_URL}/api/v1/stats", body='[{"machineId":', content_type="application/json")
            with pytest.raises(MaroApiError, match="Invalid JSON"):
                await MaroApiClient(session, _make_auth(session)).async_get_stats()
