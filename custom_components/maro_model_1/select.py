"""Select platform for MARO Model 1 (flat & cascading local brew profiles + cloud shot picker)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .const import DOMAIN
from .coordinator import MaroDataUpdateCoordinator, MaroLocalData
from .entity import MaroBaseEntity, MaroLocalEntity
from .local_api import (
    LocalProfile,
    MaroLocalApiError,
    MaroLocalBusyError,
    MaroLocalConnectionError,
    MaroLocalNotFoundError,
)

PARALLEL_UPDATES = 1


def _format_shot_option(shot: dict[str, Any]) -> str:
    shot_id = str(shot.get("shotId") or "")
    roaster = (shot.get("roaster") or {}).get("name", "") if isinstance(shot.get("roaster"), dict) else ""
    coffee = (shot.get("coffee") or {}).get("name", "") if isinstance(shot.get("coffee"), dict) else ""
    date_str = str(shot.get("date") or "")
    label = f"{roaster} {coffee}".strip() or "Shot"
    return f"{shot_id} | {label} ({date_str})" if date_str else f"{shot_id} | {label}"


def _profile_name_map(profiles: list[LocalProfile]) -> dict[str, LocalProfile]:
    """Build collision-free profile labels within a single (roaster, coffee) group."""
    name_counts: dict[str, int] = {}
    for prof in profiles:
        key = prof.name or prof.id
        name_counts[key] = name_counts.get(key, 0) + 1

    base_labels: list[tuple[str, LocalProfile]] = []
    full_counts: dict[str, int] = {}
    for prof in profiles:
        base = prof.name or prof.id
        lbl = f"{base} ({prof.mode.capitalize()})" if name_counts[base] > 1 and prof.mode else base
        full_counts[lbl] = full_counts.get(lbl, 0) + 1
        base_labels.append((lbl, prof))

    mapping: dict[str, LocalProfile] = {}
    for lbl, prof in base_labels:
        if full_counts[lbl] > 1:
            lbl = f"{lbl} [{prof.id}]"
        mapping[lbl] = prof
    return mapping


class LocalProfileBrowser:
    """Shared browse state coordinating the cascading Roaster -> Coffee -> Brew Profile selects.

    Selecting a roaster or coffee only filters locally without sending an API request.
    When the machine's active profile changes externally (e.g. via touchscreen or service),
    any local browse filter automatically resets to stay in sync with the machine.
    """

    def __init__(self) -> None:
        self._browsed_roaster: str | None = None
        self._browsed_coffee: str | None = None
        self._last_active_id: str | None = None
        self._listeners: list[Callable[[], None]] = []

    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        """Register a listener notified when the local browse filter changes."""
        self._listeners.append(cb)

        def _remove() -> None:
            if cb in self._listeners:
                self._listeners.remove(cb)

        return _remove

    def _notify(self) -> None:
        for cb in list(self._listeners):
            cb()

    def sync_active(self, data: MaroLocalData | None) -> None:
        """Reset local browse overrides whenever the machine's active profile changes."""
        active_id = data.active_profile_id if data else None
        if active_id != self._last_active_id:
            self._last_active_id = active_id
            self._browsed_roaster = None
            self._browsed_coffee = None

    def roasters(self, data: MaroLocalData | None) -> list[str]:
        """Return ordered unique roaster names present in the local diary."""
        if not data or not data.profiles:
            return []
        return list(dict.fromkeys(p.roaster or "—" for p in data.profiles))

    def current_roaster(self, data: MaroLocalData | None) -> str | None:
        """Return the currently selected (or active) roaster."""
        self.sync_active(data)
        options = self.roasters(data)
        if not options:
            return None
        if self._browsed_roaster in options:
            return self._browsed_roaster
        if data and data.active_profile:
            active_roaster = data.active_profile.roaster or "—"
            if active_roaster in options:
                return active_roaster
        return options[0]

    def coffees(self, data: MaroLocalData | None) -> list[str]:
        """Return ordered unique coffees for the current roaster."""
        if not data or not data.profiles:
            return []
        roaster = self.current_roaster(data)
        if roaster is None:
            return []
        return list(
            dict.fromkeys(
                p.coffee or "—" for p in data.profiles if (p.roaster or "—") == roaster
            )
        )

    def current_coffee(self, data: MaroLocalData | None) -> str | None:
        """Return the currently selected (or active) coffee for the current roaster."""
        self.sync_active(data)
        options = self.coffees(data)
        if not options:
            return None
        if self._browsed_coffee in options:
            return self._browsed_coffee
        if data and data.active_profile:
            active_roaster = data.active_profile.roaster or "—"
            active_coffee = data.active_profile.coffee or "—"
            if active_roaster == self.current_roaster(data) and active_coffee in options:
                return active_coffee
        return options[0]

    def profiles_for_selection(self, data: MaroLocalData | None) -> dict[str, LocalProfile]:
        """Return collision-free profile labels -> LocalProfile for current roaster + coffee."""
        if not data or not data.profiles:
            return {}
        roaster = self.current_roaster(data)
        coffee = self.current_coffee(data)
        if roaster is None or coffee is None:
            return {}
        matching = [
            p
            for p in data.profiles
            if (p.roaster or "—") == roaster and (p.coffee or "—") == coffee
        ]
        return _profile_name_map(matching)

    def current_profile_label(self, data: MaroLocalData | None) -> str | None:
        """Return the active profile's label if it belongs to the currently browsed coffee."""
        self.sync_active(data)
        if not data or not data.active_profile_id:
            return None
        for label, prof in self.profiles_for_selection(data).items():
            if prof.id == data.active_profile_id:
                return label
        return None

    def select_roaster(self, roaster: str, data: MaroLocalData | None) -> None:
        """Locally filter by roaster (no machine API call)."""
        self.sync_active(data)
        self._browsed_roaster = roaster
        self._browsed_coffee = None
        self._notify()

    def select_coffee(self, coffee: str, data: MaroLocalData | None) -> None:
        """Locally filter by coffee under the current roaster (no machine API call)."""
        self.sync_active(data)
        self._browsed_roaster = self.current_roaster(data)
        self._browsed_coffee = coffee
        self._notify()

    def clear_browse(self, active_id: str | None) -> None:
        """Clear browse overrides after activating a profile on the machine."""
        self._last_active_id = active_id
        self._browsed_roaster = None
        self._browsed_coffee = None
        self._notify()


