"""Home Assistant Services (Local Firmware 2.2+ Control & Optional Cloud Read/Write) for MARO Model 1."""

from __future__ import annotations

from datetime import date, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import voluptuous as vol

from .analytics import analyze_shot
from .api import MaroApiClient, MaroApiError
from .const import DOMAIN, MAX_DATE_RANGE_DAYS
from .coordinator import MaroDataUpdateCoordinator, MaroLocalCoordinator
from .entity import async_require_write_access
from .local_api import (
    PROFILE_ID_RE,
    MaroLocalApiError,
    MaroLocalBusyError,
    MaroLocalConnectionError,
    MaroLocalNotFoundError,
)

_LOGGER = logging.getLogger(__name__)

# Local REST API services (Firmware 2.2+)
SERVICE_PREHEAT = "preheat"
SERVICE_SLEEP = "sleep"
SERVICE_SELECT_PROFILE = "select_profile"
SERVICE_GET_LOCAL_PROFILES = "get_local_profiles"

# Cloud services (destructive delete_shot / register_machine / remove_machine intentionally omitted)
SERVICE_SHARE_SHOT = "share_shot"
SERVICE_MARK_AS_RECIPE = "mark_as_recipe"
SERVICE_CREATE_COFFEE = "create_coffee"
SERVICE_CHANGE_DISPLAY_NAME = "change_display_name"
SERVICE_GET_SHOT_DETAIL = "get_shot_detail"
SERVICE_LIST_SHOTS = "list_shots"
SERVICE_GET_SHOT_STATS = "get_shot_stats"
SERVICE_GET_PROFILE_TEMPLATE = "get_profile_template"
SERVICE_SEARCH_PROFILES = "search_profiles"
SERVICE_SEARCH_COFFEES = "search_coffees"

ALL_SERVICES = (
    SERVICE_PREHEAT,
    SERVICE_SLEEP,
    SERVICE_SELECT_PROFILE,
    SERVICE_GET_LOCAL_PROFILES,
    SERVICE_SHARE_SHOT,
    SERVICE_MARK_AS_RECIPE,
    SERVICE_CREATE_COFFEE,
    SERVICE_CHANGE_DISPLAY_NAME,
    SERVICE_GET_SHOT_DETAIL,
    SERVICE_LIST_SHOTS,
    SERVICE_GET_SHOT_STATS,
    SERVICE_GET_PROFILE_TEMPLATE,
    SERVICE_SEARCH_PROFILES,
    SERVICE_SEARCH_COFFEES,
)

SCHEMA_ENTRY_ONLY = vol.Schema(
    {
        vol.Optional("entry_id"): str,
    }
)

SCHEMA_SELECT_PROFILE = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("profile_id"): str,
    }
)

SCHEMA_GET_LOCAL_PROFILES = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Optional("refresh", default=False): bool,
    }
)

SCHEMA_SHARE_SHOT = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("shot_id"): str,
        vol.Optional("shared", default=True): bool,
    }
)

SCHEMA_MARK_AS_RECIPE = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("shot_id"): str,
        vol.Optional("mark_as_recipe", default=True): bool,
        vol.Optional("auto_share", default=True): bool,
    }
)

SCHEMA_CREATE_COFFEE = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("name"): str,
        vol.Optional("roaster"): vol.Any(str, dict),
        vol.Optional("origin"): str,
        vol.Optional("description"): str,
        vol.Optional("url"): str,
        vol.Optional("extra_fields"): dict,
    }
)

SCHEMA_CHANGE_DISPLAY_NAME = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("new_name"): str,
    }
)

SCHEMA_GET_SHOT_DETAIL = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("shot_id"): str,
        vol.Optional("shared", default=False): bool,
        vol.Optional("include_curves", default=False): bool,
    }
)

SCHEMA_LIST_SHOTS = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Optional("page", default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("page_size", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        vol.Optional("search", default=""): str,
        vol.Optional("sort_field", default="date"): str,
        vol.Optional("sort_order", default="desc"): vol.In(["asc", "desc"]),
        vol.Optional("force_refresh", default=False): bool,
    }
)

