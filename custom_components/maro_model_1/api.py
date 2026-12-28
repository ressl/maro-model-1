"""Async HTTP API client for MARO Home (https://community-api.maro.coffee)."""

from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
import logging
import time
from typing import Any
from urllib.parse import quote, urlencode

import aiohttp

from .auth import MaroAuthClient, MaroAuthConnectionError, MaroAuthError
from .const import (
    API_BASE_URL,
    DEFAULT_RATE_LIMIT_BACKOFF_SECONDS,
    ETAG_CACHE_SIZE,
    FORUM_BASE_URL,
    INTEGRATION_VERSION,
    MAX_DATE_RANGE_DAYS,
    MAX_RATE_LIMIT_BACKOFF_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    SHARE_BASE_URL,
)

_LOGGER = logging.getLogger(__name__)


class MaroApiError(Exception):
    """Base error for MARO API requests."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class MaroApiAuthError(MaroApiError):
    """Raised on HTTP 401/403 after retry."""


class MaroApiNotFoundError(MaroApiError):
    """Raised on HTTP 404."""


class MaroApiConnectionError(MaroApiError):
    """Raised on network/timeout errors."""


class MaroApiRateLimitError(MaroApiError):
    """Raised on HTTP 429 Too Many Requests with Retry-After backoff metadata."""

    def __init__(self, message: str, *, status: int = 429, retry_after: float = 60.0) -> None:
        super().__init__(message, status=status)
        self.retry_after = retry_after


def _parse_retry_after(header_value: str | None) -> float:
    """Parse HTTP Retry-After header (seconds or HTTP-date) into clamped seconds."""
    if not header_value:
        return float(DEFAULT_RATE_LIMIT_BACKOFF_SECONDS)
    raw = header_value.strip()
    try:
        seconds = float(raw)
    except ValueError:
        try:
            dt = parsedate_to_datetime(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            seconds = (dt - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError):
            seconds = float(DEFAULT_RATE_LIMIT_BACKOFF_SECONDS)
    return max(5.0, min(float(MAX_RATE_LIMIT_BACKOFF_SECONDS), seconds))


def _etag_cache_key(url: str, params: dict[str, str] | None) -> str:
    """Build a deterministic cache key for conditional GET ETag caching."""
    if not params:
        return url
    return f"{url}?{urlencode(sorted(params.items()))}"


def validate_stats_range(start: date | str | None, end: date | str | None) -> tuple[str, str]:
    """Validate an inclusive MARO date range and return canonical calendar dates."""
    if start is None or end is None:
        raise ValueError("start_date and end_date must be supplied together")
    try:
        first, last = date.fromisoformat(str(start)), date.fromisoformat(str(end))
    except ValueError as err:
        raise ValueError("start_date and end_date must be YYYY-MM-DD") from err
    if first.isoformat() != str(start) or last.isoformat() != str(end):
        raise ValueError("start_date and end_date must be YYYY-MM-DD")
    if last < first:
        raise ValueError("end_date must not precede start_date")
    if last == date.max:
        raise ValueError("end_date must have a representable following day")
    if (last - first).days >= MAX_DATE_RANGE_DAYS:
        raise ValueError(f"Date range exceeds MARO limit of {MAX_DATE_RANGE_DAYS} days")
    return first.isoformat(), last.isoformat()


def _extract_list(payload: Any, preferred_key: str) -> list[dict[str, Any]]:
    """Mirror MARO Home's CoffeeRoasterService.extractList helper."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in (preferred_key, "items", "data", "results"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                return [item for item in candidate if isinstance(item, dict)]
    return []