async def _async_apply_local_profile(
    entity: MaroLocalEntity,
    profile_id: str,
) -> None:
    """Apply a brew profile via POST /api/profiles with translated HA errors & 404 refresh."""
    try:
        await entity.coordinator.async_select_profile(profile_id)
    except ValueError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_profile",
            translation_placeholders={"option": profile_id},
        ) from err
    except MaroLocalBusyError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="machine_busy",
            translation_placeholders={
                "status": entity.local_data.status if entity.local_data else "busy"
            },
        ) from err
    except MaroLocalNotFoundError as err:
        await entity.coordinator.async_refresh_all()
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="profile_not_found",
            translation_placeholders={"profile_id": profile_id},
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
            translation_placeholders={"host": entity.coordinator.local_api.host},
        ) from err


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 select entities (flat + cascading local profiles & cloud shot picker)."""
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = []

    if coordinator.local_enabled:
        browser = LocalProfileBrowser()
        entities.extend(
            [
                MaroActiveBrewProfileSelect(coordinator, browser),
                MaroProfileRoasterSelect(coordinator, browser),
                MaroProfileCoffeeSelect(coordinator, browser),
                MaroProfileNameSelect(coordinator, browser),
            ]
        )

    if coordinator.cloud_configured:
        entities.append(MaroInspectedShotSelect(coordinator))

    if entities:
        async_add_entities(entities)


class _MaroLocalProfileSelectBase(MaroLocalEntity, SelectEntity):
    """Base for local profile select entities tied to the shared LocalProfileBrowser."""

    def __init__(
        self,
        hub: MaroDataUpdateCoordinator,
        unique_suffix: str,
        browser: LocalProfileBrowser,
    ) -> None:
        super().__init__(hub, unique_suffix)
        self._browser = browser

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._browser.add_listener(self._handle_browser_update))

    @callback
    def _handle_browser_update(self) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.local_data is not None
            and not self.local_data.is_offline
            and bool(self.local_data.profiles)
        )


class MaroActiveBrewProfileSelect(_MaroLocalProfileSelectBase):
    """Select the active diary brew profile (flat list) via local POST /api/profiles."""

    _attr_translation_key = "active_brew_profile"
    _unrecorded_attributes = frozenset({"profiles"})

    def __init__(
        self, hub: MaroDataUpdateCoordinator, browser: LocalProfileBrowser
    ) -> None:
        super().__init__(hub, "select_active_brew_profile", browser)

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
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="profiles_unavailable",
            )
        lmap = self.local_data.profiles_response.label_map()
        profile = lmap.get(option)
        if profile is None:
            for candidate in self.local_data.profiles:
                if candidate.id == option.strip():
                    profile = candidate
                    break
        if profile is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_profile",
                translation_placeholders={"option": option},
            )

        await _async_apply_local_profile(self, profile.id)
        self._browser.clear_browse(profile.id)


class MaroProfileRoasterSelect(_MaroLocalProfileSelectBase):
    """Step 1 of cascading profile browser: filter brew profiles by roaster."""

    _attr_translation_key = "profile_roaster"

    def __init__(
        self, hub: MaroDataUpdateCoordinator, browser: LocalProfileBrowser
    ) -> None:
        super().__init__(hub, "select_profile_roaster", browser)

    @property
    def options(self) -> list[str]:
        return self._browser.roasters(self.local_data)

    @property
    def current_option(self) -> str | None:
        return self._browser.current_roaster(self.local_data)

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_profile",
                translation_placeholders={"option": option},
            )
        self._browser.select_roaster(option, self.local_data)


class MaroProfileCoffeeSelect(_MaroLocalProfileSelectBase):
    """Step 2 of cascading profile browser: filter brew profiles by coffee."""

    _attr_translation_key = "profile_coffee"

    def __init__(
        self, hub: MaroDataUpdateCoordinator, browser: LocalProfileBrowser
    ) -> None:
        super().__init__(hub, "select_profile_coffee", browser)

    @property
    def options(self) -> list[str]:
        return self._browser.coffees(self.local_data)

    @property
    def current_option(self) -> str | None:
        return self._browser.current_coffee(self.local_data)

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_profile",
                translation_placeholders={"option": option},
            )
        self._browser.select_coffee(option, self.local_data)


class MaroProfileNameSelect(_MaroLocalProfileSelectBase):
    """Step 3 of cascading profile browser: activate a brew profile for the selected coffee."""

    _attr_translation_key = "profile_name"

    def __init__(
        self, hub: MaroDataUpdateCoordinator, browser: LocalProfileBrowser
    ) -> None:
        super().__init__(hub, "select_profile_name", browser)

    @property
    def options(self) -> list[str]:
        return list(self._browser.profiles_for_selection(self.local_data).keys())

    @property
    def current_option(self) -> str | None:
        return self._browser.current_profile_label(self.local_data)

    async def async_select_option(self, option: str) -> None:
        if self.local_data is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="profiles_unavailable",
            )
        mapping = self._browser.profiles_for_selection(self.local_data)
        profile = mapping.get(option)
        if profile is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_profile",
                translation_placeholders={"option": option},
            )

        await _async_apply_local_profile(self, profile.id)
        self._browser.clear_browse(profile.id)


class MaroInspectedShotSelect(MaroBaseEntity, SelectEntity):
    """Select one of the recent MARO cloud shots to inspect in the dashboard or automations."""

    _attr_translation_key = "inspected_shot"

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
        return opts if opts else ["None"]

    @property
    def current_option(self) -> str | None:
        omap = self._option_map()
        if not omap:
            return "None"
        selected = self.coordinator.selected_shot_id
        for label, sid in omap.items():
            if sid == selected:
                return label
        return next(iter(omap.keys()))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"selected_shot_id": self.coordinator.selected_shot_id}

    async def async_select_option(self, option: str) -> None:
        omap = self._option_map()
        shot_id = omap.get(option)
        if not shot_id:
            return
        self.coordinator.set_selected_shot_id(shot_id)
