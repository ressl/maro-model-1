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
    MaroApiError,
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
            f"{API_BASE_URL}/api/v1/shotStat?startDate=2026-11-01&endDate=2026-11-28",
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


async def test_all_write_endpoints_and_validation() -> None:
    """Verify all MARO Home write endpoints & client-side input validation."""
    with aioresponses() as mocked:
        mocked.patch(f"{API_BASE_URL}/api/v1/share/shots/geiwacu", payload={"shotId": "geiwacu", "shared": True})
        mocked.patch(f"{API_BASE_URL}/api/v1/share/recipe/geiwacu", payload={"shotId": "geiwacu", "markedAsRecipe": True})
        mocked.delete(f"{API_BASE_URL}/api/v1/shots/detail/geiwacu", status=204)
        mocked.post(f"{API_BASE_URL}/api/v1/coffees", payload={"id": "c1", "name": "Ethiopia"})
        mocked.patch(f"{API_BASE_URL}/api/v1/users/my-displayname", payload={"newName": "Max Barista"})
        mocked.post(f"{API_BASE_URL}/api/v1/machine/app/12345678", payload={"status": "ok"})
        mocked.delete(f"{API_BASE_URL}/api/v1/machine/12345678", status=204)

        async with aiohttp.ClientSession() as session:
            client = MaroApiClient(session, _make_auth(session))
            assert (await client.async_set_shot_shared("geiwacu", True))["shared"] is True
            assert (await client.async_set_shot_recipe("geiwacu", True))["markedAsRecipe"] is True
            await client.async_delete_shot("geiwacu")
            assert (await client.async_create_coffee({"name": "Ethiopia"}))["id"] == "c1"
            assert (await client.async_change_display_name("  Max   Barista  "))["newName"] == "Max Barista"
            assert await client.async_register_machine("12345678") == {"status": "ok"}
            await client.async_remove_machine("12345678")

            with pytest.raises(ValueError):
                await client.async_change_display_name("   ")
            with pytest.raises(ValueError):
                await client.async_register_machine("123")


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
