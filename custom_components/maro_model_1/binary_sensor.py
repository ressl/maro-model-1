"""Binary sensor platform for MARO Model 1 (local live status alerts & cloud maintenance/shot flags)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .coordinator import MaroDataUpdateCoordinator, MaroLocalData
from .entity import (
    MaroBaseEntity,
    MaroLocalEntity,
    MaroMachineEntity,
    effective_machine_ids,
)

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MaroLocalBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a Firmware 2.2+ local REST API binary sensor."""

    is_on_fn: Callable[[MaroLocalData], bool]
    attr_fn: Callable[[MaroLocalData], dict[str, Any]] | None = None


@dataclass(frozen=True, kw_only=True)
class MaroMachineBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a per-machine MARO binary sensor."""

    is_on_fn: Callable[[dict[str, Any], MaroDataUpdateCoordinator], bool]
    attr_fn: Callable[[dict[str, Any], MaroDataUpdateCoordinator], dict[str, Any]] | None = None


@dataclass(frozen=True, kw_only=True)
class MaroAccountBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a shot/account MARO binary sensor."""

    is_on_fn: Callable[[MaroDataUpdateCoordinator], bool]


LOCAL_BINARY_SENSORS: tuple[MaroLocalBinarySensorDescription, ...] = (
    MaroLocalBinarySensorDescription(
        key="water_tank_empty",
        translation_key="water_tank_empty",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda d: d.status == "water_empty",
        attr_fn=lambda d: {
            "status": d.status,
            "waiting_confirmation": d.status == "water_full",
        },
    ),
    MaroLocalBinarySensorDescription(
        key="machine_fault",
        translation_key="machine_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda d: d.status == "panic",
        attr_fn=lambda d: {"status": d.status},
    ),
    MaroLocalBinarySensorDescription(
        key="brewing",
        translation_key="brewing",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda d: d.is_brewing,
        attr_fn=lambda d: {"status": d.status},
    ),
    MaroLocalBinarySensorDescription(
        key="ready",
        translation_key="ready",
        is_on_fn=lambda d: d.is_ready,
        attr_fn=lambda d: {"status": d.status},
    ),
)

MACHINE_BINARY_SENSORS: tuple[MaroMachineBinarySensorDescription, ...] = (
    MaroMachineBinarySensorDescription(
        key="backflush_due",
        translation_key="backflush_due",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda s, c: int(s.get("shots_since_backflush") or 0) >= c.backflush_threshold,
        attr_fn=lambda s, c: {
            "shots_since_backflush": int(s.get("shots_since_backflush") or 0),
            "threshold": c.backflush_threshold,
        },
    ),
    MaroMachineBinarySensorDescription(
        key="descale_due",
        translation_key="descale_due",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda s, c: int(s.get("shots_since_descale") or 0) >= c.descale_threshold,
        attr_fn=lambda s, c: {
            "shots_since_descale": int(s.get("shots_since_descale") or 0),
            "threshold": c.descale_threshold,
        },
    ),
)

ACCOUNT_BINARY_SENSORS: tuple[MaroAccountBinarySensorDescription, ...] = (
    MaroAccountBinarySensorDescription(
        key="last_shot_channeling",
        translation_key="last_shot_channeling",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda c: bool(
            c.data
            and c.data.latest_shot_analytics
            and c.data.latest_shot_analytics.channeling_suspected
        ),
    ),
    MaroAccountBinarySensorDescription(
        key="last_shot_shared",
        translation_key="last_shot_shared",
        is_on_fn=lambda c: bool(
            c.data and c.data.latest_shot and c.data.latest_shot.get("shared")
        ),
    ),
    MaroAccountBinarySensorDescription(
        key="last_shot_recipe",
        translation_key="last_shot_recipe",
        is_on_fn=lambda c: bool(
            c.data and c.data.latest_shot and c.data.latest_shot.get("markedAsRecipe")
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 binary sensors (local and/or cloud)."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = [MaroCloudAvailable(coordinator)]

    if coordinator.local_enabled:
        for local_desc in LOCAL_BINARY_SENSORS:
            entities.append(MaroLocalBinarySensor(coordinator, local_desc))

    added_machines: set[str] = set()
    if coordinator.cloud_configured:
        for machine_id in effective_machine_ids(coordinator):
            added_machines.add(machine_id)
            for desc in MACHINE_BINARY_SENSORS:
                entities.append(MaroMachineBinarySensor(coordinator, machine_id, desc))

        for desc in ACCOUNT_BINARY_SENSORS:
            entities.append(MaroAccountBinarySensor(coordinator, desc))

    async_add_entities(entities)

    if coordinator.cloud_configured:

        @callback
        def _async_add_new_machines() -> None:
            new_entities: list[BinarySensorEntity] = []
            for machine_id in effective_machine_ids(coordinator):
                if machine_id in added_machines:
                    continue
                added_machines.add(machine_id)
                for desc in MACHINE_BINARY_SENSORS:
                    new_entities.append(MaroMachineBinarySensor(coordinator, machine_id, desc))
            if new_entities:
                async_add_entities(new_entities)

        entry.async_on_unload(coordinator.async_add_listener(_async_add_new_machines))


class MaroCloudAvailable(MaroBaseEntity, BinarySensorEntity):
    """Signal capability changes to dashboards even when cloud entities are unavailable."""

    _attr_translation_key = "cloud_available"
    _attr_icon = "mdi:cloud-check-outline"

    def __init__(self, coordinator: MaroDataUpdateCoordinator) -> None:
        super().__init__(coordinator, "binary_cloud_available")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.cloud_available

    @property
    def extra_state_attributes(self) -> dict[str, bool]:
        return {
            "configured": self.coordinator.cloud_configured,
            "enabled": self.coordinator.cloud_enabled,
            "local": self.coordinator.local_enabled,
        }


class MaroLocalBinarySensor(MaroLocalEntity, BinarySensorEntity):
    """Local Firmware 2.2+ status binary sensor."""

    entity_description: MaroLocalBinarySensorDescription

    def __init__(
        self,
        hub: MaroDataUpdateCoordinator,
        description: MaroLocalBinarySensorDescription,
    ) -> None:
        super().__init__(hub, f"binary_{description.key}")
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        if self.local_data is None or self.local_data.status == "unknown":
            return None
        return self.entity_description.is_on_fn(self.local_data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if not self.entity_description.attr_fn or self.local_data is None:
            return None
        return self.entity_description.attr_fn(self.local_data)


class MaroMachineBinarySensor(MaroMachineEntity, BinarySensorEntity):
    """Per-machine maintenance problem binary sensor."""

    entity_description: MaroMachineBinarySensorDescription

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        machine_id: str,
        description: MaroMachineBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, machine_id, f"binary_{description.key}")
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self.entity_description.is_on_fn(self.machine_stats, self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if not self.entity_description.attr_fn:
            return None
        return self.entity_description.attr_fn(self.machine_stats, self.coordinator)


class MaroAccountBinarySensor(MaroBaseEntity, BinarySensorEntity):
    """Account/shot binary sensor."""

    entity_description: MaroAccountBinarySensorDescription

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        description: MaroAccountBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, f"binary_{description.key}")
        self.entity_description = description

    @property
    def is_on(self) -> bool:
        return self.entity_description.is_on_fn(self.coordinator)
