"""Switch platform for MARO Model 1 write actions (share shot, mark as recipe)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .api import MaroApiError
from .const import DOMAIN
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity, async_require_write_access

_WRITE_SWITCH_UNIQUE_SUFFIXES = (
    "switch_share_latest_shot",
    "switch_mark_latest_shot_recipe",
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 switches (only when write actions are explicitly enabled)."""
    coordinator = entry.runtime_data
    if not coordinator.write_actions_enabled:
        registry = er.async_get(hass)
        for suffix in _WRITE_SWITCH_UNIQUE_SUFFIXES:
            entity_id = registry.async_get_entity_id(
                "switch", DOMAIN, f"{entry.entry_id}_{suffix}"
            )
            if entity_id:
                registry.async_remove(entity_id)
        return

    async_add_entities(
        [
            MaroShareLatestShotSwitch(coordinator),
            MaroRecipeLatestShotSwitch(coordinator),
        ]
    )


class MaroShareLatestShotSwitch(MaroBaseEntity, SwitchEntity):
    """Switch to share or unshare the latest MARO shot via PATCH /api/v1/share/shots/{id}."""

    _attr_translation_key = "share_latest_shot"
    _attr_icon = "mdi:share-variant"

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "switch_share_latest_shot")

    def _current_shot_id(self) -> str | None:
        if not self.coordinator.data or not self.coordinator.data.latest_shot:
            return None
        shot_id = self.coordinator.data.latest_shot.get("shotId")
        return str(shot_id) if shot_id else None

    @property
    def available(self) -> bool:
        return super().available and self._current_shot_id() is not None

    @property
    def is_on(self) -> bool:
        if not self.coordinator.data or not self.coordinator.data.latest_shot:
            return False
        return bool(self.coordinator.data.latest_shot.get("shared"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        shot_id = self._current_shot_id()
        return {
            "shot_id": shot_id,
            "share_url": self.coordinator.api.build_share_url(shot_id)
            if shot_id and self.is_on
            else None,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set_shared(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set_shared(False)

    async def _async_set_shared(self, shared: bool) -> None:
        await async_require_write_access(self.hass, self.coordinator, self._context)
        shot_id = self._current_shot_id()
        if not shot_id:
            raise HomeAssistantError("No latest MARO shot available to share")
        try:
            await self.coordinator.api.async_set_shot_shared(shot_id, shared)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to update share state for {shot_id}: {err}") from err
        self.coordinator.invalidate_shot_cache(shot_id)
        if self.coordinator.data and self.coordinator.data.latest_shot:
            self.coordinator.data.latest_shot["shared"] = shared
            self.coordinator.async_update_listeners()
        await self.coordinator.async_force_refresh(
            include_medium=False, include_slow=False, bypass_cooldown=True
        )


class MaroRecipeLatestShotSwitch(MaroBaseEntity, SwitchEntity):
    """Switch to mark/unmark the latest MARO shot as a community recipe."""

    _attr_translation_key = "mark_latest_shot_recipe"
    _attr_icon = "mdi:book-open-variant"

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "switch_mark_latest_shot_recipe")

    def _current_shot_id(self) -> str | None:
        if not self.coordinator.data or not self.coordinator.data.latest_shot:
            return None
        shot_id = self.coordinator.data.latest_shot.get("shotId")
        return str(shot_id) if shot_id else None

    @property
    def available(self) -> bool:
        return super().available and self._current_shot_id() is not None

    @property
    def is_on(self) -> bool:
        if not self.coordinator.data or not self.coordinator.data.latest_shot:
            return False
        return bool(self.coordinator.data.latest_shot.get("markedAsRecipe"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        shot_id = self._current_shot_id()
        return {
            "shot_id": shot_id,
            "template_code": shot_id.upper() if shot_id else None,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set_recipe(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set_recipe(False)

    async def _async_set_recipe(self, mark_as_recipe: bool) -> None:
        await async_require_write_access(self.hass, self.coordinator, self._context)
        shot_id = self._current_shot_id()
        if not shot_id:
            raise HomeAssistantError("No latest MARO shot available to mark as recipe")
        try:
            await self.coordinator.api.async_set_shot_recipe(shot_id, mark_as_recipe)
            if mark_as_recipe:
                # Mirror MARO Home UI: marking as recipe also enables sharing
                await self.coordinator.api.async_set_shot_shared(shot_id, True)
        except MaroApiError as err:
            raise HomeAssistantError(f"Failed to update recipe state for {shot_id}: {err}") from err
        self.coordinator.invalidate_shot_cache(shot_id)
        if self.coordinator.data and self.coordinator.data.latest_shot:
            self.coordinator.data.latest_shot["markedAsRecipe"] = mark_as_recipe
            if mark_as_recipe:
                self.coordinator.data.latest_shot["shared"] = True
            self.coordinator.async_update_listeners()
        await self.coordinator.async_force_refresh(
            include_medium=False, include_slow=False, bypass_cooldown=True
        )
