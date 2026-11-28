"""Home Assistant Services (Read & Write actions) for MARO Model 1."""

from __future__ import annotations

from datetime import date, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import voluptuous as vol

from .analytics import analyze_shot
from .api import MaroApiError
from .const import DOMAIN, MAX_DATE_RANGE_DAYS
from .coordinator import MaroDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

# Service names
SERVICE_SHARE_SHOT = "share_shot"
SERVICE_MARK_AS_RECIPE = "mark_as_recipe"
SERVICE_DELETE_SHOT = "delete_shot"
SERVICE_CREATE_COFFEE = "create_coffee"
SERVICE_CHANGE_DISPLAY_NAME = "change_display_name"
SERVICE_REGISTER_MACHINE = "register_machine"
SERVICE_REMOVE_MACHINE = "remove_machine"
SERVICE_GET_SHOT_DETAIL = "get_shot_detail"
SERVICE_LIST_SHOTS = "list_shots"
SERVICE_GET_SHOT_STATS = "get_shot_stats"
SERVICE_GET_PROFILE_TEMPLATE = "get_profile_template"
SERVICE_SEARCH_PROFILES = "search_profiles"
SERVICE_SEARCH_COFFEES = "search_coffees"

ALL_SERVICES = (
    SERVICE_SHARE_SHOT,
    SERVICE_MARK_AS_RECIPE,
    SERVICE_DELETE_SHOT,
    SERVICE_CREATE_COFFEE,
    SERVICE_CHANGE_DISPLAY_NAME,
    SERVICE_REGISTER_MACHINE,
    SERVICE_REMOVE_MACHINE,
    SERVICE_GET_SHOT_DETAIL,
    SERVICE_LIST_SHOTS,
    SERVICE_GET_SHOT_STATS,
    SERVICE_GET_PROFILE_TEMPLATE,
    SERVICE_SEARCH_PROFILES,
    SERVICE_SEARCH_COFFEES,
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

SCHEMA_DELETE_SHOT = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("shot_id"): str,
        vol.Required("confirm"): bool,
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

SCHEMA_REGISTER_MACHINE = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("serial_number"): str,
    }
)