SCHEMA_GET_SHOT_STATS = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Optional("start_date"): str,
        vol.Optional("end_date"): str,
        vol.Optional("days"): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_DATE_RANGE_DAYS)),
        vol.Optional("force_refresh", default=False): bool,
    }
)

SCHEMA_GET_PROFILE_TEMPLATE = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("shot_id"): str,
    }
)

SCHEMA_SEARCH_PROFILES = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("query"): str,
        vol.Optional("recipes_only", default=False): bool,
        vol.Optional("curated", default=False): bool,
        vol.Optional("page", default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("page_size", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
    }
)

SCHEMA_SEARCH_COFFEES = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Optional("query", default=""): str,
    }
)


def get_coordinator(hass: HomeAssistant, entry_id: str | None = None) -> MaroDataUpdateCoordinator:
    """Resolve the target MARO coordinator for a service or WebSocket call."""
    coordinators: dict[str, MaroDataUpdateCoordinator] = hass.data.get(DOMAIN, {}).get(
        "coordinators", {}
    )
    if not coordinators:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="no_integration_configured",
        )
    if entry_id:
        if entry_id not in coordinators:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_entry_id",
                translation_placeholders={"entry_id": entry_id},
            )
        return coordinators[entry_id]
    return next(iter(coordinators.values()))


def _require_local(coord: MaroDataUpdateCoordinator) -> MaroLocalCoordinator:
    """Ensure the Firmware 2.2+ local REST API is configured on the entry."""
    if not coord.local_enabled or coord.local_coordinator is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="local_not_configured",
        )
    return coord.local_coordinator


def _require_cloud(coord: MaroDataUpdateCoordinator) -> MaroApiClient:
    """Ensure MARO Home Cloud is configured on the entry."""
    if not coord.cloud_enabled or coord.api is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="cloud_not_configured",
        )
    return coord.api


