"""Config flow, Reauth flow, and Options flow for MARO Model 1."""

from __future__ import annotations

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
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import MaroApiClient, MaroApiError
from .auth import (
    MaroAuthClient,
    MaroAuthError,
    MaroAuthInvalidCallbackError,
    MaroAuthStateMismatchError,
    PkceAuthRequest,
    create_pkce_auth_request,
    extract_account_claims,
    extract_code_from_callback,
)
from .const import (
    CONF_ACCOUNT_SUB,
    CONF_BACKFLUSH_THRESHOLD,
    CONF_CALLBACK_URL,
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
    """Handle a config flow for MARO Model 1 using OAuth 2.0 Authorization Code + PKCE."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize flow state."""
        self._pkce: PkceAuthRequest | None = None
        self._reauth_entry: ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MaroModel1OptionsFlow:
        """Return the options flow handler."""
        return MaroModel1OptionsFlow(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial PKCE OAuth step."""
        return await self._async_handle_oauth_step("user", user_input)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication when stored refresh tokens expire."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        self._pkce = None
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle re-authentication PKCE form submission."""
        return await self._async_handle_oauth_step("reauth_confirm", user_input)

    async def _async_handle_oauth_step(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """Shared PKCE login handler for initial setup and re-authentication."""
        errors: dict[str, str] = {}

        if self._pkce is None:
            self._pkce = create_pkce_auth_request()

        if user_input is not None:
            raw_callback = str(user_input.get(CONF_CALLBACK_URL, ""))
            try:
                code = extract_code_from_callback(raw_callback, expected_state=self._pkce.state)
                session = async_get_clientsession(self.hass)
                auth_client = MaroAuthClient(session)
                token_data = await auth_client.async_exchange_code(
                    code=code,
                    code_verifier=self._pkce.code_verifier,
                    redirect_uri=self._pkce.redirect_uri,
                )
                claims = extract_account_claims(token_data.id_token, token_data.access_token)

                # Verify API connectivity and discover machine IDs from /api/v1/stats if needed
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

                unique_id = claims.sub or claims.email or (machine_ids[0] if machine_ids else "maro_home")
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

            except MaroAuthStateMismatchError as err:
                _LOGGER.warning("MARO OAuth state mismatch: %s", err)
                errors["base"] = "state_mismatch"
            except MaroAuthInvalidCallbackError as err:
                _LOGGER.warning("Invalid MARO OAuth callback pasted: %s", err)
                errors["base"] = "invalid_callback"
            except MaroAuthError as err:
                _LOGGER.warning("MARO OAuth token exchange error: %s", err)
                errors["base"] = "invalid_auth"
                # Regenerate PKCE pair after a failed code redemption
                self._pkce = create_pkce_auth_request()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during MARO Model 1 config flow")
                errors["base"] = "unknown"

        schema = vol.Schema(
            {
                vol.Required(CONF_CALLBACK_URL): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.TEXT, multiline=True)
                )
            }
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "auth_url": self._pkce.authorize_url,
            },
        )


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
            # Clear optional entity selectors when left blank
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
