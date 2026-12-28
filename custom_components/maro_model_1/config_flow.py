"""Config flow, DHCP discovery, TOFU TLS pinning, Reconfigure, Reauth, and Options flow."""

from __future__ import annotations

from collections.abc import Mapping
import ipaddress
import logging
from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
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

try:
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
except ImportError:  # pragma: no cover - Home Assistant 2024.12 compatibility
    from homeassistant.components.dhcp import DhcpServiceInfo  # type: ignore[no-redef]

try:
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
except ImportError:  # pragma: no cover - Home Assistant 2024.12 compatibility
    from homeassistant.components.zeroconf import ZeroconfServiceInfo  # type: ignore[no-redef]

from .api import MaroApiClient, MaroApiError
from .auth import (
    MaroAuthClient,
    MaroAuthError,
    MaroAuthInvalidCallbackError,
    MaroAuthInvalidCredentialsError,
    MaroAuthOtpRequiredError,
    MaroAuthStateMismatchError,
    PendingOtpChallenge,
    PkceAuthRequest,
    TokenData,
    create_pkce_auth_request,
    extract_account_claims,
    extract_code_from_callback,
)
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_SUB,
    CONF_ADD_CLOUD,
    CONF_AUTH_METHOD,
    CONF_BACKFLUSH_THRESHOLD,
    CONF_CALLBACK_URL,
    CONF_CLOUD_PAUSED,
    CONF_DESCALE_THRESHOLD,
    CONF_DISPLAY_NAME,
    CONF_EMAIL,
    CONF_ENABLE_WRITE_ACTIONS,
    CONF_EXPIRES_AT,
    CONF_ID_TOKEN,
    CONF_LOCAL_ADAPTIVE_POLLING,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    CONF_LOCAL_MAC,
    CONF_LOCAL_SCAN_INTERVAL,
    CONF_LOCAL_VERIFY_SSL,
    CONF_MACHINE_IDS,
    CONF_OTP_CODE,
    CONF_PASSWORD,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_SESSION_COOKIES,
    CONF_SMART_PLUG_POWER,
    CONF_SMART_PLUG_SWITCH,
    CONF_STATS_SCAN_INTERVAL,
    DEFAULT_BACKFLUSH_THRESHOLD,
    DEFAULT_DESCALE_THRESHOLD,
    DEFAULT_LOCAL_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STATS_SCAN_INTERVAL,
    DOMAIN,
    MAX_LOCAL_SCAN_INTERVAL,
    MIN_LOCAL_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    MIN_STATS_SCAN_INTERVAL,
)
from .coordinator import clear_auth_failure, get_auth_failure
from .local_api import (
    MaroLocalApiClient,
    MaroLocalApiError,
    MaroLocalAuthError,
    MaroLocalCertificateError,
    MaroLocalConnectionError,
    normalize_local_host,
)
from .tls import (
    CertificateInfo,
    MaroCertificateError,
    async_fetch_server_certificate,
    create_ssl_context,
    is_known_certificate,
    parse_certificate_info,
    validate_certificate,
)

_LOGGER = logging.getLogger(__name__)

_CLOUD_DATA_KEYS = (
    CONF_CLOUD_PAUSED,
    CONF_ACCESS_TOKEN,
    CONF_REFRESH_TOKEN,
    CONF_ID_TOKEN,
    CONF_EXPIRES_AT,
    CONF_AUTH_METHOD,
    CONF_ACCOUNT_SUB,
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_SESSION_COOKIES,
    CONF_DISPLAY_NAME,
    CONF_MACHINE_IDS,
)

_LOCAL_DATA_KEYS = (
    CONF_LOCAL_HOST,
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_VERIFY_SSL,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_MAC,
)


def _entry_has_local(data: Mapping[str, Any]) -> bool:
    return bool(
        str(data.get(CONF_LOCAL_HOST) or "").strip()
        and str(data.get(CONF_LOCAL_API_TOKEN) or "").strip()
    )


def _entry_has_cloud(data: Mapping[str, Any]) -> bool:
    return bool(data.get(CONF_ACCESS_TOKEN) or data.get(CONF_REFRESH_TOKEN))


