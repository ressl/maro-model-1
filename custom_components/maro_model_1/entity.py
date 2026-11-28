"""Base entity classes & DeviceInfo helpers for MARO Model 1."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, HOME_BASE_URL, MANUFACTURER, MODEL
from .coordinator import MaroDataUpdateCoordinator


def build_machine_device_info(
    coordinator: MaroDataUpdateCoordinator,
    machine_id: str,
) -> DeviceInfo:
    """Build Home Assistant DeviceInfo for a specific MARO Model 1 espresso machine."""
    stats = (coordinator.data.machine_stats.get(machine_id) if coordinator.data else None) or {}
    sw_version = stats.get("version")
    short_id = machine_id[-4:] if len(machine_id) > 4 else machine_id
    multi = coordinator.data is not None and len(coordinator.data.machine_ids) > 1
    name = f"MARO Model 1 ({short_id})" if multi else "MARO Model 1"

    return DeviceInfo(
        identifiers={(DOMAIN, machine_id)},
        name=name,
        manufacturer=MANUFACTURER,
        model=MODEL,
        serial_number=machine_id,
        sw_version=str(sw_version) if sw_version else None,
        configuration_url=HOME_BASE_URL,
    )


def build_primary_device_info(coordinator: MaroDataUpdateCoordinator) -> DeviceInfo:
    """Attach account/shot entities to the sole machine when 1 machine exists, else Account hub."""
    machine_ids = coordinator.data.machine_ids if coordinator.data else []
    if len(machine_ids) == 1:
        return build_machine_device_info(coordinator, machine_ids[0])

    display = (coordinator.data.display_name if coordinator.data else "") or "Account"
    return DeviceInfo(
        identifiers={(DOMAIN, f"account_{coordinator.config_entry.entry_id}")},
        name=f"MARO Home ({display})",
        manufacturer=MANUFACTURER,
        model="MARO Home Cloud",
        configuration_url=HOME_BASE_URL,
    )


class MaroBaseEntity(CoordinatorEntity[MaroDataUpdateCoordinator]):
    """Shared base entity for MARO Model 1."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        unique_suffix: str,
    ) -> None:
        """Initialize base entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{unique_suffix}"
        self._attr_device_info = build_primary_device_info(coordinator)


class MaroMachineEntity(CoordinatorEntity[MaroDataUpdateCoordinator]):
    """Base entity bound to a specific MARO Model 1 machine ID."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        machine_id: str,
        unique_suffix: str,
    ) -> None:
        """Initialize machine-scoped entity."""
        super().__init__(coordinator)
        self._machine_id = machine_id
        self._attr_unique_id = f"{machine_id}_{unique_suffix}"
        self._attr_device_info = build_machine_device_info(coordinator, machine_id)

    @property
    def machine_stats(self) -> dict:
        """Return stats dict for this machine."""
        if not self.coordinator.data:
            return {}
        return self.coordinator.data.machine_stats.get(self._machine_id, {})
