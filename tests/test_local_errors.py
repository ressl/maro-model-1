"""Failed local actions report the same translated error from entities and services."""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import pytest

from custom_components.maro_model_1.const import DOMAIN
from custom_components.maro_model_1.local_api import (
    MaroLocalApiError,
    MaroLocalBusyError,
    MaroLocalCertificateError,
    MaroLocalConnectionError,
    MaroLocalNotFoundError,
)

from .conftest import SAMPLE_LOCAL_HOST
from .test_services_and_ws import _setup_entry

SELECT = "select.maro_model_1_active_brew_profile"
OPTION = "MARO · MIX MIX — KARACHO (Expert)"

ACTIONS = {
    "preheat button": ("button", "press", {"entity_id": "button.maro_model_1_preheat"}),
    "sleep button": ("button", "press", {"entity_id": "button.maro_model_1_sleep"}),
    "power on": ("switch", "turn_on", {"entity_id": "switch.maro_model_1_power"}),
    "power off": ("switch", "turn_off", {"entity_id": "switch.maro_model_1_power"}),
    "preheat service": (DOMAIN, "preheat", {}),
    "sleep service": (DOMAIN, "sleep", {}),
}
PROFILES = {
    "profile select": ("select", "select_option", {"entity_id": SELECT, "option": OPTION}),
    "profile service": (DOMAIN, "select_profile", {"profile_id": OPTION}),
}
ERRORS = [
    (MaroLocalBusyError("brewing", status=409), "machine_busy", {"status": "idle"}),
    (MaroLocalConnectionError("down"), "machine_offline", None),
    (MaroLocalCertificateError("changed"), "machine_offline", None),
    (MaroLocalApiError("broken", status=500), "local_communication_error", {"host": SAMPLE_LOCAL_HOST}),
]


@pytest.mark.parametrize(("error", "key", "placeholders"), ERRORS, ids=lambda v: type(v).__name__)
@pytest.mark.parametrize("name", [*ACTIONS, *PROFILES])
async def test_local_errors_are_translated(
    hass, mock_maro_local_api, name, error, key, placeholders
) -> None:
    """Every local control names the reason: busy, offline or an unexpected answer."""
    await _setup_entry(hass, None, mock_maro_local_api, mode="local")
    domain, service, data = (ACTIONS | PROFILES)[name]
    mock_maro_local_api.async_send_action.side_effect = error
    mock_maro_local_api.async_select_profile = AsyncMock(side_effect=error)
    with pytest.raises(HomeAssistantError) as caught:
        await hass.services.async_call(domain, service, data, blocking=True)
    assert not isinstance(caught.value, ServiceValidationError)
    assert caught.value.translation_domain == DOMAIN
    assert caught.value.translation_key == key
    assert caught.value.translation_placeholders == placeholders
    assert caught.value.__cause__ is error


@pytest.mark.parametrize("name", PROFILES)
async def test_missing_profile_refreshes_the_list(hass, mock_maro_local_api, name) -> None:
    """A profile deleted on the machine is reported, and the outdated list is read again."""
    await _setup_entry(hass, None, mock_maro_local_api, mode="local")
    domain, service, data = PROFILES[name]
    mock_maro_local_api.async_select_profile = AsyncMock(
        side_effect=MaroLocalNotFoundError("gone", status=404)
    )
    reads = mock_maro_local_api.async_get_profiles.await_count
    with pytest.raises(ServiceValidationError) as caught:
        await hass.services.async_call(domain, service, data, blocking=True)
    assert caught.value.translation_key == "profile_not_found"
    assert mock_maro_local_api.async_get_profiles.await_count > reads
