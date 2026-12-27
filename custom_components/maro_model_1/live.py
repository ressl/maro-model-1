"""One supervised MARO event stream per local Home Assistant entry."""

from __future__ import annotations

import asyncio
from contextlib import aclosing
import logging
import sys
import time
from typing import TYPE_CHECKING

from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from .const import CONF_LOCAL_CERTIFICATE, DOMAIN
from .local_api import LocalMachine, LocalProfile, LocalProfilesResponse

if sys.version_info >= (3, 13):
    import maro_api

if TYPE_CHECKING:
    from .coordinator import MaroLocalCoordinator

_LOGGER = logging.getLogger(__name__)
_REFUSAL_THRESHOLD = 3
_REFUSAL_ERRORS = {"http_400", "http_403", "http_404", "http_405", "http_410"}


class LiveUpdates:
    """Use REST until a real status arrives, and resume polling on any stream gap."""

    def __init__(self, coordinator: MaroLocalCoordinator) -> None:
        self.coordinator = coordinator
        self.enabled = False
        self.connected = False
        self.task: asyncio.Task | None = None
        self.failures = 0
        self.retry_at = 0.0
        self.disconnects = 0
        self.last_error: str | None = None
        self.last_event: str | None = None
        self._refusals = 0
        self._issue_id = f"live_refused_{coordinator.config_entry.entry_id}"

    def _clear_refusals(self) -> None:
        if self._refusals >= _REFUSAL_THRESHOLD:
            ir.async_delete_issue(self.coordinator.hass, DOMAIN, self._issue_id)
        self._refusals = 0

    def status_received(self) -> None:
        """Only a status event confirms the stream is working again."""
        self._clear_refusals()
        self.connected = True
        self.last_error = None
        self.failures = 0

    def _record_failure(self, reason: str) -> None:
        # Timeouts, rate limits, a busy machine and brief network outages are normal.
        # A token failure is handled separately by the authenticated REST refresh.
        if reason not in _REFUSAL_ERRORS:
            if self._refusals < _REFUSAL_THRESHOLD:
                self._refusals = 0
            return
        if self._refusals >= _REFUSAL_THRESHOLD:
            return
        self._refusals += 1
        if self._refusals == _REFUSAL_THRESHOLD:
            coord = self.coordinator
            ir.async_create_issue(
                coord.hass,
                DOMAIN,
                self._issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="live_refused",
                translation_placeholders={"name": coord.config_entry.title},
            )

    def start(self) -> None:
        """Start only after the platforms and brew listeners are ready."""
        self.enabled = True
        self.coordinator.config_entry.async_on_unload(self.stop)
        if self.coordinator.data and not self.coordinator.data.is_offline:
            self.after_poll()

    def stop(self) -> None:
        self.enabled = False
        self._clear_refusals()
        self.disconnect()

    def disconnect(self) -> None:
        """Retire a stream when REST can no longer confirm the machine."""
        self.connected = False
        task, self.task = self.task, None
        if task:
            task.cancel()

    def after_poll(self) -> None:
        """A successful v1 poll is the prerequisite for every connection attempt."""
        coord = self.coordinator
        if not self.enabled or coord.hass.is_stopping:
            return
        if coord.local_api.versioned is not True:
            self.disconnect()
            self._clear_refusals()
            self.failures = 0
            self.retry_at = 0.0
            self.last_error = None
            return
        if self.task or time.monotonic() < self.retry_at:
            return
        if sys.version_info < (3, 13):
            self.last_error = "python_version"
            return
        pem = coord.config_entry.data.get(CONF_LOCAL_CERTIFICATE)
        if not pem:
            self.last_error = "no_pin"
            return
        self.task = coord.config_entry.async_create_background_task(
            coord.hass, self._listen(pem), "MARO local events", eager_start=False
        )

    async def _listen(self, pem: str) -> None:
        coord = self.coordinator
        started = time.monotonic()
        reason = "closed"
        try:
            client = await coord.hass.async_add_executor_job(coord.local_api.event_client, pem)
            async with client, aclosing(client.get_events()) as events:
                # The firmware sends its current status on connect and at least
                # every 60 seconds. Profiles alone cannot prove liveness.
                deadline = asyncio.get_running_loop().time() + 15
                while self.enabled and self.task is asyncio.current_task():
                    async with asyncio.timeout_at(deadline):
                        event = await anext(events, None)
                    if event is None:
                        break
                    if isinstance(event, maro_api.StatusEvent):
                        status = event.data.status.value
                        if status == "offline":
                            reason = "unknown_status"
                            break
                        deadline = asyncio.get_running_loop().time() + 80
                        update = event.data.update
                        machine = event.data.machine
                        await coord.async_push_status(
                            status,
                            update.value if update else None,
                            LocalMachine(
                                machine.active_profile,
                                machine.heater.cup_tray_target,
                                machine.heater.preheat_percent,
                            )
                            if machine
                            else None,
                        )
                    elif isinstance(event, maro_api.ProfilesEvent):
                        profiles = [
                            LocalProfile(p.id, p.name, p.coffee, p.roaster, p.mode.value)
                            for p in event.data.profiles
                        ]
                        await coord.async_push_profiles(
                            LocalProfilesResponse(event.data.active, profiles)
                        )
                    self.last_event = dt_util.utcnow().isoformat()
        except asyncio.CancelledError:
            raise
        except maro_api.MaroResponseError as err:
            reason = f"http_{err.status}"
        except (maro_api.MaroError, TimeoutError, OSError, ValueError) as err:
            reason = type(err).__name__
        except Exception as err:  # Unexpected parser/library errors must not strand polling.
            reason = type(err).__name__
            _LOGGER.warning("MARO live updates interrupted (%s), resuming polling", reason)
        finally:
            if self.task is asyncio.current_task():
                self.task = None
                self.connected = False

        if not self.enabled or coord.hass.is_stopping or not coord.local_api.versioned:
            return
        self._record_failure(reason)
        self.last_error = reason
        self.disconnects += 1
        if time.monotonic() - started >= 60:
            self.failures = 0
        self.failures = min(6, self.failures + 1)
        delay = (
            300 if reason in ("http_404", "http_405") else min(300, 5 * 2 ** (self.failures - 1))
        )
        self.retry_at = time.monotonic() + delay
        _LOGGER.debug("Local stream ended (%s), returning to REST for at least %ds", reason, delay)
        await coord.async_resume_polling()
