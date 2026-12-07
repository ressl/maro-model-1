"""The MARO Model 1 integration for Home Assistant (Local-First + Optional Cloud)."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import MaroApiClient
from .auth import MaroAuthClient, TokenData, extract_account_claims
from .const import (
    AUTH_METHOD_PKCE_SPA,
    CONF_ACCESS_TOKEN,
    CONF_AUTH_METHOD,
    CONF_DISPLAY_NAME,
    CONF_EMAIL,
    CONF_EXPIRES_AT,
    CONF_ID_TOKEN,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_HOST,
    CONF_LOCAL_VERIFY_SSL,
    CONF_MACHINE_IDS,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    FRONTEND_CARD_URL,
    FRONTEND_URL_BASE,
)
from .coordinator import MaroDataUpdateCoordinator, MaroLocalCoordinator
from .local_api import MaroLocalApiClient
from .services import async_register_services, async_unregister_services
from .websocket_api import async_register_websocket_commands

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.BUTTON,
    Platform.TEXT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.UPDATE,
]

type MaroConfigEntry = ConfigEntry[MaroDataUpdateCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up domain-level frontend assets and WebSocket commands."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend(hass)
    async_register_websocket_commands(hass)
    return True


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve bundled Lovelace custom cards and auto-register as extra JS resource."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("frontend_registered"):
        return

    frontend_dir = Path(__file__).parent / "frontend"
    if not frontend_dir.exists():
        return

    if getattr(hass, "http", None) is not None:
        try:
            await hass.http.async_register_static_paths(
                [
                    StaticPathConfig(
                        FRONTEND_URL_BASE,
                        str(frontend_dir),
                        cache_headers=False,
                    )
                ]
            )
            add_extra_js_url(hass, FRONTEND_CARD_URL)
            domain_data["frontend_registered"] = True
            _LOGGER.debug("Registered MARO Model 1 Lovelace cards at %s", FRONTEND_CARD_URL)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not register MARO frontend static path: %s", err)


async def async_setup_entry(hass: HomeAssistant, entry: MaroConfigEntry) -> bool:
    """Set up MARO Model 1 from a config entry (Local-only, Cloud-only, or Hybrid)."""
    hass.data.setdefault(DOMAIN, {})
    await _async_register_frontend(hass)
    async_register_websocket_commands(hass)

    local_host = str(entry.data.get(CONF_LOCAL_HOST) or "").strip()
    local_token = str(entry.data.get(CONF_LOCAL_API_TOKEN) or "").strip()
    has_local = bool(local_host and local_token)
    has_cloud = bool(entry.data.get(CONF_ACCESS_TOKEN) or entry.data.get(CONF_REFRESH_TOKEN))

    local_coordinator: MaroLocalCoordinator | None = None
    if has_local:
        verify_ssl = bool(entry.data.get(CONF_LOCAL_VERIFY_SSL, False))
        local_session = async_get_clientsession(hass, verify_ssl=verify_ssl)
        local_api = MaroLocalApiClient(
            session=local_session,
            host=local_host,
            api_token=local_token,
            verify_ssl=verify_ssl,
        )
        local_coordinator = MaroLocalCoordinator(hass, entry, local_api)

    auth: MaroAuthClient | None = None
    api: MaroApiClient | None = None
    if has_cloud:
        cloud_session = async_get_clientsession(hass)
        initial_tokens = TokenData(
            access_token=str(entry.data.get(CONF_ACCESS_TOKEN, "")),
            refresh_token=entry.data.get(CONF_REFRESH_TOKEN),
            id_token=entry.data.get(CONF_ID_TOKEN),
            expires_at=float(entry.data.get(CONF_EXPIRES_AT, 0.0)),
            auth_method=str(entry.data.get(CONF_AUTH_METHOD, AUTH_METHOD_PKCE_SPA)),
        )

        async def _async_persist_tokens(new_tokens: TokenData) -> None:
            """Persist rotated refresh/access/id tokens into the ConfigEntry."""
            claims = extract_account_claims(new_tokens.id_token, new_tokens.access_token)
            updated_data = {
                **entry.data,
                **new_tokens.to_dict(),
            }
            if claims.display_name:
                updated_data[CONF_DISPLAY_NAME] = claims.display_name
            if claims.email:
                updated_data[CONF_EMAIL] = claims.email
            if claims.machine_ids:
                updated_data[CONF_MACHINE_IDS] = claims.machine_ids
            hass.config_entries.async_update_entry(entry, data=updated_data)

        auth = MaroAuthClient(
            session=cloud_session,
            token_data=initial_tokens,
            on_token_update=_async_persist_tokens,
            email=entry.data.get(CONF_EMAIL),
            password=entry.data.get(CONF_PASSWORD),
        )
        api = MaroApiClient(session=cloud_session, auth=auth)

    coordinator = MaroDataUpdateCoordinator(
        hass,
        entry,
        auth,
        api,
        local_coordinator=local_coordinator,
    )

    if local_coordinator is not None and has_cloud:
        local_coordinator.set_on_brew_finished(coordinator.schedule_post_brew_cloud_sync)

    # Initial refresh strategy:
    # - Local-only: require local API to respond (retries cleanly via ConfigEntryNotReady)
    # - Cloud-only: require cloud API to respond (existing behavior)
    # - Hybrid: fetch cloud + best-effort initial local refresh (propagating local 401 auth errors)
    #   so cloud history/stats remain available even if the machine is switched off at a smart plug.
    if has_cloud:
        await coordinator.async_config_entry_first_refresh()
        if local_coordinator is not None:
            await local_coordinator.async_refresh()
            if isinstance(local_coordinator.last_exception, ConfigEntryAuthFailed):
                raise local_coordinator.last_exception
            if not local_coordinator.last_update_success:
                _LOGGER.warning(
                    "MARO Model 1 local API (%s) unreachable on startup; "
                    "cloud data loaded and local entities will recover automatically when online",
                    local_host,
                )
    elif local_coordinator is not None:
        await local_coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    hass.data[DOMAIN].setdefault("coordinators", {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_register_services(hass)

    entry.async_on_unload(coordinator.cancel_pending_tasks)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: MaroConfigEntry) -> None:
    """Reload entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MaroConfigEntry) -> bool:
    """Unload a MARO Model 1 config entry."""
    coordinator: MaroDataUpdateCoordinator | None = getattr(entry, "runtime_data", None)
    if coordinator is not None:
        coordinator.cancel_pending_tasks()
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinators: dict[str, MaroDataUpdateCoordinator] = hass.data.get(DOMAIN, {}).get(
            "coordinators", {}
        )
        coordinators.pop(entry.entry_id, None)
        if not coordinators:
            async_unregister_services(hass)
    return unload_ok
