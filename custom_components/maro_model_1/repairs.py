"""Fixable Home Assistant Repairs flow with inline TLS 1.3 TOFU certificate pinning."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.repairs import RepairsFlow
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from .const import (
    CONF_LOCAL_API_TOKEN,
    CONF_LOCAL_CERTIFICATE,
    CONF_LOCAL_HOST,
    CONF_LOCAL_VERIFY_SSL,
    DOMAIN,
)
from .local_api import (
    MaroLocalApiClient,
    MaroLocalApiError,
    MaroLocalAuthError,
    MaroLocalCertificateError,
    MaroLocalConnectionError,
)
from .tls import (
    CertificateInfo,
    MaroCertificateError,
    async_fetch_server_certificate,
    create_ssl_context,
    parse_certificate_info,
    validate_certificate,
)

_LOGGER = logging.getLogger(__name__)


class MaroCertificateRepairFlow(RepairsFlow):
    """Inline TOFU Repairs flow for pinning a new, changed, or legacy unpinned MARO TLS cert."""

    def __init__(self, issue_id: str, data: dict[str, str | int | float | None] | None) -> None:
        """Initialize the certificate repair flow."""
        super().__init__()
        self.issue_id = issue_id
        self.data = data
        self._entry: ConfigEntry | None = None
        self._fetched_pem: str | None = None
        self._cert_info: CertificateInfo | None = None
        self._old_fingerprint: str = "—"

    def _resolve_entry(self) -> ConfigEntry | None:
        """Locate the target config entry for this Repair issue."""
        entry_id = str((self.data or {}).get("entry_id") or "").strip()
        if not entry_id:
            for prefix in ("certificate_mismatch_", "local_tls_unpinned_"):
                if self.issue_id.startswith(prefix):
                    entry_id = self.issue_id.removeprefix(prefix)
                    break
        if not entry_id:
            return None
        return self.hass.config_entries.async_get_entry(entry_id)

    async def _async_inspect_live_cert(self, host: str) -> tuple[str | None, str]:
        """Fetch and validate the live TLS certificate without sending any API token."""
        try:
            pem = await async_fetch_server_certificate(host)
        except (OSError, TimeoutError, ValueError) as err:
            _LOGGER.warning("MARO repair flow could not reach %s: %s", host, err)
            return "cannot_connect", str(err)[:220]
        except MaroCertificateError as err:
            return "invalid_certificate", str(err)[:220]

        try:
            info = parse_certificate_info(pem)
            validate_certificate(info)
        except MaroCertificateError as err:
            return "invalid_certificate", str(err)[:220]

        self._fetched_pem = pem
        self._cert_info = info
        return None, ""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Start the inline TLS certificate inspection step."""
        self._entry = self._resolve_entry()
        if self._entry is None or not self._entry.data.get(CONF_LOCAL_HOST):
            ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
            return self.async_abort(reason="entry_not_found")

        old_pin = str(self._entry.data.get(CONF_LOCAL_CERTIFICATE) or "").strip()
        if old_pin:
            try:
                self._old_fingerprint = parse_certificate_info(old_pin).fingerprint
            except MaroCertificateError:
                self._old_fingerprint = "—"

        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Display fetched TLS certificate details and pin upon user confirmation."""
        if self._entry is None:
            return self.async_abort(reason="entry_not_found")

        host = str(self._entry.data.get(CONF_LOCAL_HOST) or "").strip()
        api_token = str(self._entry.data.get(CONF_LOCAL_API_TOKEN) or "").strip()
        errors: dict[str, str] = {}
        error_detail = ""

        just_fetched = False
        if self._fetched_pem is None or self._cert_info is None:
            err_key, error_detail = await self._async_inspect_live_cert(host)
            if err_key is not None:
                errors["base"] = err_key
            else:
                just_fetched = True

        if (
            user_input is not None
            and not just_fetched
            and not errors
            and self._fetched_pem is not None
        ):
            try:
                ssl_ctx = await self.hass.async_add_executor_job(
                    create_ssl_context, self._fetched_pem
                )
                client = MaroLocalApiClient(
                    session=async_get_clientsession(self.hass),
                    host=host,
                    api_token=api_token,
                    verify_ssl=True,
                    ssl_context=ssl_ctx,
                )
                await client.async_test_connection()
            except MaroLocalAuthError as err:
                errors["base"] = "invalid_token"
                error_detail = str(err)[:220]
            except MaroLocalCertificateError as err:
                self._fetched_pem = None
                self._cert_info = None
                errors["base"] = "invalid_certificate"
                error_detail = str(err)[:220]
            except (MaroLocalConnectionError, MaroLocalApiError) as err:
                errors["base"] = "cannot_connect"
                error_detail = str(err)[:220]
            else:
                self.hass.config_entries.async_update_entry(
                    self._entry,
                    data={
                        **self._entry.data,
                        CONF_LOCAL_CERTIFICATE: self._fetched_pem,
                        CONF_LOCAL_VERIFY_SSL: True,
                    },
                )
                ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
                ir.async_delete_issue(
                    self.hass, DOMAIN, f"certificate_mismatch_{self._entry.entry_id}"
                )
                ir.async_delete_issue(
                    self.hass, DOMAIN, f"local_tls_unpinned_{self._entry.entry_id}"
                )
                for flow in self.hass.config_entries.flow.async_progress_by_handler(DOMAIN):
                    ctx = flow.get("context") or {}
                    if (
                        ctx.get("source") == SOURCE_REAUTH
                        and ctx.get("entry_id") == self._entry.entry_id
                        and ctx.get("maro_tls_reauth") is True
                    ):
                        self.hass.config_entries.flow.async_abort(flow["flow_id"])
                self.hass.config_entries.async_schedule_reload(self._entry.entry_id)
                return self.async_create_entry(title="", data={})

        info = self._cert_info
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders={
                "name": self._entry.title,
                "host": host,
                "subject": info.subject if info else "—",
                "issuer": info.issuer if info else "—",
                "not_before": info.not_before.date().isoformat() if info else "—",
                "not_after": info.not_after.date().isoformat() if info else "—",
                "fingerprint": info.fingerprint if info else "—",
                "old_fingerprint": self._old_fingerprint,
                "error_detail": error_detail,
            },
        )


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Create a fix flow for MARO Model 1 fixable TLS certificate issues."""
    return MaroCertificateRepairFlow(issue_id, data)