def _host_without_port(host: str) -> str:
    cleaned = host.strip().lower()
    if cleaned.startswith("["):
        return cleaned.split("]", 1)[0].lstrip("[")
    return cleaned.split(":", 1)[0]


def _is_ipv4_literal(host_part: str) -> bool:
    """Return True if host_part is a valid IPv4 literal (not a DNS hostname or IPv6)."""
    try:
        return isinstance(ipaddress.ip_address(host_part), ipaddress.IPv4Address)
    except ValueError:
        return False


def _discovery_host(raw: str) -> str:
    return _host_without_port(raw).rstrip(".").removesuffix(".local")


def _replace_host_preserving_port(current_host: str, new_ip: str) -> str:
    """Replace the host portion of `host[:port]` or `[ipv6][:port]` while keeping any custom port."""
    cleaned = current_host.strip()
    port_suffix = ""
    if cleaned.startswith("["):
        rest = cleaned.split("]", 1)[1] if "]" in cleaned else ""
        if rest.startswith(":"):
            port_suffix = rest
    elif cleaned.count(":") == 1:
        port_suffix = f":{cleaned.rsplit(':', 1)[1]}"
    formatted_ip = f"[{new_ip}]" if ":" in new_ip else new_ip
    return f"{formatted_ip}{port_suffix}"


