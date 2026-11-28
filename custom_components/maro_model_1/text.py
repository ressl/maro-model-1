"""Text platform for MARO Model 1 (read & write account display name)."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .api import MaroApiError
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 text entities."""
    coordinator = entry.runtime_data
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
        normalized = " ".join(value.strip().split())[:60]
        if not normalized:
            raise HomeAssistantError("MARO display name cannot be empty")
        try:
            await self.coordinator.api.async_change_display_name(normalized)
        except (MaroApiError, ValueError) as err:
            raise HomeAssistantError(f"Failed to update MARO display name: {err}") from err
        self.coordinator.set_display_name_local(normalized)