def async_register_services(hass: HomeAssistant) -> None:
    """Register all MARO Model 1 Home Assistant services."""
    if hass.services.has_service(DOMAIN, SERVICE_PREHEAT):
        return

    # -------------------------------------------------------------------------
    # Local REST API Services (Firmware 2.2+)
    # -------------------------------------------------------------------------

    async def handle_preheat(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        local = _require_local(coord)
        try:
            status = await local.async_preheat()
        except MaroLocalBusyError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_busy",
                translation_placeholders={
                    "status": local.data.status if local.data else "busy"
                },
            ) from err
        except MaroLocalConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_offline",
            ) from err
        except MaroLocalApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="local_communication_error",
                translation_placeholders={"host": local.local_api.host},
            ) from err
        return {"status": status}

    async def handle_sleep(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        local = _require_local(coord)
        try:
            status = await local.async_sleep()
        except MaroLocalBusyError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_busy",
                translation_placeholders={
                    "status": local.data.status if local.data else "busy"
                },
            ) from err
        except MaroLocalConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_offline",
            ) from err
        except MaroLocalApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="local_communication_error",
                translation_placeholders={"host": local.local_api.host},
            ) from err
        return {"status": status}

    async def handle_select_profile(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        local = _require_local(coord)
        raw_profile = call.data["profile_id"].strip()
        profile_id = raw_profile

        if not PROFILE_ID_RE.match(profile_id):
            # Allow matching by formatted label from select entity as a convenience
            matched = (
                local.data.profiles_response.label_map().get(raw_profile)
                if local.data is not None
                else None
            )
            if matched is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_profile",
                    translation_placeholders={"option": raw_profile},
                )
            profile_id = matched.id

        try:
            resp = await local.async_select_profile(profile_id)
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        except MaroLocalBusyError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_busy",
                translation_placeholders={
                    "status": local.data.status if local.data else "busy"
                },
            ) from err
        except MaroLocalNotFoundError as err:
            await local.async_refresh_all()
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="profile_not_found",
                translation_placeholders={"profile_id": profile_id},
            ) from err
        except MaroLocalConnectionError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_offline",
            ) from err
        except MaroLocalApiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="local_communication_error",
                translation_placeholders={"host": local.local_api.host},
            ) from err
        return resp.to_dict()

    async def handle_get_local_profiles(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        local = _require_local(coord)
        if bool(call.data["refresh"]) or local.data is None:
            await local.async_refresh_all()
        if local.data is None:
            raise HomeAssistantError("MARO Model 1 local data is currently unavailable")
        payload = local.data.profiles_response.to_dict()
        payload["status"] = local.data.status
        return payload

    # -------------------------------------------------------------------------
    # MARO Home Cloud Services (Optional)
    # -------------------------------------------------------------------------

    async def handle_share_shot(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        await async_require_write_access(hass, coord, call.context)
        shot_id = call.data["shot_id"].strip()
        shared = bool(call.data["shared"])
        try:
            res = await api.async_set_shot_shared(shot_id, shared)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to share/unshare shot {shot_id}: {err}") from err
        coord.invalidate_shot_cache(shot_id)
        await coord.async_force_refresh(include_medium=False, include_slow=False, bypass_cooldown=True)
        return {
            "shot_id": shot_id,
            "shared": bool(res.get("shared", shared)),
            "share_url": api.build_share_url(shot_id) if shared else None,
        }

    async def handle_mark_as_recipe(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        await async_require_write_access(hass, coord, call.context)
        shot_id = call.data["shot_id"].strip()
        mark = bool(call.data["mark_as_recipe"])
        auto_share = bool(call.data["auto_share"])
        try:
            await api.async_set_shot_recipe(shot_id, mark)
            if mark and auto_share:
                await api.async_set_shot_shared(shot_id, True)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to update recipe flag for {shot_id}: {err}") from err
        coord.invalidate_shot_cache(shot_id)
        await coord.async_force_refresh(include_medium=False, include_slow=False, bypass_cooldown=True)
        return {
            "shot_id": shot_id,
            "marked_as_recipe": mark,
            "share_url": api.build_share_url(shot_id) if (mark and auto_share) else None,
        }

    async def handle_create_coffee(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        await async_require_write_access(hass, coord, call.context)
        payload: dict[str, Any] = {"name": call.data["name"].strip()}
        for field_name in ("roaster", "origin", "description", "url"):
            if call.data.get(field_name):
                payload[field_name] = call.data[field_name]
        if isinstance(call.data.get("extra_fields"), dict):
            payload.update(call.data["extra_fields"])
        try:
            result = await api.async_create_coffee(payload)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to create coffee: {err}") from err
        coord.invalidate_catalog_cache()
        return {"coffee": result}

    async def handle_change_display_name(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        await async_require_write_access(hass, coord, call.context)
        new_name = " ".join(call.data["new_name"].strip().split())[:60]
        if not new_name:
            raise ServiceValidationError("new_name must not be empty")
        try:
            await api.async_change_display_name(new_name)
        except (MaroApiError, ValueError) as err:
            raise HomeAssistantError(f"Failed to change display name: {err}") from err
        coord.set_display_name_local(new_name)
        return {"display_name": new_name}

    async def handle_get_shot_detail(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        _require_cloud(coord)
        shot_id = call.data["shot_id"].strip()
        shared = bool(call.data["shared"])
        include_curves = bool(call.data["include_curves"])
        try:
            detail = await coord.async_get_shot_detail_cached(shot_id, shared=shared)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to fetch shot detail {shot_id}: {err}") from err
        analytics = analyze_shot(detail).to_dict() if detail else {}
        if not include_curves and isinstance(detail, dict):
            summary = {
                k: v
                for k, v in detail.items()
                if k
                not in {
                    "time",
                    "pressure",
                    "flow",
                    "pressure_target",
                    "flow_target",
                    "volume",
                    "weight",
                }
            }
            return {"shot": summary, "analytics": analytics}
        return {"shot": detail, "analytics": analytics}

    async def handle_list_shots(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        try:
            return await api.async_get_shots_list(
                page=call.data["page"],
                page_size=call.data["page_size"],
                search=call.data["search"],
                sort_field=call.data["sort_field"],
                sort_order=call.data["sort_order"],
                force_refresh=call.data["force_refresh"],
            )
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to list shots: {err}") from err

    async def handle_get_shot_stats(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        start_d = call.data.get("start_date")
        end_d = call.data.get("end_date")
        days = call.data.get("days")
        if days and not (start_d and end_d):
            today = date.today()
            end_d = today.isoformat()
            start_d = (today - timedelta(days=int(days) - 1)).isoformat()
        if start_d and end_d:
            try:
                d1 = date.fromisoformat(start_d)
                d2 = date.fromisoformat(end_d)
            except ValueError as err:
                raise ServiceValidationError("start_date and end_date must be YYYY-MM-DD") from err
            if (d2 - d1).days + 1 > MAX_DATE_RANGE_DAYS:
                raise ServiceValidationError(
                    f"Date range exceeds MARO limit of {MAX_DATE_RANGE_DAYS} days"
                )
        try:
            data = await api.async_get_shot_stats(
                start_date=start_d,
                end_date=end_d,
                force_refresh=bool(call.data["force_refresh"]),
            )
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to fetch shot stats: {err}") from err
        return {"stats": data}

    async def handle_get_profile_template(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        _require_cloud(coord)
        shot_id = call.data["shot_id"].strip()
        try:
            profile = await coord.async_get_profile_cached(shot_id)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to fetch profile template {shot_id}: {err}") from err
        return {"profile": profile}

    async def handle_search_profiles(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        query = call.data["query"].strip()
        if not query:
            raise ServiceValidationError("Search query must not be empty")
        try:
            return await api.async_search_profiles(
                query=query,
                recipes_only=call.data["recipes_only"],
                curated=call.data["curated"],
                page=call.data["page"],
                page_size=call.data["page_size"],
            )
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to search MARO profiles: {err}") from err

    async def handle_search_coffees(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        api = _require_cloud(coord)
        query = call.data.get("query", "").strip()
        try:
            if query:
                coffees = await api.async_search_coffees(query)
            else:
                coffees, _ = await coord.async_get_catalog_cached()
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to search coffees: {err}") from err
        return {"coffees": coffees}

    # Register Local REST API Services (Firmware 2.2+)
    hass.services.async_register(
        DOMAIN, SERVICE_PREHEAT, handle_preheat, schema=SCHEMA_ENTRY_ONLY, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SLEEP, handle_sleep, schema=SCHEMA_ENTRY_ONLY, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SELECT_PROFILE, handle_select_profile, schema=SCHEMA_SELECT_PROFILE, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_GET_LOCAL_PROFILES, handle_get_local_profiles, schema=SCHEMA_GET_LOCAL_PROFILES, supports_response=SupportsResponse.ONLY
    )

    # Register Opt-In Admin Cloud Write Services (OPTIONAL response)
    hass.services.async_register(
        DOMAIN, SERVICE_SHARE_SHOT, handle_share_shot, schema=SCHEMA_SHARE_SHOT, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_MARK_AS_RECIPE, handle_mark_as_recipe, schema=SCHEMA_MARK_AS_RECIPE, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CREATE_COFFEE, handle_create_coffee, schema=SCHEMA_CREATE_COFFEE, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CHANGE_DISPLAY_NAME, handle_change_display_name, schema=SCHEMA_CHANGE_DISPLAY_NAME, supports_response=SupportsResponse.OPTIONAL
    )

    # Register Cloud Read/Query Services
    hass.services.async_register(
        DOMAIN, SERVICE_GET_SHOT_DETAIL, handle_get_shot_detail, schema=SCHEMA_GET_SHOT_DETAIL, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, SERVICE_LIST_SHOTS, handle_list_shots, schema=SCHEMA_LIST_SHOTS, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, SERVICE_GET_SHOT_STATS, handle_get_shot_stats, schema=SCHEMA_GET_SHOT_STATS, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, SERVICE_GET_PROFILE_TEMPLATE, handle_get_profile_template, schema=SCHEMA_GET_PROFILE_TEMPLATE, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SEARCH_PROFILES, handle_search_profiles, schema=SCHEMA_SEARCH_PROFILES, supports_response=SupportsResponse.ONLY
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SEARCH_COFFEES, handle_search_coffees, schema=SCHEMA_SEARCH_COFFEES, supports_response=SupportsResponse.ONLY
    )


def async_unregister_services(hass: HomeAssistant) -> None:
    """Unregister MARO Model 1 services when the last config entry is unloaded."""
    for service_name in ALL_SERVICES:
        if hass.services.has_service(DOMAIN, service_name):
            hass.services.async_remove(DOMAIN, service_name)
