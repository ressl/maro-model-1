"""Select platform for MARO Model 1 (recent shot selector for dashboard & automations)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity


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
    """Set up MARO Model 1 select entities."""
    coordinator = entry.runtime_data
    async_add_entities([MaroInspectedShotSelect(coordinator)])


class MaroInspectedShotSelect(MaroBaseEntity, SelectEntity):
    """Select one of the recent MARO shots to inspect in the dashboard or automations."""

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
