"""Number platform for MARO Model 1 (local auto-sleep & cup tray, cloud maintenance intervals)."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import EntityCategory, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .const import DOMAIN, LOCAL_CUP_TRAY_MAX_TEMPERATURE
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroBaseEntity, MaroLocalEntity, async_when_heaters_reported
from .local_api import MaroLocalApiError, MaroLocalBusyError, MaroLocalConnectionError

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 number entities (local auto-sleep & cup tray, cloud maintenance)."""
    coordinator = entry.runtime_data
    entities: list[RestoreNumber] = []

    if coordinator.local_enabled:
        entities.append(MaroAutoSleepNumber(coordinator))
        async_when_heaters_reported(
            coordinator, lambda: async_add_entities([MaroCupTrayNumber(coordinator)])
        )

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


class MaroCupTrayNumber(MaroLocalEntity, NumberEntity):
    """Cup tray target temperature (firmware 2.2.2+). 30 °C and below switch the heater off."""

    _attr_translation_key = "cup_tray_temperature"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 0
    _attr_native_max_value = LOCAL_CUP_TRAY_MAX_TEMPERATURE
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "number_cup_tray_temperature")

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.local_data is not None
            and self.local_data.machine is not None
        )

    @property
    def native_value(self) -> float | None:
        """Return the target, or None while the machine cannot heat the tray (e.g. asleep)."""
        machine = self.local_data.machine if self.local_data else None
        return machine.cup_tray_target if machine else None

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.async_set_cup_tray(value)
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
