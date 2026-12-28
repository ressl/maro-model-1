"""Base entity classes & DeviceInfo helpers for MARO Model 1."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_LOCAL_MAC, CONF_MACHINE_IDS, DOMAIN, HOME_BASE_URL, MANUFACTURER, MODEL
from .coordinator import MaroDataUpdateCoordinator, MaroLocalCoordinator, MaroLocalData
from .local_api import (
    LocalProfilesResponse,
    MaroLocalApiError,
    MaroLocalBusyError,
    MaroLocalConnectionError,
    MaroLocalNotFoundError,
)


async def async_require_write_access(
    hass: HomeAssistant,
    coordinator: MaroDataUpdateCoordinator,
    context: Context | None,
) -> None:
    """Enforce read-only-by-default mode and HA admin permissions for MARO cloud write actions."""
    if not coordinator.cloud_enabled or not coordinator.write_actions_enabled:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="read_only_mode",
        )
    if context and context.user_id:
        user = await hass.auth.async_get_user(context.user_id)
        if user is None or not user.is_admin:
            raise Unauthorized(
                context=context,
                user_id=context.user_id,
                permission="admin",
            )


@contextmanager
def translate_local_errors(local: MaroLocalCoordinator) -> Iterator[None]:
    """Raise failed local requests as translated Home Assistant errors."""
    try:
        yield
    except MaroLocalBusyError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="machine_busy",
            translation_placeholders={"status": local.data.status if local.data else "busy"},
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
            translation_placeholders={"host": local.local_api.host},
        ) from err


async def async_apply_local_profile(
    local: MaroLocalCoordinator, profile_id: str
) -> LocalProfilesResponse:
    """Activate a brew profile. Read the list again if the machine no longer has it."""
    with translate_local_errors(local):
        try:
            return await local.async_select_profile(profile_id)
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_profile",
                translation_placeholders={"option": profile_id},
            ) from err
        except MaroLocalNotFoundError as err:
            await local.async_refresh_all()
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="profile_not_found",
                translation_placeholders={"profile_id": profile_id},
            ) from err


def effective_machine_ids(coordinator: MaroDataUpdateCoordinator) -> list[str]:
    """Return discovered cloud machine IDs, falling back to entry.data during a cloud outage."""
    if coordinator.data and coordinator.data.machine_ids:
        return list(coordinator.data.machine_ids)
    raw = coordinator.config_entry.data.get(CONF_MACHINE_IDS)
    if isinstance(raw, list):
        return [str(m).strip() for m in raw if str(m).strip()]
    return []


def build_machine_device_info(
    coordinator: MaroDataUpdateCoordinator,
    machine_id: str,
) -> DeviceInfo:
    """Build Home Assistant DeviceInfo for a specific MARO Model 1 espresso machine."""
    stats = (coordinator.data.machine_stats.get(machine_id) if coordinator.data else None) or {}
    sw_version = stats.get("version")
    short_id = machine_id[-4:] if len(machine_id) > 4 else machine_id
    all_ids = effective_machine_ids(coordinator)
    multi = len(all_ids) > 1
    name = f"MARO Model 1 ({short_id})" if multi else "MARO Model 1"
    config_url = coordinator.local_api.base_url if coordinator.local_api else HOME_BASE_URL

    mac = str(coordinator.config_entry.data.get(CONF_LOCAL_MAC) or "").strip()
    # Attach MAC connection only on single-machine accounts so multi-machine devices never merge
    connections = {(CONNECTION_NETWORK_MAC, mac)} if (mac and not multi) else set()

    return DeviceInfo(
        identifiers={(DOMAIN, machine_id)},
        connections=connections,
        name=name,
        manufacturer=MANUFACTURER,
        model=MODEL,
        serial_number=machine_id,
        configuration_url=config_url,
        **({"sw_version": str(sw_version)} if sw_version else {}),
    )


def build_primary_device_info(coordinator: MaroDataUpdateCoordinator) -> DeviceInfo:
    """Attach entities to the sole machine (Hybrid/Local/1-machine Cloud), else Account hub."""
    machine_ids = effective_machine_ids(coordinator)
    if len(machine_ids) == 1:
        return build_machine_device_info(coordinator, machine_ids[0])

    if coordinator.local_enabled and not machine_ids:
        mac = str(coordinator.config_entry.data.get(CONF_LOCAL_MAC) or "").strip()
        connections = {(CONNECTION_NETWORK_MAC, mac)} if mac else set()
        return DeviceInfo(
            identifiers={(DOMAIN, f"local_{coordinator.config_entry.entry_id}")},
            connections=connections,
            name="MARO Model 1",
            manufacturer=MANUFACTURER,
            model=MODEL,
            configuration_url=coordinator.local_api.base_url if coordinator.local_api else None,
        )

    display = (coordinator.data.display_name if coordinator.data else "") or "Account"
    return DeviceInfo(
        identifiers={(DOMAIN, f"account_{coordinator.config_entry.entry_id}")},
        name=f"MARO Home ({display})",
        manufacturer=MANUFACTURER,
        model="MARO Home Cloud",
        configuration_url=HOME_BASE_URL,
    )


@callback
def async_when_heaters_reported(
    hub: MaroDataUpdateCoordinator, add_entities: Callable[[], None]
) -> None:
    """Add heater entities once, now or after an update to firmware 2.2.2+."""
    local = hub.local_coordinator
    added = False

    @callback
    def _check() -> None:
        nonlocal added
        if not added and local.data is not None and local.data.machine is not None:
            added = True
            add_entities()

    _check()
    if not added:
        hub.config_entry.async_on_unload(local.async_add_listener(_check))


class MaroBaseEntity(CoordinatorEntity[MaroDataUpdateCoordinator]):
    """Shared base entity for MARO Model 1 cloud/account entities."""

    _attr_has_entity_name = True

    @property
    def available(self) -> bool:
        return self.coordinator.cloud_available

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        unique_suffix: str,
    ) -> None:
        """Initialize base entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{unique_suffix}"
        self._attr_device_info = build_primary_device_info(coordinator)


class MaroLocalEntity(CoordinatorEntity[MaroLocalCoordinator]):
    """Base entity backed by the fast Firmware 2.2+ local REST API coordinator."""

    _attr_has_entity_name = True

    def __init__(
        self,
        hub: MaroDataUpdateCoordinator,
        unique_suffix: str,
    ) -> None:
        """Initialize local entity bound to the local coordinator."""
        if hub.local_coordinator is None:
            raise ValueError("Cannot initialize MaroLocalEntity without local_coordinator")
        super().__init__(hub.local_coordinator)
        self._hub = hub
        self._attr_unique_id = f"{hub.config_entry.entry_id}_local_{unique_suffix}"
        self._attr_device_info = build_primary_device_info(hub)

    @property
    def local_data(self) -> MaroLocalData | None:
        """Return latest local coordinator snapshot."""
        return self.coordinator.data


class MaroMachineEntity(CoordinatorEntity[MaroDataUpdateCoordinator]):
    """Base entity bound to a specific MARO Model 1 cloud machine ID."""

    _attr_has_entity_name = True

    @property
    def available(self) -> bool:
        return self.coordinator.cloud_available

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
