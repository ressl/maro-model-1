"""Per-machine morning plan. All decisions run in Home Assistant local time."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
import logging
from statistics import median
from typing import TYPE_CHECKING
from uuid import uuid4

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .analytics import parse_maro_timestamp
from .const import CONF_LOCAL_HOST, CONF_LOCAL_MAC, DOMAIN, LOCAL_ACTION_PREHEAT
from .local_api import MaroLocalApiError

if TYPE_CHECKING:
    from .coordinator import MaroDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)
HISTORY_DAYS = 56
MIN_DAYS = 3
DEFAULTS = {
    "learn": False,
    "time": "07:15",
    "lead": 15,
    "days": [0, 1, 2, 3, 4, 5],
    "holiday": "",
    "vacation": False,
    "from_date": "",
    "through_date": "",
    "away": "",
    "presence": "",
}

# A calendar is active on a holiday. A Workday sensor is active on a working day.
SETTINGS = vol.Schema(
    {
        vol.Required("learn"): bool,
        vol.Required("time"): vol.All(str, vol.Match(r"^(?:0[4-9]|1[0-3]):[0-5][0-9]\Z")),
        vol.Required("lead"): vol.All(int, vol.Range(min=1, max=60)),
        vol.Required("days"): vol.All(
            [vol.All(int, vol.Range(min=0, max=6))], vol.Length(min=1, max=7), vol.Unique()
        ),
        vol.Required("holiday"): vol.Any(
            "", vol.All(cv.entity_id, vol.Match(r"^(calendar|binary_sensor)\."))
        ),
        vol.Required("vacation"): bool,
        vol.Required("from_date"): str,
        vol.Required("through_date"): str,
        vol.Required("away"): vol.Any(
            "", vol.All(cv.entity_id, vol.Match(r"^(calendar|binary_sensor|input_boolean)\."))
        ),
        vol.Required("presence"): vol.Any(
            "",
            vol.All(
                cv.entity_id, vol.Match(r"^(person|device_tracker|binary_sensor|input_boolean)\.")
            ),
        ),
    }
)


def validate_settings(value: dict) -> dict:
    """Require a complete, unambiguous plan, including when restoring storage."""
    cfg = SETTINGS(value)
    if type(cfg["lead"]) is not int or any(type(day) is not int for day in cfg["days"]):
        raise ValueError("Invalid number")
    start, end = cfg["from_date"], cfg["through_date"]
    if (start or end) and (
        date.fromisoformat(start).isoformat() != start
        or date.fromisoformat(end).isoformat() != end
        or start > end
    ):
        raise ValueError("Invalid vacation dates")
    return cfg


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def predict(day: date, samples: dict[str, int], today: date, cfg: dict | None = None) -> dict:
    """Use only this weekday's first shots in the eight weeks preceding the target."""
    cutoff = (day - timedelta(days=HISTORY_DAYS)).isoformat()
    # A completed shot today can inform next week, never this morning's start.
    end = min(day, today + timedelta(days=1)).isoformat()
    cohort = []
    for key, minute in samples.items():
        if not cutoff <= key < end:
            continue
        observed = date.fromisoformat(key)
        if observed.weekday() != day.weekday():
            continue
        if cfg and cfg["from_date"] <= key <= cfg["through_date"]:
            continue
        cohort.append((observed, minute))
    times = [m for _, m in cohort]
    center = median(times) if times else None
    deviation = median(abs(t - center) for t in times) if times else None
    reason = None
    if len(cohort) < MIN_DAYS:
        reason = "few"
    elif (day - max(d for d, _ in cohort)).days > 21:
        reason = "stale"
    elif deviation > 30:
        reason = "irregular"
    return {
        "group": "same",
        "count": len(times),
        "median": _clock(int(center)) if times else None,
        "spread": deviation,
        "reason": reason,
        "samples": [
            {"day": d.isoformat(), "time": _clock(m)} for d, m in sorted(cohort, reverse=True)
        ],
    }


def morning_store(hass: HomeAssistant, entry_id: str) -> Store:
    return Store(hass, 1, f"{DOMAIN}.morning.{entry_id}", private=True, atomic_writes=True)


