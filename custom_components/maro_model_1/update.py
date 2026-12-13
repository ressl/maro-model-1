"""Update platform for MARO Model 1 firmware changelog tracking."""

from __future__ import annotations

from homeassistant.components.update import (
    UpdateDeviceClass,
    UpdateEntity,
    UpdateEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .analytics import compare_firmware_versions
from .const import HOME_BASE_URL
from .coordinator import MaroDataUpdateCoordinator
from .entity import MaroMachineEntity, effective_machine_ids

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 firmware update entities (cloud mode)."""
    coordinator = entry.runtime_data
    if not coordinator.cloud_configured:
        return
    added_machines: set[str] = set()
    entities: list[UpdateEntity] = []
    for machine_id in effective_machine_ids(coordinator):
        added_machines.add(machine_id)
        entities.append(MaroFirmwareUpdateEntity(coordinator, machine_id))
    async_add_entities(entities)

    @callback
    def _async_add_new_machines() -> None:
        new_entities: list[UpdateEntity] = []
        for machine_id in effective_machine_ids(coordinator):
            if machine_id in added_machines:
                continue
            added_machines.add(machine_id)
            new_entities.append(MaroFirmwareUpdateEntity(coordinator, machine_id))
        if new_entities:
            async_add_entities(new_entities)

    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_machines))


class MaroFirmwareUpdateEntity(MaroMachineEntity, UpdateEntity):
    """Tracks installed MARO Model 1 firmware against the MARO changelog."""

    _attr_translation_key = "firmware"
    _attr_device_class = UpdateDeviceClass.FIRMWARE
    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
    _attr_release_url = f"{HOME_BASE_URL}/changelog"
    _attr_title = "MARO Model 1 Firmware"

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        machine_id: str,
    ) -> None:
        super().__init__(coordinator, machine_id, "update_firmware")

    @property
    def installed_version(self) -> str | None:
        ver = self.machine_stats.get("version")
        return str(ver) if ver else None

    @property
    def latest_version(self) -> str | None:
        installed = self.installed_version
        cl_ver = self.coordinator.data.latest_changelog_version if self.coordinator.data else None
        if cl_ver and compare_firmware_versions(installed, cl_ver):
            return cl_ver
        return installed

    @property
    def release_summary(self) -> str | None:
        if not self.coordinator.data or not self.coordinator.data.latest_changelog_notes:
            return None
        return self.coordinator.data.latest_changelog_notes[:255]

    async def async_release_notes(self) -> str | None:
        if not self.coordinator.data or not self.coordinator.data.latest_changelog_notes:
            return None
        return self.coordinator.data.latest_changelog_notes
