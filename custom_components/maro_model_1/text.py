"""Text platform for MARO Model 1 (read & write account display name)."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .api import MaroApiError
from .const import DOMAIN
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity, async_require_write_access

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 text entities (only when cloud & write actions are enabled)."""
    coordinator = entry.runtime_data
    if not coordinator.cloud_enabled or not coordinator.write_actions_enabled:
        registry = er.async_get(hass)
        entity_id = registry.async_get_entity_id(
            "text", DOMAIN, f"{entry.entry_id}_text_display_name"
        )
        if entity_id:
            registry.async_remove(entity_id)
        return

    async_add_entities([MaroDisplayNameText(coordinator)])


class MaroDisplayNameText(MaroBaseEntity, TextEntity):
    """Account display name in MARO Home & Community (PATCH /api/v1/users/my-displayname)."""

    _attr_translation_key = "display_name"
    _attr_icon = "mdi:account-edit"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min = 1
    _attr_native_max = 60

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "text_display_name")

    @property
    def native_value(self) -> str | None:
        if not self.coordinator.data:
            return None
        return self.coordinator.data.display_name or None

    async def async_set_value(self, value: str) -> None:
        await async_require_write_access(self.hass, self.coordinator, self._context)
        if self.coordinator.api is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="cloud_not_configured",
            )
        normalized = " ".join(value.strip().split())[:60]
        if not normalized:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="empty_display_name",
            )
        try:
            await self.coordinator.api.async_change_display_name(normalized)
        except (MaroApiError, ValueError) as err:
            raise HomeAssistantError(f"Failed to update MARO display name: {err}") from err
        self.coordinator.set_display_name_local(normalized)
