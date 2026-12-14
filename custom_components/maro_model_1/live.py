"""One supervised MARO event stream per local Home Assistant entry."""

from __future__ import annotations

import asyncio
from contextlib import aclosing
import logging
import sys
import time
from typing import TYPE_CHECKING

from homeassistant.util import dt as dt_util

from .const import CONF_LOCAL_CERTIFICATE, LOCAL_MACHINE_STATUSES
from .local_api import LocalProfile, LocalProfilesResponse

if sys.version_info >= (3, 13):
    import maro_api

if TYPE_CHECKING:
    from .coordinator import MaroLocalCoordinator

_LOGGER = logging.getLogger(__name__)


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

    def start(self) -> None:
        """Start only after the platforms and brew listeners are ready."""
        self.enabled = True
        self.coordinator.config_entry.async_on_unload(self.stop)
        if self.coordinator.data and not self.coordinator.data.is_offline:
            self.after_poll()

    def stop(self) -> None:
        self.enabled = False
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
                        if status not in LOCAL_MACHINE_STATUSES or status == "offline":
                            reason = "unknown_status"
                            break
                        deadline = asyncio.get_running_loop().time() + 80
                        update = event.data.update
                        await coord.async_push_status(status, update.value if update else None)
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
