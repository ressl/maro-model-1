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
    BooleanSelector,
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
    MaroAuthInvalidCredentialsError,
    MaroAuthStateMismatchError,
    PkceAuthRequest,
    TokenData,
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
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_MACHINE_IDS,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_SMART_PLUG_POWER,
    CONF_SMART_PLUG_SWITCH,
    CONF_STATS_SCAN_INTERVAL,
    DEFAULT_BACKFLUSH_THRESHOLD,
    DEFAULT_DESCALE_THRESHOLD,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STATS_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
    MIN_STATS_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


class MaroModel1ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config & reauth flows (Email+Password auto-renew or Manual Browser PKCE)."""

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
        """Choose between passwordless Browser PKCE (no password stored) and Email+Password."""
        return self.async_show_menu(
            step_id="user",
            menu_options=["pkce", "credentials"],
        )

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
        """Choose re-authentication method (Browser PKCE without password, or Email+Password)."""
        return self.async_show_menu(
            step_id="reauth_confirm",
            menu_options=["pkce", "credentials"],
        )

    async def async_step_credentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in with MARO Home email & password (auto-renews past 24h Entra SPA cap)."""
        errors: dict[str, str] = {}
        error_detail = ""
        default_email = (
            str(self._reauth_entry.data.get(CONF_EMAIL, ""))
            if self._reauth_entry is not None
            else ""
        )

        if user_input is not None:
            email = str(user_input.get(CONF_EMAIL, "")).strip()
            password = str(user_input.get(CONF_PASSWORD, ""))
            default_email = email
            session = async_get_clientsession(self.hass)
            auth_client = MaroAuthClient(session)
            try:
                token_data = await auth_client.async_login_with_credentials(email, password)
                return await self._async_finalize_login(
                    auth_client=auth_client,
                    token_data=token_data,
                    extra_data={CONF_EMAIL: email, CONF_PASSWORD: password},
                )
            except MaroAuthInvalidCredentialsError as err:
                _LOGGER.warning("MARO credential login rejected: %s", err)
                errors["base"] = "invalid_credentials"
                error_detail = str(err)[:220]
            except MaroAuthError as err:
                _LOGGER.warning("MARO credential login error: %s", err)
                errors["base"] = "invalid_auth"
                error_detail = str(err)[:220]
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during MARO credential login")
                errors["base"] = "unknown"
                error_detail = str(err)[:220]

        schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL, default=default_email): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.EMAIL)
                ),
                vol.Required(CONF_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(
            step_id="credentials",
            data_schema=schema,
            errors=errors,
            description_placeholders={"error_detail": error_detail},
        )

    async def async_step_pkce(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Fallback manual browser OAuth 2.0 PKCE login (for MFA / social logins)."""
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
                return await self._async_finalize_login(
                    auth_client=auth_client,
                    token_data=token_data,
                    clear_password=True,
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
                self._pkce = create_pkce_auth_request()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during MARO PKCE config flow")
                errors["base"] = "unknown"

        schema = vol.Schema(
            {
                vol.Required(CONF_CALLBACK_URL): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.TEXT, multiline=True)
                )
            }
        )
        return self.async_show_form(
            step_id="pkce",
            data_schema=schema,
            errors=errors,
            description_placeholders={"auth_url": self._pkce.authorize_url},
        )

    async def _async_finalize_login(
        self,
        *,
        auth_client: MaroAuthClient,
        token_data: TokenData,
        extra_data: dict[str, Any] | None = None,
        clear_password: bool = False,
    ) -> ConfigFlowResult:
        """Discover machine IDs and create or update the MARO config entry."""
        session = async_get_clientsession(self.hass)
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
        entry_data: dict[str, Any] = {
            **token_data.to_dict(),
            CONF_ACCOUNT_SUB: claims.sub,
            CONF_EMAIL: claims.email,
            CONF_DISPLAY_NAME: claims.display_name,
            CONF_MACHINE_IDS: machine_ids,
        }
        if extra_data:
            entry_data.update({k: v for k, v in extra_data.items() if v})

        if self._reauth_entry is not None:
            merged = {**self._reauth_entry.data, **entry_data}
            if clear_password:
                merged.pop(CONF_PASSWORD, None)
            self.hass.config_entries.async_update_entry(
                self._reauth_entry,
                data=merged,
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
        current_scan = max(
            MIN_SCAN_INTERVAL,
            int(opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
        )
        current_stats_scan = max(
            MIN_STATS_SCAN_INTERVAL,
            int(opts.get(CONF_STATS_SCAN_INTERVAL, DEFAULT_STATS_SCAN_INTERVAL)),
        )
        schema_dict: dict[Any, Any] = {
            vol.Required(
                CONF_ENABLE_WRITE_ACTIONS,
                default=bool(opts.get(CONF_ENABLE_WRITE_ACTIONS, False)),
            ): BooleanSelector(),
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=current_scan,
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCAN_INTERVAL,
                    max=3600,
                    step=30,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            ),
            vol.Required(
                CONF_STATS_SCAN_INTERVAL,
                default=current_stats_scan,
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_STATS_SCAN_INTERVAL,
                    max=86400,
                    step=300,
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
