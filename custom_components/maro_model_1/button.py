"""Button platform for MARO Model 1 (local preheat/sleep actions & refresh/cloud sync)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .auth import MaroAuthError
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity, MaroLocalEntity
from .local_api import MaroLocalApiError, MaroLocalBusyError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 buttons (local and/or cloud)."""
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = []

    if coordinator.local_enabled:
        entities.extend(
            [
                MaroPreheatButton(coordinator),
                MaroSleepButton(coordinator),
            ]
        )

    entities.append(MaroForceRefreshButton(coordinator))

    if coordinator.cloud_enabled:
        entities.extend(
            [
                MaroRefreshSlowCatalogButton(coordinator),
                MaroRefreshClaimsButton(coordinator),
            ]
        )

    async_add_entities(entities)


class MaroPreheatButton(MaroLocalEntity, ButtonEntity):
    """Wake the MARO Model 1 from sleep and start preheating via local POST /api/action."""

    _attr_translation_key = "preheat"
    _attr_icon = "mdi:fire"

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "button_preheat")

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_preheat()
        except MaroLocalBusyError as err:
            raise HomeAssistantError(f"MARO Model 1 is busy and cannot preheat: {err}") from err
        except MaroLocalApiError as err:
            raise HomeAssistantError(f"Failed to preheat MARO Model 1: {err}") from err


class MaroSleepButton(MaroLocalEntity, ButtonEntity):
    """Send the idle MARO Model 1 to sleep via local POST /api/action."""

    _attr_translation_key = "sleep"
    _attr_icon = "mdi:power-sleep"

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "button_sleep")

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_sleep()
        except MaroLocalBusyError as err:
            raise HomeAssistantError(f"MARO Model 1 is busy and cannot sleep: {err}") from err
        except MaroLocalApiError as err:
            raise HomeAssistantError(f"Failed to send MARO Model 1 to sleep: {err}") from err


class MaroForceRefreshButton(MaroBaseEntity, ButtonEntity):
    """Force immediate refresh of local status/profiles and/or cloud shots & stats."""

    _attr_translation_key = "force_refresh"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "button_force_refresh")

    async def async_press(self) -> None:
        await self.coordinator.async_force_refresh(include_slow=False)


class MaroRefreshSlowCatalogButton(MaroBaseEntity, ButtonEntity):
    """Force full cloud sync including coffees, roasters, changelog, events, and annual stats."""

    _attr_translation_key = "full_sync"
    _attr_icon = "mdi:cloud-sync"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "button_full_sync")

    async def async_press(self) -> None:
        self.coordinator.invalidate_catalog_cache()
        await self.coordinator.async_force_refresh(include_medium=False, include_slow=True)


class MaroRefreshClaimsButton(MaroBaseEntity, ButtonEntity):
    """Force OAuth token refresh to pick up updated machine registrations or display name."""

    _attr_translation_key = "refresh_claims"
    _attr_icon = "mdi:account-sync"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "button_refresh_claims")

    async def async_press(self) -> None:
        if self.coordinator.auth is None:
            raise HomeAssistantError("MARO Home Cloud is not connected")
        try:
            await self.coordinator.auth.async_get_valid_access_token(force_refresh=True)
        except MaroAuthError as err:
            raise HomeAssistantError(f"Failed to refresh MARO account claims: {err}") from err
        await self.coordinator.async_force_refresh(include_slow=False)