class MaroModel1ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config, DHCP discovery, TOFU TLS pinning, reconfigure & reauth flows."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize flow state."""
        self._pkce: PkceAuthRequest | None = None
        self._reauth_entry: ConfigEntry | None = None
        self._reauth_failure: dict[str, Any] | None = None
        self._reconfigure_entry: ConfigEntry | None = None
        self._pending_local_data: dict[str, Any] | None = None
        self._pending_tofu: dict[str, Any] | None = None
        self._pending_otp: PendingOtpChallenge | None = None
        self._pending_otp_client: MaroAuthClient | None = None
        self._discovered_host: str | None = None
        self._discovered_hostname: str | None = None
        self._discovered_mac: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> MaroModel1OptionsFlow:
        """Return the options flow handler."""
        return MaroModel1OptionsFlow()

    def is_matching(self, other_flow: MaroModel1ConfigFlow) -> bool:
        """Merge concurrent DHCP and mDNS announcements for the same machine."""
        return bool(self._discovered_host and self._discovered_host == other_flow._discovered_host)

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Offer a local setup form without moving an existing entry or sending a token."""
        service = "_maro._tcp.local."
        name = discovery_info.name.removesuffix("." + service)
        if (
            discovery_info.type != service
            or discovery_info.properties.get("model") != "mm1"
            or discovery_info.port != 443
            or not name
            or name == discovery_info.name
        ):
            return self.async_abort(reason="unsupported_device")
        host = _replace_host_preserving_port("", discovery_info.host)
        candidates = {str(addr) for addr in discovery_info.ip_addresses}
        candidates.update({discovery_info.host, _discovery_host(discovery_info.hostname)})
        for entry in self._async_current_entries():
            configured = entry.data.get(CONF_LOCAL_HOST)
            if configured and _discovery_host(configured) in candidates:
                return self.async_abort(reason="already_configured")
        self._discovered_host = host
        self._discovered_hostname = name
        if self.hass.config_entries.flow.async_has_matching_flow(self):
            return self.async_abort(reason="already_in_progress")
        await self.async_set_unique_id(f"mdns_{name.lower()}")
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": name}
        return await self.async_step_local()

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle automatic LAN discovery of a MARO Model 1 via DHCP (`mm1-*`)."""
        ip = discovery_info.ip.strip()
        hostname = (discovery_info.hostname or "").strip()
        mac = format_mac(discovery_info.macaddress)

        # 1. Match existing Hybrid or Local entries by saved MAC address (handles IP changes)
        for existing in self._async_current_entries():
            existing_mac = str(existing.data.get(CONF_LOCAL_MAC) or "").strip()
            if existing_mac and format_mac(existing_mac) == mac:
                current_host = str(existing.data.get(CONF_LOCAL_HOST) or "").strip()
                current_part = _host_without_port(current_host) if current_host else ""
                # Only rewrite host when stored as an IPv4 literal (preserve DNS hostnames & IPv6)
                if current_part and _is_ipv4_literal(current_part) and current_part != ip.lower():
                    new_host = _replace_host_preserving_port(current_host, ip)
                    return self.async_update_reload_and_abort(
                        existing,
                        data={**existing.data, CONF_LOCAL_HOST: new_host},
                        reason="already_configured",
                    )
                return self.async_abort(reason="already_configured")

        # 2. Match existing manual/hybrid entries by IP or hostname (with or without .local) and link their MAC
        candidate_hosts = {_discovery_host(h) for h in (ip, hostname) if h}
        for existing in self._async_current_entries():
            configured = str(existing.data.get(CONF_LOCAL_HOST) or "").strip()
            if configured and _discovery_host(configured) in candidate_hosts:
                if not existing.data.get(CONF_LOCAL_MAC):
                    self.hass.config_entries.async_update_entry(
                        existing,
                        data={**existing.data, CONF_LOCAL_MAC: mac},
                    )
                    self.hass.config_entries.async_schedule_reload(existing.entry_id)
                return self.async_abort(reason="already_configured")

        await self.async_set_unique_id(mac)
        # A legacy unique_id alone is not proof of a current MAC binding.
        self._abort_if_unique_id_configured()

        self._discovered_host = ip
        if self.hass.config_entries.flow.async_has_matching_flow(self):
            return self.async_abort(reason="already_in_progress")
        self._discovered_hostname = hostname or None
        self._discovered_mac = mac
        self.context["title_placeholders"] = {"name": hostname or ip}
        return await self.async_step_local()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose setup mode: Local API (Firmware 2.2+, recommended) or Cloud-only."""
        return self.async_show_menu(
            step_id="user",
            menu_options=["local", "pkce", "credentials"],
        )

    async def async_step_cloud_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose MARO Home Cloud login method (PKCE or Email+Password)."""
        return self.async_show_menu(
            step_id="cloud_menu",
            menu_options=["pkce", "credentials"],
        )

    async def async_step_local(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure MARO Model 1 Local REST API (Firmware 2.2+, TLS 1.3 pinned + Bearer Token)."""
        errors: dict[str, str] = {}
        error_detail = ""
        target_entry = self._reconfigure_entry or self._reauth_entry
        if (
            user_input is None
            and self._reauth_failure is not None
            and self._reauth_failure.get("source") == "local"
        ):
            error_detail = str(self._reauth_failure.get("reason") or "")
        is_existing = target_entry is not None
        has_existing_token = bool(
            target_entry is not None and _entry_has_local(target_entry.data)
        )

        default_host = (
            self._discovered_host
            or (str(target_entry.data.get(CONF_LOCAL_HOST, "")) if target_entry else "")
        )

        if user_input is not None:
            raw_host = str(user_input.get(CONF_LOCAL_HOST, "")).strip()
            entered_token = str(user_input.get(CONF_LOCAL_API_TOKEN, "")).strip()
            api_token = entered_token or (
                str(target_entry.data.get(CONF_LOCAL_API_TOKEN, "")).strip()
                if has_existing_token and target_entry is not None
                else ""
            )
            add_cloud = bool(user_input.get(CONF_ADD_CLOUD, False))
            default_host = raw_host

            try:
                normalized_host = normalize_local_host(raw_host)
            except ValueError as err:
                errors["base"] = "invalid_host"
                error_detail = str(err)
            else:
                if not api_token:
                    errors["base"] = "invalid_token"
                    error_detail = "API token must not be empty."
                else:
                    try:
                        cert_pem = await async_fetch_server_certificate(normalized_host)
                    except (OSError, TimeoutError) as err:
                        _LOGGER.warning(
                            "MARO local API unreachable during TLS inspection (%s): %s",
                            normalized_host,
                            err,
                        )
                        errors["base"] = "cannot_connect"
                        error_detail = str(err)[:220]
                    except MaroCertificateError as err:
                        _LOGGER.warning(
                            "MARO local API certificate inspection failed (%s): %s",
                            normalized_host,
                            err,
                        )
                        errors["base"] = "invalid_certificate"
                        error_detail = str(err)[:220]
                    else:
                        existing_pin = (
                            str(target_entry.data.get(CONF_LOCAL_CERTIFICATE) or "").strip()
                            if target_entry is not None
                            else ""
                        )
                        try:
                            cert_info = parse_certificate_info(cert_pem)
                            validate_certificate(cert_info)
                        except MaroCertificateError as err:
                            errors["base"] = "invalid_certificate"
                            error_detail = str(err)[:220]
                        else:
                            pin_changed = False
                            old_fingerprint = ""
                            if existing_pin:
                                try:
                                    old_info = parse_certificate_info(existing_pin)
                                    old_fingerprint = old_info.fingerprint
                                    pin_changed = old_info.fingerprint != cert_info.fingerprint
                                except MaroCertificateError:
                                    pin_changed = True

                            if pin_changed:
                                self._pending_tofu = {
                                    "host": normalized_host,
                                    "api_token": api_token,
                                    "cert_pem": cert_pem,
                                    "add_cloud": add_cloud,
                                    "cert_info": cert_info,
                                    "old_fingerprint": old_fingerprint,
                                }
                                return await self.async_step_certificate_changed()

                            if is_known_certificate(cert_pem) or (existing_pin and not pin_changed):
                                result, err_key, err_msg = await self._async_verify_and_save_local(
                                    host=normalized_host,
                                    api_token=api_token,
                                    cert_pem=cert_pem,
                                    add_cloud=add_cloud,
                                )
                                if result is not None:
                                    return result
                                errors["base"] = err_key or "cannot_connect"
                                error_detail = err_msg
                            else:
                                self._pending_tofu = {
                                    "host": normalized_host,
                                    "api_token": api_token,
                                    "cert_pem": cert_pem,
                                    "add_cloud": add_cloud,
                                    "cert_info": cert_info,
                                }
                                return await self.async_step_trust_certificate()

        token_field: Any = (
            vol.Optional(CONF_LOCAL_API_TOKEN)
            if has_existing_token
            else vol.Required(CONF_LOCAL_API_TOKEN)
        )
        schema_fields: dict[Any, Any] = {
            vol.Required(CONF_LOCAL_HOST, default=default_host): TextSelector(
                TextSelectorConfig(type=TextSelectorType.TEXT)
            ),
            token_field: TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        }
        if not is_existing:
            schema_fields[vol.Optional(CONF_ADD_CLOUD, default=False)] = BooleanSelector()

        return self.async_show_form(
            step_id="local",
            data_schema=vol.Schema(schema_fields),
            errors=errors,
            description_placeholders={"error_detail": error_detail},
        )

    async def async_step_trust_certificate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user to confirm an unknown MARO TLS certificate (Trust On First Use)."""
        return await self._async_confirm_certificate("trust_certificate", user_input)

    async def async_step_certificate_changed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Warn the user when an already-pinned MARO TLS certificate has changed."""
        return await self._async_confirm_certificate("certificate_changed", user_input)

    async def _async_confirm_certificate(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """Shared TOFU / certificate-change confirmation handler."""
        if self._pending_tofu is None:
            return await self.async_step_local()

        errors: dict[str, str] = {}
        error_detail = ""
        pending = self._pending_tofu
        cert_info: CertificateInfo = pending["cert_info"]

        if user_input is not None:
            result, err_key, err_msg = await self._async_verify_and_save_local(
                host=pending["host"],
                api_token=pending["api_token"],
                cert_pem=pending["cert_pem"],
                add_cloud=bool(pending["add_cloud"]),
            )
            if result is not None:
                self._pending_tofu = None
                return result
            errors["base"] = err_key or "cannot_connect"
            error_detail = err_msg

        placeholders = {
            "host": pending["host"],
            "subject": cert_info.subject,
            "issuer": cert_info.issuer,
            "not_before": cert_info.not_before.date().isoformat(),
            "not_after": cert_info.not_after.date().isoformat(),
            "fingerprint": cert_info.fingerprint,
            "old_fingerprint": pending.get("old_fingerprint", ""),
            "error_detail": error_detail,
        }
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_verify_and_save_local(
        self,
        *,
        host: str,
        api_token: str,
        cert_pem: str,
        add_cloud: bool,
    ) -> tuple[ConfigFlowResult | None, str | None, str]:
        """Verify local API credentials using pinned TLS 1.3 and create/update the config entry."""
        try:
            ssl_context = await self.hass.async_add_executor_job(create_ssl_context, cert_pem)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not create pinned TLS context (%s): %s", host, err)
            return None, "invalid_certificate", str(err)[:220]

        session = async_get_clientsession(self.hass)
        local_client = MaroLocalApiClient(
            session=session,
            host=host,
            api_token=api_token,
            verify_ssl=True,
            ssl_context=ssl_context,
        )
        try:
            await local_client.async_test_connection()
        except MaroLocalAuthError as err:
            _LOGGER.warning("MARO local API auth failed (%s): %s", host, err)
            return None, "invalid_token", str(err)[:220]
        except MaroLocalCertificateError as err:
            _LOGGER.warning("MARO local API TLS verification failed (%s): %s", host, err)
            return None, "invalid_certificate", str(err)[:220]
        except (MaroLocalConnectionError, MaroLocalApiError) as err:
            _LOGGER.warning("MARO local API connection failed (%s): %s", host, err)
            return None, "cannot_connect", str(err)[:220]
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Unexpected error probing MARO local API")
            return None, "unknown", str(err)[:220]

        local_data: dict[str, Any] = {
            CONF_LOCAL_HOST: host,
            CONF_LOCAL_API_TOKEN: api_token,
            CONF_LOCAL_VERIFY_SSL: True,
            CONF_LOCAL_CERTIFICATE: cert_pem,
        }
        if self._discovered_mac and _host_without_port(host) == self._discovered_host:
            local_data[CONF_LOCAL_MAC] = self._discovered_mac

        target = self._reauth_entry or self._reconfigure_entry
        if target is not None:
            if any(
                other.entry_id != target.entry_id and other.data.get(CONF_LOCAL_HOST) == host
                for other in self._async_current_entries()
            ):
                return self.async_abort(reason="already_configured"), None, ""
            return self._update_local_settings(target, local_data), None, ""

        # A user can edit the address prefilled by the DHCP discovery step.
        if self._discovered_host and _host_without_port(host) != _host_without_port(self._discovered_host):
            await self.async_set_unique_id(None)
            self._discovered_hostname = None

        # Prevent duplicate entries for the same host before branching to Cloud or creating
        self._async_abort_entries_match({CONF_LOCAL_HOST: host})

        if add_cloud:
            self._pending_local_data = local_data
            return await self.async_step_cloud_menu(), None, ""

        if self.unique_id is None:
            await self.async_set_unique_id(f"local_{host.lower()}")
            self._abort_if_unique_id_configured()

        title_label = self._discovered_hostname or host
        return (
            self.async_create_entry(
                title=f"MARO Model 1 ({title_label})",
                data=local_data,
            ),
            None,
            "",
        )

    @callback
    def _update_local_settings(
        self, entry: ConfigEntry, local_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Drop the old DHCP binding when switching hosts or disconnecting local control."""
        previous = entry.data
        old_host = str(previous.get(CONF_LOCAL_HOST) or "")
        host = str(local_data.get(CONF_LOCAL_HOST) or "")
        changed = _host_without_port(host) != _host_without_port(old_host)
        merged = {k: v for k, v in previous.items() if k not in _LOCAL_DATA_KEYS}
        merged.update(local_data)
        old_mac = previous.get(CONF_LOCAL_MAC)
        unique_id = entry.unique_id
        if changed:
            # Preserve account IDs and stable entity IDs (based on entry_id).
            if unique_id and (
                unique_id == old_mac
                or unique_id == f"local_{old_host.lower()}"
                or unique_id.startswith("mdns_")
            ):
                unique_id = f"local_{host.lower()}" if host else f"entry_{entry.entry_id}"
                if any(
                    other.entry_id != entry.entry_id and other.unique_id == unique_id
                    for other in self._async_current_entries()
                ):
                    return self.async_abort(reason="already_configured")
            if old_mac:
                registry = dr.async_get(self.hass)
                connection = (dr.CONNECTION_NETWORK_MAC, format_mac(old_mac))
                for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
                    if device.config_entries == {entry.entry_id} and connection in device.connections:
                        registry.async_update_device(
                            device.id, new_connections=set(device.connections) - {connection}
                        )
        elif old_mac:
            merged.setdefault(CONF_LOCAL_MAC, old_mac)

        clear_auth_failure(self.hass, entry.entry_id, source="local")
        return self.async_update_reload_and_abort(
            entry,
            unique_id=unique_id,
            data=merged,
            reason="reauth_successful" if self._reauth_entry else "reconfigure_successful",
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow upgrading between Local-only, Cloud-only, and Hybrid or updating credentials."""
        entry_id = self.context.get("entry_id")
        self._reconfigure_entry = (
            self.hass.config_entries.async_get_entry(entry_id) if entry_id else None
        )
        if self._reconfigure_entry is None:
            return self.async_abort(reason="unknown")

        has_local = _entry_has_local(self._reconfigure_entry.data)
        has_cloud = _entry_has_cloud(self._reconfigure_entry.data)
        options = ["local", "cloud_menu"]
        if has_local and has_cloud:
            options.extend(["disconnect_cloud", "disconnect_local"])

        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=options,
        )

    async def async_step_disconnect_cloud(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Remove MARO Home Cloud credentials and switch to Local-only mode."""
        if self._reconfigure_entry is None:
            return self.async_abort(reason="unknown")
        if user_input is not None:
            updated = {
                k: v for k, v in self._reconfigure_entry.data.items() if k not in _CLOUD_DATA_KEYS
            }
            return self.async_update_reload_and_abort(
                self._reconfigure_entry,
                data=updated,
                reason="reconfigure_successful",
            )

        return self.async_show_form(step_id="disconnect_cloud", data_schema=vol.Schema({}))

    async def async_step_disconnect_local(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Remove Local REST API settings and switch to Cloud-only mode."""
        if self._reconfigure_entry is None:
            return self.async_abort(reason="unknown")
        if user_input is not None:
            return self._update_local_settings(self._reconfigure_entry, {})

        return self.async_show_form(step_id="disconnect_local", data_schema=vol.Schema({}))

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication when local API token, TLS cert, or cloud OAuth tokens fail."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        self._reauth_failure = (
            get_auth_failure(self.hass, self._reauth_entry.entry_id)
            if self._reauth_entry is not None
            else None
        )
        self._pkce = None
        self._pending_otp = None
        self._pending_otp_client = None
        if self._reauth_entry is not None and _entry_has_local(self._reauth_entry.data):
            if not _entry_has_cloud(self._reauth_entry.data):
                return await self.async_step_local()
            if self._reauth_failure and self._reauth_failure.get("source") == "local":
                return await self.async_step_local()
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose re-authentication target with explicit affected account & failure context."""
        has_local = self._reauth_entry is not None and _entry_has_local(self._reauth_entry.data)
        failure = self._reauth_failure or {}
        source = str(failure.get("source") or "")

        if has_local:
            menu_options = (
                ["credentials", "pkce", "local"]
                if source == "cloud"
                else ["local", "pkce", "credentials"]
            )
        else:
            menu_options = ["pkce", "credentials"]

        account = str(failure.get("account") or "").strip()
        host = str(
            failure.get("host")
            or (self._reauth_entry.data.get(CONF_LOCAL_HOST, "") if self._reauth_entry else "")
        ).strip()
        if not account and self._reauth_entry is not None:
            account = (
                str(self._reauth_entry.data.get(CONF_EMAIL) or "").strip()
                or str(self._reauth_entry.data.get(CONF_DISPLAY_NAME) or "").strip()
            )

        if source == "cloud":
            affected_summary = f"MARO Home Cloud ({account or 'Cloud account'})"
            unaffected_note = (
                f"Local REST API ({host}) is not affected and continues running normally."
                if host
                else ""
            )
        elif source == "local":
            affected_summary = f"Local REST API ({host or account or 'MARO Model 1'})"
            unaffected_note = ""
        elif account:
            affected_summary = f"MARO Home Cloud ({account})"
            unaffected_note = (
                f"Local REST API ({host}) is separate and only needs updating if its local token changed."
                if host
                else ""
            )
        else:
            affected_summary = (
                self._reauth_entry.title if self._reauth_entry is not None else "MARO Model 1"
            )
            unaffected_note = ""

        problem_detail = str(failure.get("reason") or "").strip() or (
            "Your saved credentials or API token were rejected or expired."
        )

        return self.async_show_menu(
            step_id="reauth_confirm",
            menu_options=menu_options,
            description_placeholders={
                "affected_summary": affected_summary,
                "problem_detail": problem_detail,
                "unaffected_note": unaffected_note,
            },
        )

    async def async_step_credentials(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in with MARO Home email & password (supports interactive email OTP & silent SSO)."""
        errors: dict[str, str] = {}
        error_detail = ""
        target_entry = self._reauth_entry or self._reconfigure_entry
        default_email = (
            str(target_entry.data.get(CONF_EMAIL, ""))
            if target_entry is not None
            else ""
        )
        if (
            user_input is None
            and self._reauth_failure is not None
            and self._reauth_failure.get("source") == "cloud"
        ):
            error_detail = str(self._reauth_failure.get("reason") or "")

        if user_input is not None:
            email = str(user_input.get(CONF_EMAIL, "")).strip()
            password = str(user_input.get(CONF_PASSWORD, ""))
            default_email = email
            session = async_get_clientsession(self.hass)
            saved_cookies = (
                target_entry.data.get(CONF_SESSION_COOKIES)
                if (
                    target_entry is not None
                    and email.lower() == str(target_entry.data.get(CONF_EMAIL, "")).strip().lower()
                    and isinstance(target_entry.data.get(CONF_SESSION_COOKIES), dict)
                )
                else None
            )
            auth_client = MaroAuthClient(session, session_cookies=saved_cookies)
            try:
                token_data = await auth_client.async_login_with_credentials(
                    email,
                    password,
                    allow_otp_challenge=True,
                )
                return await self._async_finalize_login(
                    auth_client=auth_client,
                    token_data=token_data,
                    extra_data={CONF_EMAIL: email, CONF_PASSWORD: password},
                )
            except MaroAuthOtpRequiredError as err:
                _LOGGER.info("MARO Home requested an email verification code for %s", err.challenge.masked_email)
                self._pending_otp = err.challenge
                self._pending_otp_client = auth_client
                return await self.async_step_email_otp()
            except MaroAuthInvalidCredentialsError as err:
                _LOGGER.warning("MARO credential login rejected: %s", err)
                errors["base"] = "invalid_credentials"
                error_detail = str(err)[:220]
            except MaroAuthError as err:
                _LOGGER.warning("MARO credential login error: %s", err)
                errors["base"] = "invalid_auth"
                error_detail = str(err)[:220]
            except AbortFlow:
                raise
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

    async def async_step_email_otp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect the emailed Microsoft Entra verification code directly inside Home Assistant."""
        if self._pending_otp is None or self._pending_otp_client is None:
            return await self.async_step_credentials()

        errors: dict[str, str] = {}
        error_detail = ""
        challenge = self._pending_otp

        if user_input is not None:
            otp_code = str(user_input.get(CONF_OTP_CODE, "")).strip()
            try:
                token_data = await self._pending_otp_client.async_submit_otp_code(
                    challenge,
                    otp_code,
                )
                auth_client = self._pending_otp_client
                self._pending_otp = None
                self._pending_otp_client = None
                return await self._async_finalize_login(
                    auth_client=auth_client,
                    token_data=token_data,
                    extra_data={
                        CONF_EMAIL: challenge.email,
                        CONF_PASSWORD: challenge.password,
                    },
                )
            except MaroAuthInvalidCredentialsError as err:
                _LOGGER.warning("MARO email verification code rejected: %s", err)
                errors["base"] = "invalid_otp"
                error_detail = str(err)[:220]
            except MaroAuthError as err:
                _LOGGER.warning("MARO email verification failed: %s", err)
                errors["base"] = "otp_expired" if "expired" in str(err).lower() else "invalid_auth"
                error_detail = str(err)[:220]
            except AbortFlow:
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Unexpected error submitting MARO email verification code")
                errors["base"] = "unknown"
                error_detail = str(err)[:220]

        schema = vol.Schema(
            {
                vol.Required(CONF_OTP_CODE): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.TEXT)
                )
            }
        )
        return self.async_show_form(
            step_id="email_otp",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "masked_email": challenge.masked_email or challenge.email,
                "error_detail": error_detail,
            },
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
            except AbortFlow:
                raise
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

        target = self._reauth_entry or self._reconfigure_entry
        known_account = str(target.data.get(CONF_ACCOUNT_SUB) or "") if target else ""
        if known_account and claims.sub and claims.sub != known_account:
            # The entry's shots, statistics and entities belong to the linked account.
            return self.async_abort(reason="wrong_account")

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
        if self._pending_local_data:
            entry_data.update(self._pending_local_data)

        if target is not None:
            merged = {**target.data, **entry_data}
            if clear_password:
                merged.pop(CONF_PASSWORD, None)
            if not token_data.session_cookies:
                merged.pop(CONF_SESSION_COOKIES, None)
            clear_auth_failure(self.hass, target.entry_id, source="cloud")
            return self.async_update_reload_and_abort(
                target,
                data=merged,
                reason="reauth_successful" if self._reauth_entry else "reconfigure_successful",
            )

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
    """Handle options for MARO Model 1 (local/cloud polling, maintenance thresholds, smart plug)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage MARO Model 1 options."""
        if user_input is not None:
            cleaned = {**self.config_entry.options, **user_input}
            for opt_key in (CONF_SMART_PLUG_SWITCH, CONF_SMART_PLUG_POWER):
                if not user_input.get(opt_key):
                    cleaned.pop(opt_key, None)
            return self.async_create_entry(title="", data=cleaned)

        opts = self.config_entry.options
        has_local = _entry_has_local(self.config_entry.data)
        has_cloud = _entry_has_cloud(self.config_entry.data)

        schema_dict: dict[Any, Any] = {}

        if has_local:
            current_local_scan = max(
                MIN_LOCAL_SCAN_INTERVAL,
                min(
                    MAX_LOCAL_SCAN_INTERVAL,
                    int(opts.get(CONF_LOCAL_SCAN_INTERVAL, DEFAULT_LOCAL_SCAN_INTERVAL)),
                ),
            )
            schema_dict[
                vol.Required(
                    CONF_LOCAL_ADAPTIVE_POLLING,
                    default=bool(opts.get(CONF_LOCAL_ADAPTIVE_POLLING, True)),
                )
            ] = BooleanSelector()
            schema_dict[
                vol.Required(CONF_LOCAL_SCAN_INTERVAL, default=current_local_scan)
            ] = NumberSelector(
                NumberSelectorConfig(
                    min=MIN_LOCAL_SCAN_INTERVAL,
                    max=MAX_LOCAL_SCAN_INTERVAL,
                    step=1,
                    unit_of_measurement="s",
                    mode=NumberSelectorMode.BOX,
                )
            )

        if has_cloud:
            current_scan = max(
                MIN_SCAN_INTERVAL,
                int(opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
            )
            current_stats_scan = max(
                MIN_STATS_SCAN_INTERVAL,
                int(opts.get(CONF_STATS_SCAN_INTERVAL, DEFAULT_STATS_SCAN_INTERVAL)),
            )
            schema_dict.update(
                {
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
                }
            )

        schema_dict.update(
            {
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
        )

        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema_dict))
