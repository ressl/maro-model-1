"""Number platform for MARO Model 1 (local auto-sleep timer & cloud maintenance intervals)."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity, MaroLocalEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 number entities (local auto-sleep & cloud maintenance intervals)."""
    coordinator = entry.runtime_data
    entities: list[RestoreNumber] = []

    if coordinator.local_enabled:
        entities.append(MaroAutoSleepNumber(coordinator))

    if coordinator.cloud_configured:
        entities.extend(
            [
                MaroMaintenanceThresholdNumber(
                    coordinator,
                    key="backflush_interval",
                    min_value=10,
                    max_value=500,
                    step=5,
                    attr_name="backflush_threshold",
                ),
                MaroMaintenanceThresholdNumber(
                    coordinator,
                    key="descale_interval",
                    min_value=50,
                    max_value=5000,
                    step=25,
                    attr_name="descale_threshold",
                ),
            ]
        )

    if entities:
        async_add_entities(entities)


class MaroAutoSleepNumber(MaroLocalEntity, RestoreNumber):
    """Automatically put MARO Model 1 to sleep after N idle/preheated minutes (0 = disabled)."""

    _attr_translation_key = "auto_sleep_minutes"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 0
    _attr_native_max_value = 240
    _attr_native_step = 5
    _attr_mode = NumberMode.BOX

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "number_auto_sleep_minutes")

    async def async_added_to_hass(self) -> None:
        """Restore configured auto-sleep timeout across HA restarts."""
        await super().async_added_to_hass()
        last_data = await self.async_get_last_number_data()
        if last_data and last_data.native_value is not None:
            val = int(last_data.native_value)
            if self._attr_native_min_value <= val <= self._attr_native_max_value:
                self.coordinator.auto_sleep_minutes = val

    @property
    def native_value(self) -> float:
        return float(self.coordinator.auto_sleep_minutes)

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.set_auto_sleep_minutes(int(value))
        self.async_write_ha_state()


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
        min_value: float,
        max_value: float,
        step: float,
        attr_name: str,
    ) -> None:
        super().__init__(coordinator, f"number_{key}")
        self._attr_translation_key = key
        self._attr_native_min_value = min_value
        self._attr_native_max_value = max_value
        self._attr_native_step = step
        self._coordinator_attr = attr_name

    async def async_added_to_hass(self) -> None:
        """Restore persisted maintenance threshold across HA restarts."""
        await super().async_added_to_hass()
        if self._coordinator_attr in self.coordinator.config_entry.options:
            return
        last_data = await self.async_get_last_number_data()
        if last_data and last_data.native_value is not None:
            val = int(last_data.native_value)
            if self._attr_native_min_value <= val <= self._attr_native_max_value:
                # Import a legacy RestoreNumber value once so the options form
                # and the number entity agree on subsequent edits.
                await self.async_set_native_value(val)

    @property
    def native_value(self) -> float:
        return float(getattr(self.coordinator, self._coordinator_attr))

    async def async_set_native_value(self, value: float) -> None:
        threshold = int(value)
        entry = self.coordinator.config_entry
        options = {**entry.options, self._coordinator_attr: threshold}
        # HA can start the update listener inside async_update_entry. Mark only
        # this live change as handled before it compares the options.
        previous = self.coordinator.last_options
        self.coordinator.last_options = {**previous, self._coordinator_attr: threshold}
        try:
            self.hass.config_entries.async_update_entry(entry, options=options)
        except Exception:
            self.coordinator.last_options = previous
            raise
        setattr(self.coordinator, self._coordinator_attr, threshold)
        self.coordinator.async_update_listeners()
