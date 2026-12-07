"""Switch platform for MARO Model 1 (local preheat/sleep power & optional cloud write switches)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .api import MaroApiError
from .const import DOMAIN
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity, MaroLocalEntity, async_require_write_access
from .local_api import MaroLocalApiError, MaroLocalBusyError, MaroLocalConnectionError

PARALLEL_UPDATES = 1

_WRITE_SWITCH_UNIQUE_SUFFIXES = (
    "switch_share_latest_shot",
    "switch_mark_latest_shot_recipe",
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 switches (local power switch + opt-in cloud write switches)."""
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []

    if coordinator.local_enabled:
        entities.append(MaroMachinePowerSwitch(coordinator))

    if coordinator.cloud_enabled and coordinator.write_actions_enabled:
        entities.extend(
            [
                MaroShareLatestShotSwitch(coordinator),
                MaroRecipeLatestShotSwitch(coordinator),
            ]
        )
    else:
        registry = er.async_get(hass)
        for suffix in _WRITE_SWITCH_UNIQUE_SUFFIXES:
            entity_id = registry.async_get_entity_id(
                "switch", DOMAIN, f"{entry.entry_id}_{suffix}"
            )
            if entity_id:
                registry.async_remove(entity_id)

    if entities:
        async_add_entities(entities)


class MaroMachinePowerSwitch(MaroLocalEntity, SwitchEntity):
    """Local switch to wake & preheat (`turn_on`) or put to sleep (`turn_off`) via POST /api/action."""

    _attr_translation_key = "machine_power"
    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_icon = "mdi:power"

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "switch_machine_power")

    @property
    def is_on(self) -> bool | None:
        if self.local_data is None:
            return None
        return self.local_data.is_awake

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.local_data is None:
            return {}
        return {
            "status": self.local_data.status,
            "is_ready": self.local_data.is_ready,
            "can_control": self.local_data.can_control,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        try:
            await self.coordinator.async_preheat()
        except MaroLocalBusyError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_busy",
                translation_placeholders={
                    "status": self.local_data.status if self.local_data else "busy"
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
                translation_placeholders={"host": self.coordinator.local_api.host},
            ) from err

    async def async_turn_off(self, **kwargs: Any) -> None:
        try:
            await self.coordinator.async_sleep()
        except MaroLocalBusyError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="machine_busy",
                translation_placeholders={
                    "status": self.local_data.status if self.local_data else "busy"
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
                translation_placeholders={"host": self.coordinator.local_api.host},
            ) from err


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
            if self.coordinator.api is not None and shot_id and self.is_on
            else None,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set_shared(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set_shared(False)

    async def _async_set_shared(self, shared: bool) -> None:
        await async_require_write_access(self.hass, self.coordinator, self._context)
        if self.coordinator.api is None:
            raise HomeAssistantError("MARO Home Cloud is not connected")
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
        if self.coordinator.api is None:
            raise HomeAssistantError("MARO Home Cloud is not connected")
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
