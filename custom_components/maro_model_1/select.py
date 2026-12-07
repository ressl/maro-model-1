"""Select platform for MARO Model 1 (local active brew profile & cloud inspected shot selector)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity, MaroLocalEntity
from .local_api import MaroLocalApiError, MaroLocalBusyError, MaroLocalNotFoundError


def _format_shot_option(shot: dict[str, Any]) -> str:
    shot_id = str(shot.get("shotId") or "")
    roaster = (shot.get("roaster") or {}).get("name", "") if isinstance(shot.get("roaster"), dict) else ""
    coffee = (shot.get("coffee") or {}).get("name", "") if isinstance(shot.get("coffee"), dict) else ""
    date_str = str(shot.get("date") or "")
    label = f"{roaster} {coffee}".strip() or "Shot"
    return f"{shot_id} | {label} ({date_str})" if date_str else f"{shot_id} | {label}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 select entities (local active profile + optional cloud shot picker)."""
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = []

    if coordinator.local_enabled:
        entities.append(MaroActiveBrewProfileSelect(coordinator))

    if coordinator.cloud_enabled:
        entities.append(MaroInspectedShotSelect(coordinator))

    if entities:
        async_add_entities(entities)


class MaroActiveBrewProfileSelect(MaroLocalEntity, SelectEntity):
    """Select the active diary brew profile on MARO Model 1 via local POST /api/profiles."""

    _attr_translation_key = "active_brew_profile"
    _attr_icon = "mdi:coffee-maker-check"

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "select_active_brew_profile")

    @property
    def options(self) -> list[str]:
        if self.local_data is None:
            return []
        return list(self.local_data.profiles_response.label_map().keys())

    @property
    def current_option(self) -> str | None:
        if self.local_data is None or not self.local_data.active_profile_id:
            return None
        for label, prof in self.local_data.profiles_response.label_map().items():
            if prof.id == self.local_data.active_profile_id:
                return label
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self.local_data is None:
            return {}
        serialized = self.local_data.profiles_response.to_dict()
        active_prof = self.local_data.active_profile
        return {
            "active_profile_id": self.local_data.active_profile_id,
            "active_roaster": active_prof.roaster if active_prof else None,
            "active_coffee": active_prof.coffee if active_prof else None,
            "active_profile_name": active_prof.name if active_prof else None,
            "active_mode": active_prof.mode if active_prof else None,
            "can_control": self.local_data.can_control,
            "profiles": serialized["profiles"],
        }

    async def async_select_option(self, option: str) -> None:
        if self.local_data is None:
            raise HomeAssistantError("MARO Model 1 local profile list is not available yet")
        lmap = self.local_data.profiles_response.label_map()
        profile = lmap.get(option)
        if profile is None:
            # Also tolerate direct `roaster/coffee/profile` ID if passed programmatically
            for candidate in self.local_data.profiles:
                if candidate.id == option.strip():
                    profile = candidate
                    break
        if profile is None:
            raise HomeAssistantError(f"Unknown MARO Model 1 brew profile: {option}")

        try:
            await self.coordinator.async_select_profile(profile.id)
        except MaroLocalBusyError as err:
            raise HomeAssistantError(
                f"Cannot switch brew profile while MARO Model 1 is busy ({self.local_data.status}): {err}"
            ) from err
        except MaroLocalNotFoundError as err:
            raise HomeAssistantError(
                f"MARO Model 1 did not find profile '{profile.id}': {err}"
            ) from err
        except MaroLocalApiError as err:
            raise HomeAssistantError(
                f"Failed to select MARO Model 1 brew profile '{profile.id}': {err}"
            ) from err


class MaroInspectedShotSelect(MaroBaseEntity, SelectEntity):
    """Select one of the recent MARO cloud shots to inspect in the dashboard or automations."""

    _attr_translation_key = "inspected_shot"
    _attr_icon = "mdi:playlist-play"

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "select_inspected_shot")

    def _option_map(self) -> dict[str, str]:
        if not self.coordinator.data:
            return {}
        shots = self.coordinator.data.recent_shots or (
            [self.coordinator.data.latest_shot] if self.coordinator.data.latest_shot else []
        )
        mapping: dict[str, str] = {}
        for shot in shots:
            sid = str(shot.get("shotId") or "").strip()
            if sid:
                mapping[_format_shot_option(shot)] = sid
        return mapping

    @property
    def options(self) -> list[str]:
        opts = list(self._option_map().keys())
        return opts if opts else ["none"]

    @property
    def current_option(self) -> str | None:
        mapping = self._option_map()
        if not mapping:
            return "none"
        selected_id = self.coordinator.selected_shot_id
        for label, sid in mapping.items():
            if sid == selected_id:
                return label
        return next(iter(mapping.keys()))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"selected_shot_id": self.coordinator.selected_shot_id}

    async def async_select_option(self, option: str) -> None:
        mapping = self._option_map()
        shot_id = mapping.get(option)
        if shot_id:
            self.coordinator.set_selected_shot_id(shot_id)