class MaroApiClient:
    """Full-featured async API client for MARO Home read & write operations."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        auth: MaroAuthClient,
        *,
        api_base_url: str = API_BASE_URL,
        forum_base_url: str = FORUM_BASE_URL,
    ) -> None:
        """Initialize the MARO API client."""
        self._session = session
        self._auth = auth
        self.paused = False
        self._api_base_url = api_base_url.rstrip("/")
        self._forum_base_url = forum_base_url.rstrip("/")
        self._etag_cache: OrderedDict[str, tuple[str, Any]] = OrderedDict()
        self._rate_limited_until: float = 0.0

    @property
    def rate_limited_remaining(self) -> float:
        """Return remaining HTTP 429 Retry-After backoff in seconds (0 if not limited)."""
        return max(0.0, self._rate_limited_until - time.monotonic())

    @staticmethod
    def build_share_url(shot_id: str) -> str:
        """Build the public share.maro.coffee URL for a shot."""
        return f"{SHARE_BASE_URL}/{quote(shot_id, safe='')}"

    async def _async_access_token(self, *, force_refresh: bool = False) -> str:
        """Return a token, keeping a temporary sign-in failure apart from rejected credentials."""
        try:
            return await self._auth.async_get_valid_access_token(force_refresh=force_refresh)
        except MaroAuthConnectionError as err:
            raise MaroApiConnectionError(str(err)) from err
        except MaroAuthError as err:
            raise MaroApiAuthError(str(err), status=401) from err

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        json_data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        auth: bool = True,
        retry_on_401: bool = True,
    ) -> Any:
        """Perform an HTTP request with automatic token refresh & error translation."""
        if self.paused:
            raise MaroApiError("MARO Home Cloud paused")
        req_headers: dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": f"HomeAssistant-MaroModel1/{INTEGRATION_VERSION}",
        }
        if headers:
            req_headers.update(headers)

        is_get = method.upper() == "GET"
        force_bypass = bool(req_headers.get("x-force-refresh"))
        cache_key = _etag_cache_key(url, params) if is_get else ""
        if is_get and not force_bypass and cache_key in self._etag_cache:
            cached_etag, _ = self._etag_cache[cache_key]
            req_headers["If-None-Match"] = cached_etag

        if auth:
            access_token = await self._async_access_token()
            req_headers["Authorization"] = f"Bearer {access_token}"

        if self.paused:
            raise MaroApiError("MARO Home Cloud paused")
        timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
        try:
            async with self._session.request(
                method,
                url,
                params=params,
                json=json_data,
                headers=req_headers,
                timeout=timeout,
            ) as resp:
                if self.paused:
                    raise MaroApiError("MARO Home Cloud paused")
                if resp.status == 401 and auth and retry_on_401:
                    _LOGGER.debug("MARO API returned 401 for %s, refreshing token and retrying", url)
                    await self._async_access_token(force_refresh=True)
                    return await self._request(
                        method,
                        url,
                        params=params,
                        json_data=json_data,
                        headers=headers,
                        auth=auth,
                        retry_on_401=False,
                    )

                if resp.status == 304 and is_get and cache_key in self._etag_cache:
                    self._etag_cache.move_to_end(cache_key)
                    return self._etag_cache[cache_key][1]

                if resp.status == 204:
                    return None

                if resp.status == 401:
                    raise MaroApiAuthError("Unauthorized (401)", status=401)
                if resp.status == 403:
                    raise MaroApiAuthError("Forbidden (403)", status=403)
                if resp.status == 404:
                    raise MaroApiNotFoundError(f"Resource not found: {url}", status=404)
                if resp.status == 429:
                    retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                    self._rate_limited_until = max(
                        self._rate_limited_until, time.monotonic() + retry_after
                    )
                    raise MaroApiRateLimitError(
                        f"MARO API rate limited (429) for {method} {url}; retry after {int(retry_after)}s",
                        status=429,
                        retry_after=retry_after,
                    )
                if resp.status >= 400:
                    body = await resp.text()
                    raise MaroApiError(
                        f"MARO API error {resp.status} for {method} {url}: {body[:300]}",
                        status=resp.status,
                    )

                content_type = resp.headers.get("Content-Type", "")
                if "application/json" in content_type:
                    try:
                        parsed: Any = await resp.json(content_type=None)
                    except ValueError as err:
                        raise MaroApiError(
                            f"Invalid JSON from MARO API for {method} {url}: {err}",
                            status=resp.status,
                        ) from err
                else:
                    raw_text = await resp.text()
                    if not raw_text:
                        parsed = None
                    else:
                        try:
                            parsed = await resp.json(content_type=None)
                        except Exception:
                            parsed = raw_text

                if is_get:
                    etag = resp.headers.get("ETag")
                    if etag:
                        self._etag_cache[cache_key] = (etag, parsed)
                        self._etag_cache.move_to_end(cache_key)
                        while len(self._etag_cache) > ETAG_CACHE_SIZE:
                            self._etag_cache.popitem(last=False)

                return parsed

        except (aiohttp.ClientError, TimeoutError) as err:
            raise MaroApiConnectionError(
                f"Connection error calling {method} {url}: {err}"
            ) from err

    # =========================================================================
    # READ ENDPOINTS
    # =========================================================================

    async def async_get_stats(self) -> list[dict[str, Any]]:
        """GET /api/v1/stats — Lifetime & maintenance stats for user's machines."""
        data = await self._request("GET", f"{self._api_base_url}/api/v1/stats")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            return [data]
        return []

    async def async_get_shot_stats(
        self,
        *,
        start_date: date | str | None = None,
        end_date: date | str | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """GET /api/v1/shotStat — Daily totals & roaster/coffee/profile usage."""
        headers = {"x-force-refresh": "true"} if force_refresh else None
        params: dict[str, str] | None = None
        if start_date is not None or end_date is not None:
            start, end = validate_stats_range(start_date, end_date)
            # HA exposes inclusive calendar days. MARO excludes endDate, including
            # for today's partial totals and the server-computed coffee rankings.
            exclusive_end = date.fromisoformat(end) + timedelta(days=1)
            params = {"startDate": start, "endDate": exclusive_end.isoformat()}
        data = await self._request(
            "GET",
            f"{self._api_base_url}/api/v1/shotStat",
            params=params,
            headers=headers,
        )
        return data if isinstance(data, dict) else {}

    async def async_get_latest_shot(self, *, force_refresh: bool = False) -> dict[str, Any] | None:
        """GET /api/v1/shots/latest — Latest shot including 10 Hz curves."""
        headers = {"x-force-refresh": "true"} if force_refresh else None
        try:
            data = await self._request(
                "GET",
                f"{self._api_base_url}/api/v1/shots/latest",
                headers=headers,
            )
        except MaroApiNotFoundError:
            return None
        # The coordinator enriches top-level recipe/share flags. Keep the ETag
        # snapshot identical to the response for subsequent 304s.
        return dict(data) if isinstance(data, dict) else None

    async def async_get_shots_list(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: str = "",
        sort_field: str = "date",
        sort_order: str = "desc",
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """GET /api/v2/shots/list — Paginated user shot library."""
        headers = {"x-force-refresh": "true"} if force_refresh else None
        params = {
            "pageSize": str(page_size),
            "page": str(page),
            "search": search,
            "sortField": sort_field,
            "sortOrder": sort_order,
        }
        data = await self._request(
            "GET",
            f"{self._api_base_url}/api/v2/shots/list",
            params=params,
            headers=headers,
        )
        if not isinstance(data, dict):
            return {"shots": [], "page": page, "pageSize": page_size, "totalCount": 0, "totalPages": 0}
        return {
            "shots": data.get("items") or data.get("shots") or [],
            "page": data.get("page", page),
            "pageSize": data.get("pageSize", page_size),
            "totalCount": data.get("totalCount", 0),
            "totalPages": data.get("totalPages", 0),
        }

    async def async_get_shot_detail(self, shot_id: str) -> dict[str, Any]:
        """GET /api/v1/shots/detail/{shotId} — Full detail & 10 Hz curves for owned shot."""
        encoded = quote(shot_id, safe="")
        data = await self._request("GET", f"{self._api_base_url}/api/v1/shots/detail/{encoded}")
        return data if isinstance(data, dict) else {}

    async def async_get_shared_shot(self, shot_id: str) -> dict[str, Any]:
        """GET /api/v1/share/shots/{shotId} — Detail for a publicly shared shot."""
        encoded = quote(shot_id, safe="")
        data = await self._request("GET", f"{self._api_base_url}/api/v1/share/shots/{encoded}")
        return data if isinstance(data, dict) else {}

    async def async_get_profile_template(self, shot_id: str) -> dict[str, Any]:
        """GET /api/v1/share/template-app/{shotId} — Profile stages & recipe template."""
        encoded = quote(shot_id, safe="")
        data = await self._request(
            "GET", f"{self._api_base_url}/api/v1/share/template-app/{encoded}"
        )
        return data if isinstance(data, dict) else {}

    async def async_search_profiles(
        self,
        *,
        query: str = "",
        recipes_only: bool = False,
        curated: bool = False,
        page: int = 1,
        page_size: int = 10,
    ) -> dict[str, Any]:
        """GET /api/v2/share/search — Search community & curated MARO/roaster profiles."""
        term = query.strip()
        if not term:
            return {"shots": [], "page": page, "pageSize": page_size, "totalCount": 0, "totalPages": 0}
        params: dict[str, str] = {
            "q": term,
            "recipesOnly": str(recipes_only).lower(),
            "page": str(page),
            "pageSize": str(page_size),
        }
        if curated:
            params["curated"] = "true"
        data = await self._request(
            "GET",
            f"{self._api_base_url}/api/v2/share/search",
            params=params,
        )
        if not isinstance(data, dict):
            return {"shots": [], "page": page, "pageSize": page_size, "totalCount": 0, "totalPages": 0}
        return {
            "shots": data.get("items") or data.get("shots") or [],
            "page": data.get("page", page),
            "pageSize": data.get("pageSize", page_size),
            "totalCount": data.get("totalCount", 0),
            "totalPages": data.get("totalPages", 0),
        }

    async def async_get_maro_year(self) -> dict[str, Any] | None:
        """GET /api/v1/yourMaroYear — Annual MARO summary stats."""
        try:
            data = await self._request("GET", f"{self._api_base_url}/api/v1/yourMaroYear")
        except MaroApiNotFoundError:
            return None
        return data if isinstance(data, dict) else None

    async def async_get_coffees(self) -> list[dict[str, Any]]:
        """GET /api/v1/coffees — Curated coffee catalog."""
        data = await self._request("GET", f"{self._api_base_url}/api/v1/coffees")
        return _extract_list(data, "coffees")

    async def async_get_coffee(self, coffee_id: str) -> dict[str, Any]:
        """GET /api/v1/coffees/{id} — Single coffee detail."""
        encoded = quote(coffee_id, safe="")
        data = await self._request("GET", f"{self._api_base_url}/api/v1/coffees/{encoded}")
        return data if isinstance(data, dict) else {}

    async def async_search_coffees(self, query: str) -> list[dict[str, Any]]:
        """GET /api/v1/coffee-search?q=... — Search coffees."""
        data = await self._request(
            "GET",
            f"{self._api_base_url}/api/v1/coffee-search",
            params={"q": query},
        )
        return _extract_list(data, "coffees")

    async def async_get_roasters(self) -> list[dict[str, Any]]:
        """GET /api/v1/roasters — Roasters catalog."""
        data = await self._request("GET", f"{self._api_base_url}/api/v1/roasters")
        return _extract_list(data, "roasters")

    async def async_get_roaster_coffees(self, roaster_id: str) -> list[dict[str, Any]]:
        """GET /api/v1/roasters/{id}/coffees — Coffees by roaster."""
        encoded = quote(roaster_id, safe="")
        data = await self._request(
            "GET", f"{self._api_base_url}/api/v1/roasters/{encoded}/coffees"
        )
        return _extract_list(data, "coffees")

    async def async_get_changelog(self) -> list[Any]:
        """GET /api/v1/forum/changelog — MARO Model 1 firmware changelog."""
        data = await self._request("GET", f"{self._api_base_url}/api/v1/forum/changelog")
        return data if isinstance(data, list) else []

    async def async_get_home_changelog(self) -> list[Any]:
        """GET /api/v1/forum/changelogHome — MARO Home platform changelog."""
        data = await self._request("GET", f"{self._api_base_url}/api/v1/forum/changelogHome")
        return data if isinstance(data, list) else []

    async def async_get_events(self) -> list[dict[str, Any]]:
        """GET /api/v1/events — Upcoming MARO events."""
        data = await self._request("GET", f"{self._api_base_url}/api/v1/events")
        return _extract_list(data, "events")

    async def async_get_latest_video(self) -> dict[str, Any] | None:
        """GET /api/v1/video/latest — Latest MARO YouTube video."""
        try:
            data = await self._request("GET", f"{self._api_base_url}/api/v1/video/latest")
        except MaroApiNotFoundError:
            return None
        return data if isinstance(data, dict) else None

    async def async_get_forum_posts(self, limit: int = 7) -> list[dict[str, Any]]:
        """GET https://community.maro.coffee/posts.json — Latest community forum posts."""
        data = await self._request(
            "GET",
            f"{self._forum_base_url}/posts.json",
            auth=False,
        )
        if isinstance(data, dict) and isinstance(data.get("latest_posts"), list):
            return data["latest_posts"][:limit]
        return []

    # =========================================================================
    # WRITE ENDPOINTS
    # =========================================================================

    async def async_set_shot_shared(self, shot_id: str, shared: bool) -> dict[str, Any]:
        """PATCH /api/v1/share/shots/{shotId} — Share or unshare a shot."""
        encoded = quote(shot_id, safe="")
        data = await self._request(
            "PATCH",
            f"{self._api_base_url}/api/v1/share/shots/{encoded}",
            json_data={"shared": shared},
        )
        return data if isinstance(data, dict) else {"shotId": shot_id, "shared": shared}

    async def async_set_shot_recipe(self, shot_id: str, mark_as_recipe: bool) -> dict[str, Any]:
        """PATCH /api/v1/share/recipe/{shotId} — Mark or unmark a shot as a recipe."""
        encoded = quote(shot_id, safe="")
        data = await self._request(
            "PATCH",
            f"{self._api_base_url}/api/v1/share/recipe/{encoded}",
            json_data={"markAsRecipe": mark_as_recipe},
        )
        return (
            data
            if isinstance(data, dict)
            else {"shotId": shot_id, "markedAsRecipe": mark_as_recipe}
        )

    async def async_create_coffee(self, coffee_data: dict[str, Any]) -> dict[str, Any]:
        """POST /api/v1/coffees — Create a new coffee entry."""
        data = await self._request(
            "POST",
            f"{self._api_base_url}/api/v1/coffees",
            json_data=coffee_data,
        )
        return data if isinstance(data, dict) else {"result": data}

    async def async_change_display_name(self, new_name: str) -> dict[str, Any]:
        """PATCH /api/v1/users/my-displayname — Change the user's display name."""
        normalized = " ".join(new_name.strip().split())[:60]
        if not normalized:
            raise ValueError("Display name must not be empty")
        data = await self._request(
            "PATCH",
            f"{self._api_base_url}/api/v1/users/my-displayname",
            json_data={"newName": normalized},
        )
        return data if isinstance(data, dict) else {"newName": normalized}
