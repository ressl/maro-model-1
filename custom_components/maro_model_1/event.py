"""Event platform for MARO Model 1 (local brew_started & brew_completed events)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroLocalEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 local brew event entity."""
    coordinator = entry.runtime_data
    if not coordinator.local_enabled:
        return
    async_add_entities([MaroBrewEventEntity(coordinator)])


class MaroBrewEventEntity(MaroLocalEntity, EventEntity):
    """Native Home Assistant Event entity fired on local brew start and completion."""

    _attr_translation_key = "brew"
    _attr_event_types = ["brew_started", "brew_completed"]

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        """Initialize the local brew event entity."""
        super().__init__(hub, "event_brew")

    async def async_added_to_hass(self) -> None:
        """Subscribe to local coordinator brew transition callbacks."""
        await super().async_added_to_hass()
        # Before 2.8.2 only the event entity persisted the duration.
        attributes = self.state_attributes
        if self.state is not None and attributes.get("event_type") == "brew_completed":
            self.coordinator.restore_brew_duration(attributes.get("duration_s"), from_event=True)
        self.async_on_remove(self.coordinator.add_brew_event_listener(self._handle_brew_event))

    @callback
    def _handle_brew_event(self, event_type: str, event_data: dict[str, Any]) -> None:
        """Trigger the HA event entity and write state immediately."""
        clean_data = {k: v for k, v in event_data.items() if v is not None}
        self._trigger_event(event_type, clean_data)
        self.async_write_ha_state()