SCHEMA_REMOVE_MACHINE = vol.Schema(
    {
        vol.Optional("entry_id"): str,
        vol.Required("machine_id"): str,
        vol.Required("confirm"): bool,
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
        raise HomeAssistantError("No configured MARO Model 1 integration found")
    if entry_id:
        if entry_id not in coordinators:
            raise ServiceValidationError(f"Unknown MARO entry_id: {entry_id}")
        return coordinators[entry_id]
    return next(iter(coordinators.values()))


def async_register_services(hass: HomeAssistant) -> None:
    """Register all MARO Model 1 Home Assistant services."""
    if hass.services.has_service(DOMAIN, SERVICE_SHARE_SHOT):
        return

    async def handle_share_shot(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        shot_id = call.data["shot_id"].strip()
        shared = bool(call.data["shared"])
        try:
            res = await coord.api.async_set_shot_shared(shot_id, shared)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to share/unshare shot {shot_id}: {err}") from err
        coord.invalidate_shot_cache(shot_id)
        await coord.async_force_refresh()
        return {
            "shot_id": shot_id,
            "shared": bool(res.get("shared", shared)),
            "share_url": coord.api.build_share_url(shot_id) if shared else None,
        }

    async def handle_mark_as_recipe(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        shot_id = call.data["shot_id"].strip()
        mark = bool(call.data["mark_as_recipe"])
        auto_share = bool(call.data["auto_share"])
        try:
            await coord.api.async_set_shot_recipe(shot_id, mark)
            if mark and auto_share:
                await coord.api.async_set_shot_shared(shot_id, True)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to update recipe flag for {shot_id}: {err}") from err
        coord.invalidate_shot_cache(shot_id)
        await coord.async_force_refresh()
        return {
            "shot_id": shot_id,
            "marked_as_recipe": mark,
            "share_url": coord.api.build_share_url(shot_id) if (mark and auto_share) else None,
        }

    async def handle_delete_shot(call: ServiceCall) -> ServiceResponse:
        if not call.data.get("confirm"):
            raise ServiceValidationError(
                "Permanent deletion requires confirm: true to prevent accidental data loss."
            )
        coord = get_coordinator(hass, call.data.get("entry_id"))
        shot_id = call.data["shot_id"].strip()
        try:
            await coord.api.async_delete_shot(shot_id)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to delete shot {shot_id}: {err}") from err
        coord.invalidate_shot_cache(shot_id)
        if coord.selected_shot_id == shot_id:
            coord.set_selected_shot_id(None)
        await coord.async_force_refresh()
        return {"deleted": True, "shot_id": shot_id}

    async def handle_create_coffee(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        payload: dict[str, Any] = {"name": call.data["name"].strip()}
        for field_name in ("roaster", "origin", "description", "url"):
            if call.data.get(field_name):
                payload[field_name] = call.data[field_name]
        if isinstance(call.data.get("extra_fields"), dict):
            payload.update(call.data["extra_fields"])
        try:
            result = await coord.api.async_create_coffee(payload)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to create coffee: {err}") from err
        await coord.async_force_refresh(include_slow=True)
        return {"coffee": result}

    async def handle_change_display_name(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        new_name = " ".join(call.data["new_name"].strip().split())[:60]
        if not new_name:
            raise ServiceValidationError("new_name must not be empty")
        try:
            await coord.api.async_change_display_name(new_name)
        except (MaroApiError, ValueError) as err:
            raise HomeAssistantError(f"Failed to change display name: {err}") from err
        coord.set_display_name_local(new_name)
        return {"display_name": new_name}

    async def handle_register_machine(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        serial = call.data["serial_number"].strip()
        if not (len(serial) == 8 and serial.isdigit()):
            raise ServiceValidationError("serial_number must be exactly 8 digits")
        try:
            res = await coord.api.async_register_machine(serial)
        except (MaroApiError, ValueError) as err:
            raise HomeAssistantError(f"Failed to register MARO machine {serial}: {err}") from err
        await coord.auth.async_get_valid_access_token(force_refresh=True)
        await coord.async_force_refresh()
        return {"registered": True, "serial_number": serial, "result": res}

    async def handle_remove_machine(call: ServiceCall) -> ServiceResponse:
        if not call.data.get("confirm"):
            raise ServiceValidationError("Removing a machine requires confirm: true.")
        coord = get_coordinator(hass, call.data.get("entry_id"))
        machine_id = call.data["machine_id"].strip()
        try:
            await coord.api.async_remove_machine(machine_id)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to remove machine {machine_id}: {err}") from err
        await coord.auth.async_get_valid_access_token(force_refresh=True)
        await coord.async_force_refresh()
        return {"removed": True, "machine_id": machine_id}

    async def handle_get_shot_detail(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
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
        try:
            return await coord.api.async_get_shots_list(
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
            data = await coord.api.async_get_shot_stats(
                start_date=start_d,
                end_date=end_d,
                force_refresh=bool(call.data["force_refresh"]),
            )
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to fetch shot stats: {err}") from err
        return {"stats": data}

    async def handle_get_profile_template(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        shot_id = call.data["shot_id"].strip()
        try:
            profile = await coord.async_get_profile_cached(shot_id)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to fetch profile template {shot_id}: {err}") from err
        return {"profile": profile}

    async def handle_search_profiles(call: ServiceCall) -> ServiceResponse:
        coord = get_coordinator(hass, call.data.get("entry_id"))
        query = call.data["query"].strip()
        if not query:
            raise ServiceValidationError("Search query must not be empty")
        try:
            return await coord.api.async_search_profiles(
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
        query = call.data.get("query", "").strip()
        try:
            coffees = (
                await coord.api.async_search_coffees(query)
                if query
                else await coord.api.async_get_coffees()
            )
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to search coffees: {err}") from err
        return {"coffees": coffees}

    # Register Write Services (OPTIONAL response so both automations & UI scripts can inspect return values)
    hass.services.async_register(
        DOMAIN, SERVICE_SHARE_SHOT, handle_share_shot, schema=SCHEMA_SHARE_SHOT, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_MARK_AS_RECIPE, handle_mark_as_recipe, schema=SCHEMA_MARK_AS_RECIPE, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_SHOT, handle_delete_shot, schema=SCHEMA_DELETE_SHOT, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CREATE_COFFEE, handle_create_coffee, schema=SCHEMA_CREATE_COFFEE, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CHANGE_DISPLAY_NAME, handle_change_display_name, schema=SCHEMA_CHANGE_DISPLAY_NAME, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REGISTER_MACHINE, handle_register_machine, schema=SCHEMA_REGISTER_MACHINE, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REMOVE_MACHINE, handle_remove_machine, schema=SCHEMA_REMOVE_MACHINE, supports_response=SupportsResponse.OPTIONAL
    )

    # Register Read/Query Services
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
