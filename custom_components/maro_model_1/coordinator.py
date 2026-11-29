"""Multi-tier DataUpdateCoordinator for MARO Model 1."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .analytics import (
    ShotAnalytics,
    analyze_shot,
    extract_latest_changelog_version,
    parse_maro_timestamp,
)
from .api import MaroApiAuthError, MaroApiClient, MaroApiError
from .auth import AccountClaims, MaroAuthClient
from .const import (
    CONF_BACKFLUSH_THRESHOLD,
    CONF_DESCALE_THRESHOLD,
    CONF_DISPLAY_NAME,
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
    EVENT_NEW_SHOT,
    RECENT_SHOTS_LIMIT,
    SHOT_DETAIL_CACHE_SIZE,
    SLOW_TIER_INTERVAL,
    UI_MODE_LABELS,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class MaroCoordinatorData:
    """Snapshot of all MARO Cloud state managed by the coordinator."""

    claims: AccountClaims = field(default_factory=AccountClaims)
    display_name: str = ""
    machine_ids: list[str] = field(default_factory=list)
    machine_stats: dict[str, dict[str, Any]] = field(default_factory=dict)
    latest_shot: dict[str, Any] | None = None
    latest_shot_analytics: ShotAnalytics | None = None
    latest_shot_timestamp: datetime | None = None
    recent_shots: list[dict[str, Any]] = field(default_factory=list)
    total_shots_library: int = 0
    shot_stats: dict[str, Any] = field(default_factory=dict)
    maro_year: dict[str, Any] | None = None
    coffees: list[dict[str, Any]] = field(default_factory=list)
    roasters: list[dict[str, Any]] = field(default_factory=list)
    changelog: list[str] = field(default_factory=list)
    home_changelog: list[str] = field(default_factory=list)
    latest_changelog_version: str | None = None
    latest_changelog_notes: str = ""
    events: list[dict[str, Any]] = field(default_factory=list)
    latest_video: dict[str, Any] | None = None
    forum_posts: list[dict[str, Any]] = field(default_factory=list)


class MaroDataUpdateCoordinator(DataUpdateCoordinator[MaroCoordinatorData]):
    """Coordinate multi-tier polling, caching, and write synchronization for MARO Model 1."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        auth: MaroAuthClient,
        api: MaroApiClient,
    ) -> None:
        """Initialize the coordinator."""
        scan_interval = int(
            config_entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN}_{config_entry.entry_id}",
            update_interval=timedelta(seconds=scan_interval),
        )
        self.auth = auth
        self.api = api

        self._stats_interval_s = int(
            config_entry.options.get(CONF_STATS_SCAN_INTERVAL, DEFAULT_STATS_SCAN_INTERVAL)
        )
        self._last_medium_update: float = 0.0
        self._last_slow_update: float = 0.0
        self._last_seen_shot_id: str | None = None
        self._initialized: bool = False
        self._force_next_refresh: bool = False
        self._display_name_override: str | None = config_entry.data.get(CONF_DISPLAY_NAME) or None
        self._selected_shot_id: str | None = None

        # Runtime maintenance thresholds (updatable via Number entities or Options)
        self.backflush_threshold: int = int(
            config_entry.options.get(CONF_BACKFLUSH_THRESHOLD, DEFAULT_BACKFLUSH_THRESHOLD)
        )
        self.descale_threshold: int = int(
            config_entry.options.get(CONF_DESCALE_THRESHOLD, DEFAULT_DESCALE_THRESHOLD)
        )

        # In-memory LRU caches so 10 Hz curves never bloat HA Recorder DB
        self._shot_detail_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._profile_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()

    @property
    def smart_plug_switch_entity(self) -> str | None:
        """Return optional user-configured smart plug switch entity ID."""
        return self.config_entry.options.get(CONF_SMART_PLUG_SWITCH)

    @property
    def smart_plug_power_entity(self) -> str | None:
        """Return optional user-configured smart plug power sensor entity ID."""
        return self.config_entry.options.get(CONF_SMART_PLUG_POWER)

    @property
    def selected_shot_id(self) -> str | None:
        """Return currently selected shot ID (defaults to latest shot)."""
        if self._selected_shot_id:
            return self._selected_shot_id
        if self.data and self.data.latest_shot:
            return self.data.latest_shot.get("shotId")
        return None

    def set_selected_shot_id(self, shot_id: str | None) -> None:
        """Set the currently inspected shot ID and notify listeners."""
        self._selected_shot_id = shot_id
        self.async_update_listeners()

    def set_display_name_local(self, new_name: str) -> None:
        """Immediately reflect a display name change in coordinator data."""
        self._display_name_override = new_name
        if self.data:
            self.data.display_name = new_name
            self.async_update_listeners()

    async def async_force_refresh(
        self,
        *,
        include_medium: bool = True,
        include_slow: bool = False,
    ) -> None:
        """Force an immediate non-debounced refresh with x-force-refresh: true."""
        self._force_next_refresh = True
        if include_medium:
            self._last_medium_update = 0.0
        if include_slow:
            self._last_slow_update = 0.0
        await self.async_refresh()

    async def async_get_shot_detail_cached(
        self,
        shot_id: str,
        *,
        shared: bool = False,
        force: bool = False,
    ) -> dict[str, Any]:
        """Fetch full 10 Hz shot data with LRU caching."""
        # Fast path: latest shot already includes full curves
        if (
            not force
            and self.data
            and self.data.latest_shot
            and self.data.latest_shot.get("shotId") == shot_id
            and self.data.latest_shot.get("pressure")
        ):
            return self.data.latest_shot

        cache_key = f"{'shared:' if shared else ''}{shot_id}"
        if not force and cache_key in self._shot_detail_cache:
            self._shot_detail_cache.move_to_end(cache_key)
            return self._shot_detail_cache[cache_key]

        detail = (
            await self.api.async_get_shared_shot(shot_id)
            if shared
            else await self.api.async_get_shot_detail(shot_id)
        )
        if detail:
            self._shot_detail_cache[cache_key] = detail
            self._shot_detail_cache.move_to_end(cache_key)
            while len(self._shot_detail_cache) > SHOT_DETAIL_CACHE_SIZE:
                self._shot_detail_cache.popitem(last=False)
        return detail

    async def async_get_profile_cached(self, shot_id: str, *, force: bool = False) -> dict[str, Any]:
        """Fetch recipe/profile template with LRU caching."""
        if not force and shot_id in self._profile_cache:
            self._profile_cache.move_to_end(shot_id)
            return self._profile_cache[shot_id]
        profile = await self.api.async_get_profile_template(shot_id)
        if profile:
            self._profile_cache[shot_id] = profile
            self._profile_cache.move_to_end(shot_id)
            while len(self._profile_cache) > SHOT_DETAIL_CACHE_SIZE:
                self._profile_cache.popitem(last=False)
        return profile

    def invalidate_shot_cache(self, shot_id: str) -> None:
        """Remove a shot from local detail caches (e.g. after delete/share change)."""
        self._shot_detail_cache.pop(shot_id, None)
        self._shot_detail_cache.pop(f"shared:{shot_id}", None)
        self._profile_cache.pop(shot_id, None)

    async def _async_update_data(self) -> MaroCoordinatorData:
        """Fetch latest data across fast, medium, and slow polling tiers."""
        prev = self.data or MaroCoordinatorData()
        force = self._force_next_refresh
        self._force_next_refresh = False
        now = time.monotonic()

        try:
            claims = self.auth.claims
            stats_list = await self.api.async_get_stats()
            latest_shot = await self.api.async_get_latest_shot(force_refresh=force)
            shots_page = await self.api.async_get_shots_list(
                page=1,
                page_size=RECENT_SHOTS_LIMIT,
                force_refresh=force,
            )
        except MaroApiAuthError as err:
            raise ConfigEntryAuthFailed(f"MARO Home authentication failed: {err}") from err
        except MaroApiError as err:
            raise UpdateFailed(f"Error communicating with MARO Home API: {err}") from err

        # Build machine map preserving order from claims + stats
        machine_ids: list[str] = list(claims.machine_ids)
        for stored_mid in self.config_entry.data.get(CONF_MACHINE_IDS, []):
            if stored_mid and stored_mid not in machine_ids:
                machine_ids.append(stored_mid)

        machine_stats: dict[str, dict[str, Any]] = {}
        for idx, entry in enumerate(stats_list):
            mid = str(entry.get("machineId") or "").strip()
            if not mid and idx < len(machine_ids):
                mid = machine_ids[idx]
            if not mid:
                mid = f"model1_{idx + 1}"
            if mid not in machine_ids:
                machine_ids.append(mid)
            machine_stats[mid] = entry

        recent_shots: list[dict[str, Any]] = shots_page.get("shots", [])
        total_shots_library = int(shots_page.get("totalCount") or len(recent_shots))

        # Reconcile markedAsRecipe & shared onto latest_shot (shots/latest omits markedAsRecipe)
        if latest_shot:
            latest_id = latest_shot.get("shotId")
            for listed in recent_shots:
                if listed.get("shotId") == latest_id:
                    if "markedAsRecipe" in listed and "markedAsRecipe" not in latest_shot:
                        latest_shot["markedAsRecipe"] = bool(listed["markedAsRecipe"])
                    if "shared" in listed and "shared" not in latest_shot:
                        latest_shot["shared"] = bool(listed["shared"])
                    break
            latest_shot.setdefault("markedAsRecipe", False)
            latest_shot.setdefault("shared", False)

        # Compute shot analytics & timestamp
        latest_analytics: ShotAnalytics | None = analyze_shot(latest_shot) if latest_shot else None
        latest_ts = (
            parse_maro_timestamp(latest_shot.get("date"), latest_shot.get("diaryId"))
            if latest_shot
            else None
        )

        # Detect newly recorded shot and fire HA event
        new_shot_detected = False
        current_shot_id = latest_shot.get("shotId") if latest_shot else None
        if current_shot_id:
            if self._initialized and self._last_seen_shot_id and current_shot_id != self._last_seen_shot_id:
                new_shot_detected = True
                self._fire_new_shot_event(latest_shot, latest_analytics)
            self._last_seen_shot_id = current_shot_id

        # Medium tier: 30-day shotStat (refresh on initial load, interval, force, or new shot)
        shot_stats = prev.shot_stats
        if (
            not self._initialized
            or force
            or new_shot_detected
            or (now - self._last_medium_update) >= self._stats_interval_s
        ):
            try:
                shot_stats = await self.api.async_get_shot_stats(force_refresh=force or new_shot_detected)
                self._last_medium_update = now
            except MaroApiAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except MaroApiError as err:
                _LOGGER.warning("Failed to refresh MARO /api/v1/shotStat: %s", err)

        # Slow tier: coffees, roasters, changelog, events, video, forum, yourMaroYear
        maro_year = prev.maro_year
        coffees = prev.coffees
        roasters = prev.roasters
        changelog = prev.changelog
        home_changelog = prev.home_changelog
        latest_cl_ver = prev.latest_changelog_version
        latest_cl_notes = prev.latest_changelog_notes
        events = prev.events
        latest_video = prev.latest_video
        forum_posts = prev.forum_posts

        if (now - self._last_slow_update) >= SLOW_TIER_INTERVAL.total_seconds() or not self._initialized:
            slow_results = await self._async_fetch_slow_tier()
            maro_year = slow_results.get("maro_year", maro_year)
            coffees = slow_results.get("coffees", coffees)
            roasters = slow_results.get("roasters", roasters)
            changelog = slow_results.get("changelog", changelog)
            home_changelog = slow_results.get("home_changelog", home_changelog)
            latest_cl_ver, latest_cl_notes = extract_latest_changelog_version(changelog)
            events = slow_results.get("events", events)
            latest_video = slow_results.get("latest_video", latest_video)
            forum_posts = slow_results.get("forum_posts", forum_posts)
            self._last_slow_update = now

        self._initialized = True

        display_name = (
            self._display_name_override
            or claims.display_name
            or self.config_entry.data.get(CONF_DISPLAY_NAME, "")
        )

        return MaroCoordinatorData(
            claims=claims,
            display_name=display_name,
            machine_ids=machine_ids,
            machine_stats=machine_stats,
            latest_shot=latest_shot,
            latest_shot_analytics=latest_analytics,
            latest_shot_timestamp=latest_ts,
            recent_shots=recent_shots,
            total_shots_library=total_shots_library,
            shot_stats=shot_stats,
            maro_year=maro_year,
            coffees=coffees,
            roasters=roasters,
            changelog=changelog,
            home_changelog=home_changelog,
            latest_changelog_version=latest_cl_ver,
            latest_changelog_notes=latest_cl_notes,
            events=events,
            latest_video=latest_video,
            forum_posts=forum_posts,
        )

    async def _async_fetch_slow_tier(self) -> dict[str, Any]:
        """Fetch slow-changing catalog & community endpoints without failing the main update."""
        result: dict[str, Any] = {}
        tasks = {
            "maro_year": self.api.async_get_maro_year,
            "coffees": self.api.async_get_coffees,
            "roasters": self.api.async_get_roasters,
            "changelog": self.api.async_get_changelog,
            "home_changelog": self.api.async_get_home_changelog,
            "events": self.api.async_get_events,
            "latest_video": self.api.async_get_latest_video,
            "forum_posts": self.api.async_get_forum_posts,
        }
        for key, coro_fn in tasks.items():
            try:
                result[key] = await coro_fn()
            except MaroApiError as err:
                _LOGGER.debug("Slow-tier MARO fetch '%s' skipped: %s", key, err)
        return result

    def _fire_new_shot_event(
        self,
        shot: dict[str, Any] | None,
        analytics: ShotAnalytics | None,
    ) -> None:
        """Fire `maro_model_1_new_shot` on the HA event bus for automations & blueprints."""
        if not shot:
            return
        shot_id = str(shot.get("shotId") or "")
        roaster = (shot.get("roaster") or {}).get("name") if isinstance(shot.get("roaster"), dict) else ""
        coffee = (shot.get("coffee") or {}).get("name") if isinstance(shot.get("coffee"), dict) else ""
        profile = (shot.get("profile") or {}).get("name") if isinstance(shot.get("profile"), dict) else ""
        ui_mode = UI_MODE_LABELS.get(int(shot.get("ui_mode", 0)), "explorer")

        raw_dose = shot.get("dose")
        raw_yield = shot.get("yield")
        raw_duration = shot.get("duration")
        payload: dict[str, Any] = {
            "entry_id": self.config_entry.entry_id,
            "shot_id": shot_id,
            "machine_id": shot.get("machineId", ""),
            "roaster": roaster or "",
            "coffee": coffee or "",
            "profile": profile or "",
            "ui_mode": ui_mode,
            "dose_g": raw_dose if raw_dose is not None else (analytics.dose_g if analytics else None),
            "yield_g": raw_yield if raw_yield is not None else (analytics.yield_g if analytics else None),
            "duration_s": raw_duration if raw_duration is not None else (analytics.duration_s if analytics else None),
            "brew_temp_c": shot.get("brew_temp"),
            "grind_size": shot.get("grind_size"),
            "share_url": self.api.build_share_url(shot_id) if shot.get("shared") and shot_id else None,
        }
        if analytics:
            payload.update(
                {
                    "brew_ratio": analytics.brew_ratio,
                    "ratio_category": analytics.ratio_category,
                    "first_drip_s": analytics.first_drip_s,
                    "peak_pressure_bar": analytics.peak_pressure_bar,
                    "peak_flow_gs": analytics.peak_flow_gs,
                    "grind_feedback": analytics.grind_feedback_label,
                    "grind_feedback_score": analytics.grind_feedback_score,
                    "channeling_score": analytics.channeling_score,
                    "channeling_level": analytics.channeling_level,
                    "channeling_suspected": analytics.channeling_suspected,
                    "target_match": analytics.target_match,
                    "summary_de": analytics.summary_de,
                    "summary_en": analytics.summary_en,
                }
            )
        _LOGGER.debug("Firing %s for shot %s", EVENT_NEW_SHOT, shot_id)
        self.hass.bus.async_fire(EVENT_NEW_SHOT, payload)

    def get_today_stats(self) -> tuple[int, float, float]:
        """Extract today's (shots, dose_g, yield_ml) from shotStat.daily."""
        if not self.data or not self.data.shot_stats:
            return 0, 0.0, 0.0
        today_str = dt_util.now().date().isoformat()
        for row in self.data.shot_stats.get("daily") or []:
            if isinstance(row, dict) and str(row.get("date", "")).startswith(today_str):
                return (
                    int(row.get("recordCount") or 0),
                    round(float(row.get("totalDose") or 0.0), 1),
                    round(float(row.get("totalOutput") or 0.0), 1),
                )
        return 0, 0.0, 0.0

    def get_30d_totals(self) -> tuple[int, float, float]:
        """Aggregate total (shots, dose_g, yield_ml) across shotStat.daily."""
        if not self.data or not self.data.shot_stats:
            return 0, 0.0, 0.0
        shots = 0
        dose = 0.0
        output = 0.0
        for row in self.data.shot_stats.get("daily") or []:
            if isinstance(row, dict):
                shots += int(row.get("recordCount") or 0)
                dose += float(row.get("totalDose") or 0.0)
                output += float(row.get("totalOutput") or 0.0)
        return shots, round(dose, 1), round(output, 1)

    def get_top_rankings(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Return (roasters, coffees, profiles) count lists from shotStat.coffee."""
        if not self.data or not self.data.shot_stats:
            return [], [], []
        coffee_arr = self.data.shot_stats.get("coffee")
        if not isinstance(coffee_arr, list) or not coffee_arr or not isinstance(coffee_arr[0], dict):
            return [], [], []
        bucket = coffee_arr[0]
        return (
            list(bucket.get("roasterCounts") or []),
            list(bucket.get("coffeeCounts") or []),
            list(bucket.get("profileCounts") or []),
        )