class MorningPlan:
    """Persist settings, first shots and the last reserved start together."""

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        self.hub = hub
        self.hass = hub.hass
        self.entry = hub.config_entry
        self.local = hub.local_coordinator
        self.store = morning_store(self.hass, self.entry.entry_id)
        self.lock = asyncio.Lock()
        self.active = False
        self.started: datetime | None = None
        self.brew_day: date | None = None
        self.data = {
            "device": self._device(),
            "settings": dict(DEFAULTS),
            "enabled": False,
            "revision": uuid4().hex,
            "samples": {},
            "seeded": [],
            "allow_seed": True,
            "last": None,
            "brewed": "",
        }

    def _device(self) -> str:
        return self.entry.data.get(CONF_LOCAL_MAC) or self.entry.data.get(CONF_LOCAL_HOST, "")

    def _same_device(self, saved: str | None) -> bool:
        """Discovery can add the MAC later. A plan saved for this host is still its plan."""
        return bool(saved) and saved in (
            self.entry.data.get(CONF_LOCAL_MAC),
            self.entry.data.get(CONF_LOCAL_HOST),
        )

    async def async_setup(self) -> None:
        saved = await self.store.async_load()
        if isinstance(saved, dict) and self._same_device(saved.get("device")):
            try:
                saved.setdefault("allow_seed", not saved.get("samples"))
                saved["settings"] = validate_settings(saved["settings"])
                last = saved["last"]
                if (
                    type(saved["enabled"]) is not bool
                    or type(saved["allow_seed"]) is not bool
                    or set(saved) != set(self.data)
                    or not isinstance(saved["samples"], dict)
                    or any(
                        date.fromisoformat(k).isoformat() != k
                        or type(v) is not int
                        or not 240 <= v < 840
                        for k, v in saved["samples"].items()
                    )
                    or not isinstance(saved["seeded"], list)
                    or not all(d in saved["samples"] for d in saved["seeded"])
                    or not isinstance(saved["revision"], str)
                    or not saved["revision"]
                    or not isinstance(saved["brewed"], str)
                    or (
                        saved["brewed"]
                        and date.fromisoformat(saved["brewed"]).isoformat() != saved["brewed"]
                    )
                    or (
                        last is not None
                        and (
                            not isinstance(last, dict)
                            or date.fromisoformat(last["day"]).isoformat() != last["day"]
                            or not isinstance(last["result"], str)
                            or not isinstance(last["time"], str)
                        )
                    )
                ):
                    raise ValueError
            except (ValueError, TypeError, KeyError, vol.Invalid):
                _LOGGER.warning("Invalid MARO morning plan, automatic preheat disabled")
            else:
                self.data = saved
                if saved["device"] != self._device():
                    # Bind to the MAC now, before a new lease can change the host.
                    await self._save({**saved, "device": self._device()})
        elif saved:
            # Never transfer an active schedule to another machine on reconfiguration.
            await self._save(self.data)
        self.active = True
        self.entry.async_on_unload(self.local.add_brew_event_listener(self._brew))
        self.entry.async_on_unload(async_track_time_change(self.hass, self._tick, second=0))
        self.entry.async_on_unload(self.stop)

    @callback
    def stop(self) -> None:
        self.active = False

    async def _save(self, data: dict) -> None:
        try:
            await self.store.async_save(data)
            # HA Store can log a write failure without raising.
            if await self.store.async_load() != data:
                raise HomeAssistantError("Could not persist morning plan")
        except (HomeAssistantError, OSError) as err:
            # A failed disable must also cancel an in-flight check for the old plan.
            self.data = {**self.data, "enabled": False, "revision": uuid4().hex}
            raise HomeAssistantError(
                "Morning plan not persisted. Save again before restarting."
            ) from err
        self.data = data

    def _guard(self, cfg: dict, today: date, *, learning: bool = False) -> str | None:
        key = today.isoformat()
        if cfg["vacation"] or cfg["from_date"] <= key <= cfg["through_date"]:
            return "vacation"
        for field in ("away", "holiday", "presence"):
            entity = cfg[field]
            if not entity or (learning and field == "presence"):
                continue
            state = self.hass.states.get(entity)
            if not state or state.state in {"unknown", "unavailable"}:
                return "unknown"
            if field == "presence":
                desired = "home" if entity.startswith(("person.", "device_tracker.")) else "on"
                if state.state != desired:
                    return "absent"
            elif state.state not in {"on", "off"}:
                return "unknown"
            elif field == "away" and state.state == "on":
                return "vacation"
            elif field == "holiday" and state.state != (
                "on" if entity.startswith("binary_sensor.") else "off"
            ):
                return "holiday"
        return None

    def _blocked(self, now: datetime) -> str | None:
        if (
            not self.active
            or self.entry.state is not ConfigEntryState.LOADED
            or self.hass.is_stopping
            or not self._same_device(self.data["device"])
        ):
            return "changed"
        if now.weekday() not in self.data["settings"]["days"]:
            return "day_off"
        if reason := self._guard(self.data["settings"], now.date()):
            return reason
        if self.data["brewed"] == now.date().isoformat() or self.brew_day == now.date():
            return "brewed"
        plug = self.hub.smart_plug_switch_entity
        if plug and not self.hass.states.is_state(plug, "on"):
            return "plug"
        if self.local.local_api.update_state == "installing":
            return "updating"
        if (
            not self.local.last_update_success
            or not self.local.data
            or self.local.data.status != "sleeping"
        ):
            return "not_sleeping"
        return None

    def _plan(self, day: date, today: date) -> dict:
        cfg = self.data["settings"]
        stats = predict(day, self.data["samples"], today, cfg) if cfg["learn"] else {}
        target = cfg["time"]
        if cfg["learn"]:
            target = None
            if not stats["reason"]:
                h, m = map(int, stats["median"].split(":"))
                minutes = h * 60 + m - cfg["lead"]
                if minutes < 240:
                    stats["reason"] = "early"
                else:
                    target = _clock(minutes)
        return {"day": day.isoformat(), "time": target, **stats}

    def view(self) -> dict:
        now = dt_util.now()
        today = now.date()
        cfg = self.data["settings"]
        forecasts = []
        for offset in range(8):
            day = today + timedelta(days=offset)
            plan = self._plan(day, today)
            reason = plan.get("reason")
            guard = None
            if day.weekday() not in cfg["days"]:
                reason = "day_off"
            elif cfg["vacation"] or cfg["from_date"] <= day.isoformat() <= cfg["through_date"]:
                reason = "vacation"
            elif not offset:
                if (self.data["last"] or {}).get("day") == plan["day"]:
                    reason = self.data["last"]["result"]
                elif plan["time"] and plan["time"] <= now.strftime("%H:%M"):
                    reason = "passed"
                elif not reason:
                    # Live conditions can change before the scheduled minute.
                    guard = self._blocked(now)
                    if guard == "brewed":
                        reason, guard = guard, None
            forecasts.append({**plan, "block": reason, "guard": guard})
        return {
            "settings": cfg,
            "enabled": self.data["enabled"],
            "revision": self.data["revision"],
            "days": forecasts,
            "minimum_samples": MIN_DAYS,
            "recorded_today": today.isoformat() in self.data["samples"],
            "last": self.data["last"],
            "seeded": self.data["seeded"],
            "sample_count": len(self.data["samples"]),
            "can_seed": bool(
                self.data["allow_seed"]
                and self.hub.cloud_available
                and self.hub.data
                and len(self.hub.data.machine_ids) == 1
            ),
            "zone": self.hass.config.time_zone,
        }

    def _seed(self, today: date) -> dict[str, int]:
        """Bootstrap once from the cached single-machine page. No new cloud requests."""
        cloud = self.hub.data
        if not self.hub.cloud_available or not cloud or len(cloud.machine_ids) != 1:
            return {}
        samples = {}
        shots = cloud.recent_shots
        for shot in shots:
            if not isinstance(shot, dict) or str(shot.get("machineId")) != str(
                cloud.machine_ids[0]
            ):
                continue
            try:
                ts = parse_maro_timestamp(
                    shot.get("date") or shot.get("timestamp"), shot.get("diaryId")
                )
            except (OverflowError, ValueError):
                continue
            if not ts:
                continue
            local = dt_util.as_local(ts)
            if 0 < (today - local.date()).days <= HISTORY_DAYS and 4 <= local.hour < 14:
                key, minute = local.date().isoformat(), local.hour * 60 + local.minute
                samples[key] = min(minute, samples.get(key, minute))
        if samples and cloud.total_shots_library > len(shots):
            samples.pop(min(samples))
        return samples

    async def configure(self, action: str, revision: str, settings: dict | None) -> None:
        async with self.lock:
            if not self.active or not self._same_device(self.data["device"]):
                raise HomeAssistantError("Machine changed")
            if action != "disable" and revision != self.data["revision"]:
                raise HomeAssistantError("Plan changed. Refresh before saving.")
            data = {**self.data, "revision": uuid4().hex}
            if action == "save":
                cfg = validate_settings(settings)
                if cfg["learn"] and data["allow_seed"] and not data["samples"]:
                    data["samples"] = self._seed(dt_util.now().date())
                    data["seeded"] = list(data["samples"])
                    data["allow_seed"] = False
                data["settings"] = cfg
                # Editing a plan can never arm it, even when switching to a fixed time.
                data["enabled"] = False
            elif action == "enable":
                data["enabled"] = True
            elif action == "disable":
                data["enabled"] = False
            elif action == "reset":
                # Clearing history is permanent even after re-enabling learning or
                # reconnecting the cloud. Ignore brews started before the reset.
                data.update(enabled=False, samples={}, seeded=[], allow_seed=False)
                self.started = None
            else:
                raise ValueError
            await self._save(data)

    @callback
    def _brew(self, event: str, payload: dict) -> None:
        if event == "brew_started":
            self.started = dt_util.now()
            if 4 <= self.started.hour < 14:
                self.brew_day = self.started.date()
        elif event == "brew_completed":
            started, self.started = self.started, None
            if started and self.active and (self.data["enabled"] or self.data["settings"]["learn"]):
                self.entry.async_create_task(
                    self.hass, self._record(started, self.data["revision"]), "MARO first shot"
                )

    async def _record(self, started: datetime, revision: str | None = None) -> None:
        async with self.lock:
            cfg = self.data["settings"]
            day = started.date()
            if (
                not self.active
                or (revision is not None and revision != self.data["revision"])
                or not 4 <= started.hour < 14
                or self.data["brewed"] == day.isoformat()
            ):
                return
            data = {**self.data, "brewed": day.isoformat()}
            if cfg["learn"] and not self._guard(cfg, day, learning=True):
                cutoff = (day - timedelta(days=HISTORY_DAYS)).isoformat()
                data["samples"] = {d: t for d, t in data["samples"].items() if d >= cutoff}
                data["samples"][day.isoformat()] = started.hour * 60 + started.minute
                data["seeded"] = [d for d in data["seeded"] if d >= cutoff]
            await self._save(data)

    async def _tick(self, scheduled: datetime) -> None:
        now = dt_util.now()
        if (
            not self.active
            or not self.data["enabled"]
            or now.second >= 30
            or scheduled.replace(second=0, microsecond=0) != now.replace(second=0, microsecond=0)
        ):
            return
        day, time = now.date().isoformat(), now.strftime("%H:%M")
        revision = self.data["revision"]
        async with self.lock:
            if (
                revision != self.data["revision"]
                or (self.data["last"] or {}).get("day") == day
                or self._plan(now.date(), now.date())["time"] != time
            ):
                return
            last = {"day": day, "time": time, "result": self._blocked(now) or "reserved"}
            # Reserve the date durably before network I/O, including skipped dates.
            await self._save({**self.data, "last": last})
        if last["result"] != "reserved":
            return

        def still_due() -> bool:
            current = dt_util.now()
            return (
                not self.lock.locked()
                and self.data["revision"] == revision
                and current.date() == now.date()
                and current.strftime("%H:%M") == time
                and self._blocked(current) is None
            )

        try:
            result = await self.local.async_send_action(
                LOCAL_ACTION_PREHEAT, morning_guard=still_due
            )
            outcome = "sent" if result is not None else "skipped"
        except (MaroLocalApiError, HomeAssistantError, TimeoutError):
            outcome = "failed"
            _LOGGER.warning("MARO morning preheat failed, no automatic retry")
        if self.active:
            async with self.lock:
                await self._save({**self.data, "last": {**last, "result": outcome}})
