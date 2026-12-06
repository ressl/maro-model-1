"""Home Assistant WebSocket API for MARO Model 1 Lovelace Custom Cards.

Serves full 10 Hz shot curves, shot comparison data, date-range statistics,
profile templates, community search, and coffee/roaster catalogs on demand
without bloating the Home Assistant Recorder database.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import voluptuous as vol

from .analytics import analyze_shot, compare_firmware_versions
from .api import MaroApiError
from .const import DOMAIN, MAX_DATE_RANGE_DAYS
from .services import get_coordinator


def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register MARO Model 1 WebSocket commands once per HA instance."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("ws_registered"):
        return

    websocket_api.async_register_command(hass, ws_get_dashboard_state)
    websocket_api.async_register_command(hass, ws_get_shot_detail)
    websocket_api.async_register_command(hass, ws_list_shots)
    websocket_api.async_register_command(hass, ws_get_shot_stats)
    websocket_api.async_register_command(hass, ws_get_profile_template)
    websocket_api.async_register_command(hass, ws_search_profiles)
    websocket_api.async_register_command(hass, ws_get_coffees)
    websocket_api.async_register_command(hass, ws_get_maro_year)
    domain_data["ws_registered"] = True


def _serialize_machine(
    machine_id: str,
    stats: dict[str, Any],
    *,
    backflush_threshold: int,
    descale_threshold: int,
    latest_changelog_version: str | None,
) -> dict[str, Any]:
    installed = str(stats.get("version") or "")
    return {
        "machine_id": machine_id,
        "version": installed,
        "update_available": compare_firmware_versions(installed, latest_changelog_version),
        "latest_changelog_version": latest_changelog_version,
        "shots_total": int(stats.get("shots_since_reset") or 0),
        "shots_since_backflush": int(stats.get("shots_since_backflush") or 0),
        "shots_since_descale": int(stats.get("shots_since_descale") or 0),
        "backflush_threshold": backflush_threshold,
        "descale_threshold": descale_threshold,
        "water_used_l": round(float(stats.get("water_used_since_reset") or 0) / 1000.0, 2),
        "water_since_descale_l": round(
            float(stats.get("water_used_since_descale") or 0) / 1000.0, 2
        )
        if stats.get("water_used_since_descale") is not None
        else None,
        "shots_volume_l": round(float(stats.get("shots_volume") or 0) / 1000.0, 2)
        if stats.get("shots_volume") is not None
        else None,
        "energy_kwh": round(float(stats.get("energy_used_since_reset") or 0) / 3_600_000.0, 3),
        "on_time_seconds": round(float(stats.get("on_time_since_reset") or 0), 1),
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/get_state",
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_get_dashboard_state(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return full dashboard bootstrap payload (latest shot + curves, machines, stats, catalog)."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return

    data = coord.data
    if not data:
        connection.send_result(msg["id"], {"ready": False})
        return

    machines = [
        _serialize_machine(
            mid,
            data.machine_stats.get(mid, {}),
            backflush_threshold=coord.backflush_threshold,
            descale_threshold=coord.descale_threshold,
            latest_changelog_version=data.latest_changelog_version,
        )
        for mid in data.machine_ids
    ]

    today_shots, today_dose, today_yield = coord.get_today_stats()
    d30_shots, d30_dose, d30_yield = coord.get_30d_totals()

    connection.send_result(
        msg["id"],
        {
            "ready": True,
            "entry_id": coord.config_entry.entry_id,
            "write_actions_enabled": coord.write_actions_enabled,
            "display_name": data.display_name,
            "machines": machines,
            "smart_plug": {
                "switch_entity": coord.smart_plug_switch_entity,
                "power_entity": coord.smart_plug_power_entity,
            },
            "selected_shot_id": coord.selected_shot_id,
            "latest_shot": data.latest_shot,
            "latest_analytics": data.latest_shot_analytics.to_dict()
            if data.latest_shot_analytics
            else None,
            "recent_shots": data.recent_shots,
            "total_shots_library": data.total_shots_library,
            "today": {"shots": today_shots, "dose_g": today_dose, "yield_ml": today_yield},
            "last_30d": {"shots": d30_shots, "dose_g": d30_dose, "yield_ml": d30_yield},
            "shot_stats": data.shot_stats,
            "latest_video": data.latest_video,
            "latest_changelog_version": data.latest_changelog_version,
            "latest_changelog_notes": data.latest_changelog_notes,
            "events": data.events,
            "coffees_count": len(data.coffees),
            "roasters_count": len(data.roasters),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/shot_detail",
        vol.Required("shot_id"): str,
        vol.Optional("shared", default=False): bool,
        vol.Optional("force", default=False): bool,
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_get_shot_detail(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return full 10 Hz shot telemetry & computed analytics for any shot ID."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
        detail = await coord.async_get_shot_detail_cached(
            msg["shot_id"].strip(),
            shared=bool(msg["shared"]),
            force=bool(msg["force"]),
        )
    except (HomeAssistantError, MaroApiError) as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return

    analytics = analyze_shot(detail).to_dict() if detail else None
    connection.send_result(
        msg["id"],
        {
            "shot": detail,
            "analytics": analytics,
            "share_url": coord.api.build_share_url(msg["shot_id"].strip())
            if detail and detail.get("shared")
            else None,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/shots_list",
        vol.Optional("page", default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("page_size", default=15): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        vol.Optional("search", default=""): str,
        vol.Optional("sort_field", default="date"): str,
        vol.Optional("sort_order", default="desc"): vol.In(["asc", "desc"]),
        vol.Optional("force_refresh", default=False): bool,
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_list_shots(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return paginated/searchable user shot library."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
        res = await coord.api.async_get_shots_list(
            page=msg["page"],
            page_size=msg["page_size"],
            search=msg["search"],
            sort_field=msg["sort_field"],
            sort_order=msg["sort_order"],
            force_refresh=msg["force_refresh"],
        )
    except (HomeAssistantError, MaroApiError) as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/shot_stats",
        vol.Optional("days", default=30): vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_DATE_RANGE_DAYS)),
        vol.Optional("start_date"): str,
        vol.Optional("end_date"): str,
        vol.Optional("force_refresh", default=False): bool,
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_get_shot_stats(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return daily & top-item shot statistics for a custom date range (up to 100 days)."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
        start_d = msg.get("start_date")
        end_d = msg.get("end_date")
        days = int(msg.get("days", 30))
        if not (start_d and end_d):
            today = date.today()
            end_d = today.isoformat()
            start_d = (today - timedelta(days=days - 1)).isoformat()
        res = await coord.api.async_get_shot_stats(
            start_date=start_d,
            end_date=end_d,
            force_refresh=bool(msg["force_refresh"]),
        )
    except (HomeAssistantError, MaroApiError) as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return
    connection.send_result(msg["id"], {"start_date": start_d, "end_date": end_d, "stats": res})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/profile_template",
        vol.Required("shot_id"): str,
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_get_profile_template(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return MARO profile/recipe stage template for a shot ID."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
        profile = await coord.async_get_profile_cached(msg["shot_id"].strip())
    except (HomeAssistantError, MaroApiError) as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return
    connection.send_result(msg["id"], {"profile": profile})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/search_profiles",
        vol.Required("query"): str,
        vol.Optional("recipes_only", default=False): bool,
        vol.Optional("curated", default=False): bool,
        vol.Optional("page", default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional("page_size", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_search_profiles(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Search community and curated MARO / roaster profiles."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
        res = await coord.api.async_search_profiles(
            query=msg["query"],
            recipes_only=msg["recipes_only"],
            curated=msg["curated"],
            page=msg["page"],
            page_size=msg["page_size"],
        )
    except (HomeAssistantError, MaroApiError) as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/coffees",
        vol.Optional("query", default=""): str,
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_get_coffees(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return curated MARO coffees & roasters catalog (or live search)."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
        query = msg.get("query", "").strip()
        if query:
            coffees = await coord.api.async_search_coffees(query)
            _, roasters = await coord.async_get_catalog_cached()
        else:
            coffees, roasters = await coord.async_get_catalog_cached()
    except (HomeAssistantError, MaroApiError) as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return
    connection.send_result(msg["id"], {"coffees": coffees, "roasters": roasters})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/maro_year",
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_get_maro_year(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return annual MARO Year summary if available."""
    try:
        coord = get_coordinator(hass, msg.get("entry_id"))
        year_data = coord.data.maro_year if coord.data else None
        if year_data is None:
            year_data = await coord.api.async_get_maro_year()
    except (HomeAssistantError, MaroApiError) as err:
        connection.send_error(msg["id"], "api_error", str(err))
        return
    connection.send_result(msg["id"], {"maro_year": year_data})
