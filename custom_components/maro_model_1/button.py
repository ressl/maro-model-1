"""Button platform for MARO Model 1 (force sync & token/claims refresh)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .auth import MaroAuthError
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 buttons."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            MaroForceRefreshButton(coordinator),
            MaroRefreshSlowCatalogButton(coordinator),
            MaroRefreshClaimsButton(coordinator),
        ]
    )


class MaroForceRefreshButton(MaroBaseEntity, ButtonEntity):
    """Force immediate refresh of shots, stats, and 30-day usage with x-force-refresh."""

    _attr_translation_key = "force_refresh"
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "button_force_refresh")

    async def async_press(self) -> None:
        await self.coordinator.async_force_refresh(include_slow=False)


class MaroRefreshSlowCatalogButton(MaroBaseEntity, ButtonEntity):
    """Force full sync including coffees, roasters, changelog, events, and annual stats."""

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
        try:
            await self.coordinator.auth.async_get_valid_access_token(force_refresh=True)
        except MaroAuthError as err:
            raise HomeAssistantError(f"Failed to refresh MARO account claims: {err}") from err
        await self.coordinator.async_force_refresh(include_slow=False)
