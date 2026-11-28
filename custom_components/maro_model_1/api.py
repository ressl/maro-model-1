"""Async HTTP API client for MARO Home (https://community-api.maro.coffee)."""

from __future__ import annotations

from datetime import date
import logging
from typing import Any
from urllib.parse import quote

import aiohttp

from .auth import MaroAuthClient, MaroAuthExpiredError
from .const import (
    API_BASE_URL,
    FORUM_BASE_URL,
    INTEGRATION_VERSION,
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


def _format_date(value: date | str) -> str:
    """Format a date object or ISO string as YYYY-MM-DD."""
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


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
        self._api_base_url = api_base_url.rstrip("/")
        self._forum_base_url = forum_base_url.rstrip("/")

    @staticmethod
    def build_share_url(shot_id: str) -> str:
        """Build the public share.maro.coffee URL for a shot."""
        return f"{SHARE_BASE_URL}/{quote(shot_id, safe='')}"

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
        req_headers: dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": f"HomeAssistant-MaroModel1/{INTEGRATION_VERSION}",
        }
        if headers:
            req_headers.update(headers)

        if auth:
            try:
                access_token = await self._auth.async_get_valid_access_token()
            except MaroAuthExpiredError as err:
                raise MaroApiAuthError(str(err), status=401) from err
            req_headers["Authorization"] = f"Bearer {access_token}"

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
                if resp.status == 401 and auth and retry_on_401:
                    _LOGGER.debug("MARO API returned 401 for %s, refreshing token and retrying", url)
                    try:
                        await self._auth.async_get_valid_access_token(force_refresh=True)
                    except MaroAuthExpiredError as err:
                        raise MaroApiAuthError(str(err), status=401) from err
                    return await self._request(
                        method,
                        url,
                        params=params,
                        json_data=json_data,
                        headers=headers,
                        auth=auth,
                        retry_on_401=False,
                    )

                if resp.status == 204:
                    return None

                if resp.status == 401:
                    raise MaroApiAuthError("Unauthorized (401)", status=401)
                if resp.status == 403:
                    raise MaroApiAuthError("Forbidden (403)", status=403)
                if resp.status == 404:
                    raise MaroApiNotFoundError(f"Resource not found: {url}", status=404)
                if resp.status >= 400:
                    body = await resp.text()
                    raise MaroApiError(
                        f"MARO API error {resp.status} for {method} {url}: {body[:300]}",
                        status=resp.status,
                    )

                content_type = resp.headers.get("Content-Type", "")
                if "application/json" in content_type:
                    return await resp.json(content_type=None)

                raw_text = await resp.text()
                if not raw_text:
                    return None
                try:
                    return await resp.json(content_type=None)
                except Exception:
                    return raw_text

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
        if start_date and end_date:
            params = {
                "startDate": _format_date(start_date),
                "endDate": _format_date(end_date),
            }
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
        return data if isinstance(data, dict) else None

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
            headers={"x-force-refresh": "true"},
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

    async def async_delete_shot(self, shot_id: str) -> None:
        """DELETE /api/v1/shots/detail/{shotId} — Permanently delete a shot."""
        encoded = quote(shot_id, safe="")
        await self._request("DELETE", f"{self._api_base_url}/api/v1/shots/detail/{encoded}")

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

    async def async_register_machine(self, serial_number: str) -> Any:
        """POST /api/v1/machine/app/{serial} — Register an 8-digit MARO Model 1 serial."""
        serial = serial_number.strip()
        if not (len(serial) == 8 and serial.isdigit()):
            raise ValueError("Serial number must be exactly 8 digits")
        encoded = quote(serial, safe="")
        return await self._request(
            "POST",
            f"{self._api_base_url}/api/v1/machine/app/{encoded}",
            json_data={},
        )

    async def async_remove_machine(self, machine_id: str) -> Any:
        """DELETE /api/v1/machine/{machineId} — Unlink a MARO Model 1 from account."""
        encoded = quote(machine_id.strip(), safe="")
        return await self._request(
            "DELETE",
            f"{self._api_base_url}/api/v1/machine/{encoded}",
        )
