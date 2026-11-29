"""Config flow, Reauth flow, and Options flow for MARO Model 1."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import logging
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import voluptuous as vol

from .api import MaroApiClient, MaroApiError
from .auth import (
    DeviceCodeResponse,
    MaroAuthClient,
    MaroAuthDeniedError,
    MaroAuthDeviceExpiredError,
    MaroAuthError,
    TokenData,
    extract_account_claims,
)
from .const import (
    CONF_ACCOUNT_SUB,
    CONF_BACKFLUSH_THRESHOLD,
    CONF_DESCALE_THRESHOLD,
    CONF_DISPLAY_NAME,
    CONF_EMAIL,
    CONF_MACHINE_IDS,
    CONF_SCAN_INTERVAL,
    CONF_SMART_PLUG_POWER,
    CONF_SMART_PLUG_SWITCH,
    CONF_STATS_SCAN_INTERVAL,
    DEFAULT_BACKFLUSH_THRESHOLD,
    DEFAULT_DESCALE_THRESHOLD,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STATS_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class MaroModel1ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for MARO Model 1 using OAuth 2.0 Device Code Flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize flow state."""
        self._reauth_entry: ConfigEntry | None = None
        self._device_code: DeviceCodeResponse | None = None
        self._device_task: asyncio.Task[None] | None = None
        self._device_token: TokenData | None = None
        self._device_error: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MaroModel1OptionsFlow:
        """Return the options flow handler."""
        return MaroModel1OptionsFlow(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Start initial setup via OAuth 2.0 Device Code Flow."""
        return await self.async_step_device_auth()

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication when stored refresh tokens expire."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm starting Device Code re-authentication."""
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_device_auth()

    async def _async_poll_device_login(self) -> None:
        """Background task that polls Entra until the user finishes Device Code login."""
        assert self._device_code is not None
        session = async_get_clientsession(self.hass)
        auth_client = MaroAuthClient(session)
        try:
            self._device_token = await auth_client.async_poll_device_code(
                self._device_code.device_code,
                interval=self._device_code.interval,
                expires_in=self._device_code.expires_in,
            )
        except MaroAuthDeviceExpiredError as err:
            _LOGGER.warning("MARO Device Code login expired: %s", err)
            self._device_error = "device_code_expired"
        except MaroAuthDeniedError as err:
            _LOGGER.warning("MARO Device Code login denied: %s", err)
            self._device_error = "access_denied"
        except MaroAuthError as err:
            _LOGGER.warning("MARO Device Code login failed: %s", err)
            self._device_error = "invalid_auth"
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error during MARO Device Code login")
            self._device_error = "unknown"

    async def async_step_device_auth(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Display the verification URL & code while polling Entra in the background."""
        if self._device_code is None:
            session = async_get_clientsession(self.hass)
            auth_client = MaroAuthClient(session)
            try:
                self._device_code = await auth_client.async_request_device_code()
            except MaroAuthError as err:
                _LOGGER.warning("Failed to request MARO device code: %s", err)
                return self.async_abort(reason="cannot_connect")
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error requesting MARO device code")
                return self.async_abort(reason="unknown")

        if self._device_task is None:
            self._device_task = self.hass.async_create_task(
                self._async_poll_device_login(),
                name="maro_model_1_device_auth",
            )

        if not self._device_task.done():
            return self.async_show_progress(
                step_id="device_auth",
                progress_action="wait_for_device_auth",
                progress_task=self._device_task,
                description_placeholders={
                    "verification_uri": self._device_code.verification_uri,
                    "user_code": self._device_code.user_code,
                },
            )

        return self.async_show_progress_done(next_step_id="device_finish")

    async def async_step_device_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Complete setup or re-authentication once Device Code polling finishes."""
        self._device_task = None
        if self._device_error:
            return self.async_abort(reason=self._device_error)

        token_data = self._device_token
        if token_data is None:
            return self.async_abort(reason="invalid_auth")

        session = async_get_clientsession(self.hass)
        auth_client = MaroAuthClient(session, token_data=token_data)
        claims = extract_account_claims(token_data.id_token, token_data.access_token)

        api = MaroApiClient(session, auth_client)
        machine_ids = list(claims.machine_ids)
        try:
            stats = await api.async_get_stats()
            for item in stats:
                mid = str(item.get("machineId") or "").strip()
                if mid and mid not in machine_ids:
                    machine_ids.append(mid)
        except MaroApiError as err:
            _LOGGER.warning("Initial /api/v1/stats probe warning: %s", err)

        unique_id = claims.sub or claims.email or (
            machine_ids[0] if machine_ids else "maro_home"
        )
        entry_data = {
            **token_data.to_dict(),
            CONF_ACCOUNT_SUB: claims.sub,
            CONF_EMAIL: claims.email,
            CONF_DISPLAY_NAME: claims.display_name,
            CONF_MACHINE_IDS: machine_ids,
        }

        if self._reauth_entry is not None:
            self.hass.config_entries.async_update_entry(
                self._reauth_entry,
                data={**self._reauth_entry.data, **entry_data},
            )
            await self.hass.config_entries.async_reload(self._reauth_entry.entry_id)
            return self.async_abort(reason="reauth_successful")

        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        title_suffix = claims.display_name or claims.email or (
            machine_ids[0] if machine_ids else "Account"
        )
        return self.async_create_entry(
            title=f"MARO Model 1 ({title_suffix})",
            data=entry_data,
        )

    @callback
    def async_remove(self) -> None:
        """Cancel background Device Code polling if the user closes the flow."""
        if self._device_task is not None and not self._device_task.done():
            self._device_task.cancel()


class MaroModel1OptionsFlow(OptionsFlow):
    """Handle options for MARO Model 1 (polling, maintenance thresholds, smart plug)."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage MARO Model 1 options."""
        if user_input is not None:
            cleaned = dict(user_input)
            for opt_key in (CONF_SMART_PLUG_SWITCH, CONF_SMART_PLUG_POWER):
                if not cleaned.get(opt_key):
                    cleaned.pop(opt_key, None)
            return self.async_create_entry(title="", data=cleaned)

        opts = self._config_entry.options
        schema_dict: dict[Any, Any] = {
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=15,
                    max=600,
                    step=5,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_STATS_SCAN_INTERVAL,
                default=opts.get(CONF_STATS_SCAN_INTERVAL, DEFAULT_STATS_SCAN_INTERVAL),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=300,
                    max=7200,
                    step=60,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_BACKFLUSH_THRESHOLD,
                default=opts.get(CONF_BACKFLUSH_THRESHOLD, DEFAULT_BACKFLUSH_THRESHOLD),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=10,
                    max=500,
                    step=5,
                    unit_of_measurement="shots",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_DESCALE_THRESHOLD,
                default=opts.get(CONF_DESCALE_THRESHOLD, DEFAULT_DESCALE_THRESHOLD),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=50,
                    max=5000,
                    step=25,
                    unit_of_measurement="shots",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Optional(
                CONF_SMART_PLUG_SWITCH,
                description={"suggested_value": opts.get(CONF_SMART_PLUG_SWITCH)},
            ): EntitySelector(EntitySelectorConfig(domain=["switch", "input_boolean"])),
            vol.Optional(
                CONF_SMART_PLUG_POWER,
                description={"suggested_value": opts.get(CONF_SMART_PLUG_POWER)},
            ): EntitySelector(
                EntitySelectorConfig(domain="sensor", device_class="power")
            ),
        }

        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema_dict))
