"""Number platform for MARO Model 1 (configurable maintenance intervals)."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 maintenance threshold number entities (cloud mode)."""
    coordinator = entry.runtime_data
    if not coordinator.cloud_enabled:
        return
    async_add_entities(
        [
            MaroMaintenanceThresholdNumber(
                coordinator,
                key="backflush_interval",
                icon="mdi:shimmer",
                min_value=10,
                max_value=500,
                step=5,
                attr_name="backflush_threshold",
            ),
            MaroMaintenanceThresholdNumber(
                coordinator,
                key="descale_interval",
                icon="mdi:water-alert",
                min_value=50,
                max_value=5000,
                step=25,
                attr_name="descale_threshold",
            ),
        ]
    )


class MaroMaintenanceThresholdNumber(MaroBaseEntity, RestoreNumber):
    """Configurable shot threshold for Backflush / Descale reminder alerts."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = "shots"
    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        *,
        key: str,
        icon: str,
        min_value: float,
        max_value: float,
        step: float,
        attr_name: str,
    ) -> None:
        super().__init__(coordinator, f"number_{key}")
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_native_min_value = min_value
        self._attr_native_max_value = max_value
        self._attr_native_step = step
        self._coordinator_attr = attr_name

    async def async_added_to_hass(self) -> None:
        """Restore persisted maintenance threshold across HA restarts."""
        await super().async_added_to_hass()
        last_data = await self.async_get_last_number_data()
        if last_data and last_data.native_value is not None:
            val = int(last_data.native_value)
            if self._attr_native_min_value <= val <= self._attr_native_max_value:
                setattr(self.coordinator, self._coordinator_attr, val)
                self.coordinator.async_update_listeners()

    @property
    def native_value(self) -> float:
        return float(getattr(self.coordinator, self._coordinator_attr))

    async def async_set_native_value(self, value: float) -> None:
        setattr(self.coordinator, self._coordinator_attr, int(value))
        self.coordinator.async_update_listeners()
