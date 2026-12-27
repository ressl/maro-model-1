"""Exercise current HA Core directly when the pytest plugin still pins an older release."""

import asyncio
from importlib import import_module
from importlib.metadata import version
from tempfile import TemporaryDirectory
from types import MappingProxyType
from unittest.mock import AsyncMock, MagicMock

from homeassistant.config_entries import ConfigEntries, ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.maro_model_1 import PLATFORMS
from custom_components.maro_model_1.const import CONF_LOCAL_VERIFY_SSL, DOMAIN
from custom_components.maro_model_1.coordinator import MaroLocalCoordinator
from custom_components.maro_model_1.local_api import (
    LocalProfile,
    LocalProfilesResponse,
    MaroLocalApiClient,
    MaroLocalApiError,
)
from custom_components.maro_model_1.select import LocalProfileBrowser


async def check(config_dir: str) -> None:
    """Run the local coordinator with a real config entry and a simulated local API."""
    hass = HomeAssistant(config_dir)
    hass.config_entries = ConfigEntries(hass, {})
    await ir.async_load(hass, load_empty=True)
    entry = ConfigEntry(
        version=1,
        minor_version=1,
        domain=DOMAIN,
        title="Test MARO",
        data={CONF_LOCAL_VERIFY_SSL: True},
        options={},
        source="user",
        state=ConfigEntryState.SETUP_IN_PROGRESS,
        unique_id="test-maro",
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )
    api = MagicMock(spec=MaroLocalApiClient)
    api.host = "machine.invalid"
    api.versioned = False
    api.info = {}
    api.update_state = None
    api.machine = None
    api.async_get_status = AsyncMock(side_effect=["sleeping", "brewing", "new_phase", "idle"])
    api.async_get_profiles = AsyncMock(
        side_effect=[
            MaroLocalApiError("Test failure", status=500),
            LocalProfilesResponse(
                "1/2/3",
                [
                    LocalProfile("1/2/3", "Espresso", "Blend", "Test", "expert"),
                    LocalProfile("1/4/5", "Lungo", "Blend", "Test", "expert"),
                ],
            ),
            LocalProfilesResponse(None, []),
        ]
    )
    coord = MaroLocalCoordinator(hass, entry, api)
    await coord.async_config_entry_first_refresh()
    assert coord.data.status == "sleeping" and not coord.data.profiles_available
    api.versioned = True
    await coord.async_refresh_all()
    assert coord.data.status == "brewing" and coord.data.profiles_available
    assert len(LocalProfileBrowser().coffees(coord.data)) == 2
    await coord.async_refresh()
    assert coord.data.status == "unknown" and coord.data.session_brew_count == 0
    await coord.async_refresh()
    assert coord.data.status == "idle" and coord.data.session_brew_count == 0
    assert coord.last_update_success
    api.async_send_action.assert_not_called()
    for _ in range(3):
        coord.live._record_failure("http_403")
    registry = ir.async_get(hass)
    assert registry.async_get_issue(DOMAIN, coord.live._issue_id)
    coord.live.status_received()
    assert not registry.async_get_issue(DOMAIN, coord.live._issue_id)
    coord.live.stop()
    await hass.async_block_till_done()


if __name__ == "__main__":
    print("Home Assistant", version("homeassistant"))
    for name in (*PLATFORMS, "config_flow", "repairs", "diagnostics"):
        import_module(f"custom_components.{DOMAIN}.{name}")
    with TemporaryDirectory() as directory:
        asyncio.run(check(directory))
    print("Platform imports, profiles, state transitions and repairs passed.")
