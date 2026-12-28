"""Sensor platform for MARO Model 1."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    RestoreSensor,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfMass,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import MaroConfigEntry
from .analytics import strip_html
from .const import (
    CHANNELING_LEVELS,
    FLOW_CATEGORIES,
    GRIND_FEEDBACK_OPTIONS,
    LOCAL_MACHINE_STATUSES,
    LOCAL_PROFILE_MODES,
    RATIO_CATEGORIES,
    TARGET_MATCH_LEVELS,
    UI_MODE_LABELS,
    ui_mode_label,
)
from .coordinator import MaroDataUpdateCoordinator, MaroLocalData
from .entity import (
    MaroBaseEntity,
    MaroLocalEntity,
    MaroMachineEntity,
    async_when_heaters_reported,
    effective_machine_ids,
)

PARALLEL_UPDATES = 0


def _nested_name(obj: Any) -> str | None:
    if isinstance(obj, dict):
        name = obj.get("name")
        return str(name).strip() if name else None
    if isinstance(obj, str) and obj.strip():
        return obj.strip()
    return None


@dataclass(frozen=True, kw_only=True)
class MaroLocalSensorDescription(SensorEntityDescription):
    """Describe a Firmware 2.2+ local REST API sensor (icons driven by icons.json)."""

    value_fn: Callable[[MaroLocalData], Any]
    attr_fn: Callable[[MaroLocalData, MaroDataUpdateCoordinator], dict[str, Any]] | None = None


LOCAL_FIRMWARE_SENSORS = (
    MaroLocalSensorDescription(
        key="local_app_version",
        translation_key="local_app_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.firmware.get("app_version"),
    ),
    MaroLocalSensorDescription(
        key="local_os_version",
        translation_key="local_os_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.firmware.get("os_version"),
    ),
    MaroLocalSensorDescription(
        key="local_update_state",
        translation_key="local_update_state",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.ENUM,
        options=["idle", "downloading", "ready", "installing"],
        value_fn=lambda d: d.firmware.get("update_state"),
    ),
)

LOCAL_PREHEAT_PROGRESS_SENSOR = MaroLocalSensorDescription(
    key="preheat_progress",
    translation_key="preheat_progress",
    native_unit_of_measurement=PERCENTAGE,
    state_class=SensorStateClass.MEASUREMENT,
    value_fn=lambda d: d.machine.preheat_percent if d.machine else None,
)

LOCAL_SENSORS: tuple[MaroLocalSensorDescription, ...] = (
    MaroLocalSensorDescription(
        key="machine_status",
        translation_key="machine_status",
        device_class=SensorDeviceClass.ENUM,
        options=list(LOCAL_MACHINE_STATUSES),
        value_fn=lambda d: d.status if d.status in LOCAL_MACHINE_STATUSES else None,
        attr_fn=lambda d, h: {
            **h.local_coordinator.connection_details,
            "is_awake": d.is_awake,
            "is_ready": d.is_ready,
            "is_busy": d.is_busy,
            "can_control": d.can_control,
            "host": h.local_host,
            "last_status_change": d.last_status_change.isoformat()
            if d.last_status_change
            else None,
        },
    ),
    MaroLocalSensorDescription(
        key="active_profile",
        translation_key="active_profile",
        value_fn=lambda d: d.active_profile.name if d.active_profile else None,
        attr_fn=lambda d, _: {
            "profile_id": d.active_profile_id,
            "roaster": d.active_profile.roaster if d.active_profile else None,
            "coffee": d.active_profile.coffee if d.active_profile else None,
            "mode": d.active_profile.mode if d.active_profile else None,
            "profile_count": len(d.profiles),
        },
    ),
    MaroLocalSensorDescription(
        key="active_coffee",
        translation_key="active_coffee",
        value_fn=lambda d: d.active_profile.coffee if d.active_profile else None,
        attr_fn=lambda d, _: {
            "roaster": d.active_profile.roaster if d.active_profile else None,
            "profile_id": d.active_profile_id,
            "profile_name": d.active_profile.name if d.active_profile else None,
            "mode": d.active_profile.mode if d.active_profile else None,
        },
    ),
    MaroLocalSensorDescription(
        key="active_roaster",
        translation_key="active_roaster",
        value_fn=lambda d: d.active_profile.roaster if d.active_profile else None,
    ),
    MaroLocalSensorDescription(
        key="active_mode",
        translation_key="active_mode",
        device_class=SensorDeviceClass.ENUM,
        options=list(LOCAL_PROFILE_MODES),
        # Newer firmware may add modes. An unlisted value would stop the whole update.
        value_fn=lambda d: d.active_profile.mode
        if d.active_profile and d.active_profile.mode in LOCAL_PROFILE_MODES
        else None,
    ),
)


@dataclass(frozen=True, kw_only=True)
class MaroMachineSensorDescription(SensorEntityDescription):
    """Describe a per-machine MARO Model 1 sensor."""

    value_fn: Callable[[dict[str, Any]], Any]
    attr_fn: Callable[[dict[str, Any], MaroDataUpdateCoordinator], dict[str, Any]] | None = None
    optional_field: str | None = None


@dataclass(frozen=True, kw_only=True)
class MaroAccountSensorDescription(SensorEntityDescription):
    """Describe an account/shot/statistics MARO sensor."""

    value_fn: Callable[[MaroDataUpdateCoordinator], Any]
    attr_fn: Callable[[MaroDataUpdateCoordinator], dict[str, Any]] | None = None


MACHINE_SENSORS: tuple[MaroMachineSensorDescription, ...] = (
    MaroMachineSensorDescription(
        key="shots_total",
        translation_key="shots_total",
        icon="mdi:coffee",
        native_unit_of_measurement="shots",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: int(s["shots_since_reset"]) if s.get("shots_since_reset") is not None else None,
    ),
    MaroMachineSensorDescription(
        key="shots_since_backflush",
        translation_key="shots_since_backflush",
        icon="mdi:shimmer",
        native_unit_of_measurement="shots",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: int(s["shots_since_backflush"]) if s.get("shots_since_backflush") is not None else None,
        attr_fn=lambda s, c: {
            "threshold": c.backflush_threshold,
            "remaining": max(0, c.backflush_threshold - int(s.get("shots_since_backflush") or 0)),
            "progress_pct": min(
                100,
                round(int(s.get("shots_since_backflush") or 0) / max(1, c.backflush_threshold) * 100, 1),
            ),
        },
    ),
    MaroMachineSensorDescription(
        key="shots_since_descale",
        translation_key="shots_since_descale",
        icon="mdi:water-alert",
        native_unit_of_measurement="shots",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: int(s["shots_since_descale"]) if s.get("shots_since_descale") is not None else None,
        attr_fn=lambda s, c: {
            "threshold": c.descale_threshold,
            "remaining": max(0, c.descale_threshold - int(s.get("shots_since_descale") or 0)),
            "progress_pct": min(
                100,
                round(int(s.get("shots_since_descale") or 0) / max(1, c.descale_threshold) * 100, 1),
            ),
        },
    ),
    MaroMachineSensorDescription(
        key="water_used_total",
        translation_key="water_used_total",
        icon="mdi:water",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        value_fn=lambda s: round(float(s["water_used_since_reset"]) / 1000.0, 3)
        if s.get("water_used_since_reset") is not None
        else None,
    ),
    MaroMachineSensorDescription(
        key="water_used_since_descale",
        translation_key="water_used_since_descale",
        icon="mdi:water-check",
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        optional_field="water_used_since_descale",
        value_fn=lambda s: round(float(s["water_used_since_descale"]) / 1000.0, 3)
        if s.get("water_used_since_descale") is not None
        else None,
    ),
    MaroMachineSensorDescription(
        key="shots_water_volume",
        translation_key="shots_water_volume",
        icon="mdi:cup-water",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        optional_field="shots_volume",
        value_fn=lambda s: round(float(s["shots_volume"]) / 1000.0, 3)
        if s.get("shots_volume") is not None
        else None,
    ),
    MaroMachineSensorDescription(
        key="hotwater_volume",
        translation_key="hotwater_volume",
        icon="mdi:kettle-steam",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        optional_field="hotwater_volume",
        value_fn=lambda s: round(float(s["hotwater_volume"]) / 1000.0, 3)
        if s.get("hotwater_volume") is not None
        else None,
    ),
    MaroMachineSensorDescription(
        key="energy_used_total",
        translation_key="energy_used_total",
        icon="mdi:lightning-bolt",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        value_fn=lambda s: round(float(s["energy_used_since_reset"]) / 3_600_000.0, 4)
        if s.get("energy_used_since_reset") is not None
        else None,
    ),
    MaroMachineSensorDescription(
        key="on_time_total",
        translation_key="on_time_total",
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        value_fn=lambda s: round(float(s["on_time_since_reset"]) / 3600.0, 2)
        if s.get("on_time_since_reset") is not None
        else None,
        attr_fn=lambda s, _: {
            "seconds": round(float(s.get("on_time_since_reset") or 0), 1),
            "days": round(float(s.get("on_time_since_reset") or 0) / 86400.0, 2),
        },
    ),
    MaroMachineSensorDescription(
        key="steam_time_total",
        translation_key="steam_time_total",
        icon="mdi:weather-fog",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        optional_field="steam_time",
        value_fn=lambda s: round(float(s["steam_time"]) / 60.0, 2)
        if s.get("steam_time") is not None
        else None,
    ),
    MaroMachineSensorDescription(
        key="firmware_version",
        translation_key="firmware_version",
        icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: str(s["version"]) if s.get("version") else None,
    ),
)


def _last_shot_label(c: MaroDataUpdateCoordinator) -> str | None:
    shot = c.data.latest_shot if c.data else None
    if not shot:
        return None
    roaster = _nested_name(shot.get("roaster"))
    coffee = _nested_name(shot.get("coffee"))
    if roaster and coffee:
        return f"{roaster} – {coffee}"
    return coffee or roaster or shot.get("shotId")


def _last_shot_attrs(c: MaroDataUpdateCoordinator) -> dict[str, Any]:
    shot = c.data.latest_shot if c.data else None
    if not shot:
        return {}
    shot_id = str(shot.get("shotId") or "")
    attrs: dict[str, Any] = {
        "shot_id": shot_id,
        "machine_id": shot.get("machineId"),
        "date": shot.get("date"),
        "roaster": _nested_name(shot.get("roaster")),
        "coffee": _nested_name(shot.get("coffee")),
        "profile": _nested_name(shot.get("profile")),
        "version": shot.get("version"),
        "ui_mode": ui_mode_label(shot.get("ui_mode")),
        "shared": bool(shot.get("shared")),
        "marked_as_recipe": bool(shot.get("markedAsRecipe")),
        "share_url": c.api.build_share_url(shot_id)
        if c.api is not None and shot.get("shared") and shot_id
        else None,
        "sample_count": len(shot.get("time") or []),
        "uses_bluetooth_scale": any((w or 0) > 0.3 for w in (shot.get("weight") or [])),
    }
    if c.data and c.data.latest_shot_analytics:
        ana = c.data.latest_shot_analytics
        attrs.update(
            {
                "brew_ratio": ana.brew_ratio,
                "ratio_category": ana.ratio_category,
                "grind_feedback": ana.grind_feedback_label,
                "channeling_score": ana.channeling_score,
                "channeling_level": ana.channeling_level,
                "summary_de": ana.summary_de,
                "summary_en": ana.summary_en,
            }
        )
    return attrs


def _top_item(items: list[dict[str, Any]]) -> tuple[str | None, dict[str, Any]]:
    if not items:
        return None, {}
    sorted_items = sorted(items, key=lambda x: int(x.get("usageCount") or 0), reverse=True)
    top = sorted_items[0]
    name = str(top.get("_id") or "").strip() or None
    top5 = [
        {
            "name": str(x.get("_id") or ""),
            "count": int(x.get("usageCount") or 0),
            **(
                {
                    "total_dose_g": round(float(x.get("totalDose") or 0), 1),
                    "avg_dose_g": round(
                        float(x.get("totalDose") or 0) / max(1, int(x.get("usageCount") or 1)), 1
                    ),
                }
                if "totalDose" in x
                else {}
            ),
        }
        for x in sorted_items[:5]
    ]
    return name, {"usage_count": int(top.get("usageCount") or 0), "top_5": top5}


ACCOUNT_SENSORS: tuple[MaroAccountSensorDescription, ...] = (
    # --- Latest Shot Metadata ---
    MaroAccountSensorDescription(
        key="last_shot",
        translation_key="last_shot",
        icon="mdi:coffee-maker",
        value_fn=_last_shot_label,
        attr_fn=_last_shot_attrs,
    ),
    MaroAccountSensorDescription(
        key="last_shot_roaster",
        translation_key="last_shot_roaster",
        icon="mdi:store",
        value_fn=lambda c: _nested_name(c.data.latest_shot.get("roaster"))
        if c.data and c.data.latest_shot
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_coffee",
        translation_key="last_shot_coffee",
        icon="mdi:seed",
        value_fn=lambda c: _nested_name(c.data.latest_shot.get("coffee"))
        if c.data and c.data.latest_shot
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_profile",
        translation_key="last_shot_profile",
        icon="mdi:chart-bell-curve-cumulative",
        value_fn=lambda c: _nested_name(c.data.latest_shot.get("profile"))
        if c.data and c.data.latest_shot
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_timestamp",
        translation_key="last_shot_timestamp",
        icon="mdi:clock-outline",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.data.latest_shot_timestamp if c.data else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_dose",
        translation_key="last_shot_dose",
        icon="mdi:scale",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda c: c.data.latest_shot_analytics.dose_g
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_yield",
        translation_key="last_shot_yield",
        icon="mdi:cup",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda c: c.data.latest_shot_analytics.yield_g
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_ratio",
        translation_key="last_shot_ratio",
        icon="mdi:scale-balance",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: c.data.latest_shot_analytics.brew_ratio
        if c.data and c.data.latest_shot_analytics
        else None,
        attr_fn=lambda c: {
            "formatted": f"1:{c.data.latest_shot_analytics.brew_ratio:.1f}"
            if c.data and c.data.latest_shot_analytics and c.data.latest_shot_analytics.brew_ratio
            else None,
            "category": c.data.latest_shot_analytics.ratio_category
            if c.data and c.data.latest_shot_analytics
            else None,
        },
    ),
    MaroAccountSensorDescription(
        key="last_shot_ratio_category",
        translation_key="last_shot_ratio_category",
        icon="mdi:coffee-outline",
        device_class=SensorDeviceClass.ENUM,
        options=RATIO_CATEGORIES,
        value_fn=lambda c: c.data.latest_shot_analytics.ratio_category
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_duration",
        translation_key="last_shot_duration",
        icon="mdi:timer",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda c: c.data.latest_shot_analytics.duration_s
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_brew_temp",
        translation_key="last_shot_brew_temp",
        icon="mdi:thermometer",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda c: float(c.data.latest_shot["brew_temp"])
        if c.data and c.data.latest_shot and c.data.latest_shot.get("brew_temp") is not None
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_grind_size",
        translation_key="last_shot_grind_size",
        icon="mdi:cog-outline",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda c: float(c.data.latest_shot["grind_size"])
        if c.data and c.data.latest_shot and c.data.latest_shot.get("grind_size") is not None
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_grind_feedback",
        translation_key="last_shot_grind_feedback",
        icon="mdi:tune-variant",
        device_class=SensorDeviceClass.ENUM,
        options=GRIND_FEEDBACK_OPTIONS,
        value_fn=lambda c: c.data.latest_shot_analytics.grind_feedback_label
        if c.data and c.data.latest_shot_analytics
        else None,
        attr_fn=lambda c: {
            "score": c.data.latest_shot_analytics.grind_feedback_score
            if c.data and c.data.latest_shot_analytics
            else None,
        },
    ),
    MaroAccountSensorDescription(
        key="last_shot_ui_mode",
        translation_key="last_shot_ui_mode",
        icon="mdi:speedometer",
        device_class=SensorDeviceClass.ENUM,
        options=list(UI_MODE_LABELS.values()),
        value_fn=lambda c: ui_mode_label(c.data.latest_shot.get("ui_mode"))
        if c.data and c.data.latest_shot
        else None,
    ),
    # --- Latest Shot Extraction Analytics ---
    MaroAccountSensorDescription(
        key="last_shot_peak_pressure",
        translation_key="last_shot_peak_pressure",
        icon="mdi:gauge",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.BAR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: c.data.latest_shot_analytics.peak_pressure_bar
        if c.data and c.data.latest_shot_analytics
        else None,
        attr_fn=lambda c: {
            "peak_time_s": c.data.latest_shot_analytics.peak_pressure_time_s,
            "shape": c.data.latest_shot_analytics.pressure_shape,
            "smoothness": c.data.latest_shot_analytics.pressure_smoothness,
        }
        if c.data and c.data.latest_shot_analytics
        else {},
    ),
    MaroAccountSensorDescription(
        key="last_shot_peak_flow",
        translation_key="last_shot_peak_flow",
        icon="mdi:waves",
        native_unit_of_measurement="g/s",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: c.data.latest_shot_analytics.peak_flow_gs
        if c.data and c.data.latest_shot_analytics
        else None,
        attr_fn=lambda c: {
            "peak_time_s": c.data.latest_shot_analytics.peak_flow_time_s,
            "flow_category": c.data.latest_shot_analytics.flow_category,
            "shape": c.data.latest_shot_analytics.flow_shape,
            "smoothness": c.data.latest_shot_analytics.flow_smoothness,
        }
        if c.data and c.data.latest_shot_analytics
        else {},
    ),
    MaroAccountSensorDescription(
        key="last_shot_flow_category",
        translation_key="last_shot_flow_category",
        icon="mdi:water-percent",
        device_class=SensorDeviceClass.ENUM,
        options=FLOW_CATEGORIES,
        value_fn=lambda c: c.data.latest_shot_analytics.flow_category
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_first_drip",
        translation_key="last_shot_first_drip",
        icon="mdi:water-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda c: c.data.latest_shot_analytics.first_drip_s
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_puck_resistance",
        translation_key="last_shot_puck_resistance",
        icon="mdi:omega",
        native_unit_of_measurement="bar·s/g",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda c: c.data.latest_shot_analytics.avg_puck_resistance
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_channeling_score",
        translation_key="last_shot_channeling_score",
        icon="mdi:chart-scatter-plot",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: c.data.latest_shot_analytics.channeling_score
        if c.data and c.data.latest_shot_analytics
        else None,
        attr_fn=lambda c: {
            "level": c.data.latest_shot_analytics.channeling_level,
            "suspected": c.data.latest_shot_analytics.channeling_suspected,
            "finish": c.data.latest_shot_analytics.finish,
        }
        if c.data and c.data.latest_shot_analytics
        else {},
    ),
    MaroAccountSensorDescription(
        key="last_shot_channeling_level",
        translation_key="last_shot_channeling_level",
        icon="mdi:alert-circle-check-outline",
        device_class=SensorDeviceClass.ENUM,
        options=CHANNELING_LEVELS,
        value_fn=lambda c: c.data.latest_shot_analytics.channeling_level
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_target_match",
        translation_key="last_shot_target_match",
        icon="mdi:bullseye-arrow",
        device_class=SensorDeviceClass.ENUM,
        options=TARGET_MATCH_LEVELS,
        value_fn=lambda c: c.data.latest_shot_analytics.target_match
        if c.data and c.data.latest_shot_analytics
        else None,
    ),
    MaroAccountSensorDescription(
        key="last_shot_share_url",
        translation_key="last_shot_share_url",
        icon="mdi:share-variant",
        value_fn=lambda c: (
            c.api.build_share_url(str(c.data.latest_shot["shotId"]))
            if c.api is not None
            and c.data
            and c.data.latest_shot
            and c.data.latest_shot.get("shared")
            and c.data.latest_shot.get("shotId")
            else None
        ),
    ),
    # --- Daily & 30-Day Consumption Statistics ---
    MaroAccountSensorDescription(
        key="shots_today",
        translation_key="shots_today",
        icon="mdi:coffee-to-go",
        native_unit_of_measurement="shots",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda c: c.get_today_stats()[0],
    ),
    MaroAccountSensorDescription(
        key="coffee_dose_today",
        translation_key="coffee_dose_today",
        icon="mdi:weight-gram",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        value_fn=lambda c: c.get_today_stats()[1],
    ),
    MaroAccountSensorDescription(
        key="espresso_yield_today",
        translation_key="espresso_yield_today",
        icon="mdi:cup-water",
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.MILLILITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        value_fn=lambda c: c.get_today_stats()[2],
    ),
    MaroAccountSensorDescription(
        key="shots_30d",
        translation_key="shots_30d",
        icon="mdi:calendar-month",
        native_unit_of_measurement="shots",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: c.get_30d_totals()[0],
    ),
    MaroAccountSensorDescription(
        key="coffee_dose_30d",
        translation_key="coffee_dose_30d",
        icon="mdi:sack",
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.GRAMS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda c: c.get_30d_totals()[1],
    ),
    MaroAccountSensorDescription(
        key="espresso_yield_30d",
        translation_key="espresso_yield_30d",
        icon="mdi:beaker-outline",
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.MILLILITERS,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=0,
        value_fn=lambda c: c.get_30d_totals()[2],
    ),
    MaroAccountSensorDescription(
        key="favorite_roaster_30d",
        translation_key="favorite_roaster_30d",
        icon="mdi:trophy-outline",
        value_fn=lambda c: _top_item(c.get_top_rankings()[0])[0],
        attr_fn=lambda c: _top_item(c.get_top_rankings()[0])[1],
    ),
    MaroAccountSensorDescription(
        key="favorite_coffee_30d",
        translation_key="favorite_coffee_30d",
        icon="mdi:star-outline",
        value_fn=lambda c: _top_item(c.get_top_rankings()[1])[0],
        attr_fn=lambda c: _top_item(c.get_top_rankings()[1])[1],
    ),
    MaroAccountSensorDescription(
        key="favorite_profile_30d",
        translation_key="favorite_profile_30d",
        icon="mdi:chart-timeline-variant",
        value_fn=lambda c: _top_item(c.get_top_rankings()[2])[0],
        attr_fn=lambda c: _top_item(c.get_top_rankings()[2])[1],
    ),
    MaroAccountSensorDescription(
        key="typical_first_shot",
        translation_key="typical_first_shot",
        value_fn=lambda c: (
            c.data.typical_first_shot.get("typical_time")
            if c.data and c.data.typical_first_shot
            else None
        ),
        attr_fn=lambda c: dict(c.data.typical_first_shot)
        if c.data and c.data.typical_first_shot
        else {},
    ),
    MaroAccountSensorDescription(
        key="shots_library_total",
        translation_key="shots_library_total",
        icon="mdi:database-outline",
        native_unit_of_measurement="shots",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.data.total_shots_library if c.data else 0,
    ),
    # --- MARO Cloud & Community ---
    MaroAccountSensorDescription(
        key="latest_video",
        translation_key="latest_video",
        icon="mdi:youtube",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: str(c.data.latest_video.get("title", ""))[:250]
        if c.data and c.data.latest_video
        else None,
        attr_fn=lambda c: {
            "url": c.data.latest_video.get("link"),
            "video_id": c.data.latest_video.get("videoId"),
            "published": c.data.latest_video.get("published"),
        }
        if c.data and c.data.latest_video
        else {},
    ),
    MaroAccountSensorDescription(
        key="latest_changelog",
        translation_key="latest_changelog",
        icon="mdi:newspaper-variant-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: c.data.latest_changelog_version
        or (
            strip_html(c.data.changelog[0]).splitlines()[0][:250]
            if c.data and c.data.changelog
            else None
        ),
        attr_fn=lambda c: {
            "release_notes": c.data.latest_changelog_notes[:1500]
            if c.data and c.data.latest_changelog_notes
            else None,
            "entries_count": len(c.data.changelog) if c.data else 0,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MaroConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MARO Model 1 sensors (local and/or cloud) from a config entry."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []

    if coordinator.local_enabled:
        for local_desc in LOCAL_SENSORS:
            entities.append(MaroLocalSensor(coordinator, local_desc))
        entities.append(MaroLocalBrewDurationSensor(coordinator))
        entities.append(MaroLocalShotCounterSensor(coordinator))
        local = coordinator.local_coordinator
        firmware_added = local.local_api.versioned is True

        @callback
        def _add_firmware_sensors() -> None:
            nonlocal firmware_added
            if not firmware_added and local.local_api.versioned is True:
                firmware_added = True
                async_add_entities(
                    [MaroLocalSensor(coordinator, desc) for desc in LOCAL_FIRMWARE_SENSORS]
                )

        if firmware_added:
            entities.extend(MaroLocalSensor(coordinator, desc) for desc in LOCAL_FIRMWARE_SENSORS)
        else:
            entry.async_on_unload(local.async_add_listener(_add_firmware_sensors))
        async_when_heaters_reported(
            coordinator,
            lambda: async_add_entities(
                [MaroLocalSensor(coordinator, LOCAL_PREHEAT_PROGRESS_SENSOR)]
            ),
        )

    added_machine_sensors: set[tuple[str, str]] = set()

    def _collect_machine_sensors() -> list[SensorEntity]:
        collected: list[SensorEntity] = []
        for machine_id in effective_machine_ids(coordinator):
            stats = coordinator.data.machine_stats.get(machine_id, {}) if coordinator.data else {}
            for desc in MACHINE_SENSORS:
                sensor_key = (machine_id, desc.key)
                if sensor_key in added_machine_sensors:
                    continue
                # Skip optional telemetry fields until reported by this firmware version
                if desc.optional_field and desc.optional_field not in stats:
                    continue
                added_machine_sensors.add(sensor_key)
                collected.append(MaroMachineSensor(coordinator, machine_id, desc))
        return collected

    if coordinator.cloud_configured:
        entities.extend(_collect_machine_sensors())

        for desc in ACCOUNT_SENSORS:
            entities.append(MaroAccountSensor(coordinator, desc))

    async_add_entities(entities)

    if coordinator.cloud_configured:

        @callback
        def _async_add_new_machines() -> None:
            new_entities = _collect_machine_sensors()
            if new_entities:
                async_add_entities(new_entities)

        entry.async_on_unload(coordinator.async_add_listener(_async_add_new_machines))


class MaroLocalBrewDurationSensor(MaroLocalEntity, RestoreSensor):
    """Keep the last completed brew duration even if the next brew is interrupted."""

    _attr_translation_key = "last_brew_duration"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "sensor_last_brew_duration")

    async def async_added_to_hass(self) -> None:
        """Restore the native value independent of the user's display unit."""
        await super().async_added_to_hass()
        saved = await self.async_get_last_sensor_data()
        if saved and saved.native_unit_of_measurement == UnitOfTime.SECONDS:
            self.coordinator.restore_brew_duration(saved.native_value)

    @property
    def native_value(self) -> float | None:
        """Return seconds for the latest completed brew."""
        return self.local_data.last_brew_duration if self.local_data is not None else None


class MaroLocalShotCounterSensor(MaroLocalEntity, RestoreSensor):
    """Persistent local shot counter derived from Firmware 2.2+ brewing transitions."""

    _attr_translation_key = "local_shots_total"
    _attr_native_unit_of_measurement = "shots"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, hub: MaroDataUpdateCoordinator) -> None:
        super().__init__(hub, "sensor_local_shots_total")
        self._base_count: int = 0
        self._last_session_count: int = 0

    async def async_added_to_hass(self) -> None:
        """Restore persisted local shot counter across HA restarts."""
        await super().async_added_to_hass()
        last_data = await self.async_get_last_sensor_data()
        if last_data and last_data.native_value is not None:
            try:
                self._base_count = max(0, int(float(last_data.native_value)))
            except (TypeError, ValueError):
                self._base_count = 0
        if self.local_data is not None:
            self._last_session_count = self.local_data.session_brew_count

    @property
    def native_value(self) -> int:
        session_brews = self.local_data.session_brew_count if self.local_data is not None else 0
        if session_brews >= self._last_session_count:
            self._base_count += session_brews - self._last_session_count
            self._last_session_count = session_brews
        return self._base_count


class MaroLocalSensor(MaroLocalEntity, SensorEntity):
    """Representation of a MARO Model 1 Firmware 2.2+ local REST API sensor."""

    entity_description: MaroLocalSensorDescription

    def __init__(
        self,
        hub: MaroDataUpdateCoordinator,
        description: MaroLocalSensorDescription,
    ) -> None:
        """Initialize the local sensor."""
        super().__init__(hub, f"sensor_{description.key}")
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return the local sensor value."""
        if self.local_data is None:
            return None
        return self.entity_description.value_fn(self.local_data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes."""
        if not self.entity_description.attr_fn or self.local_data is None:
            return None
        return self.entity_description.attr_fn(self.local_data, self._hub)


class MaroMachineSensor(MaroMachineEntity, SensorEntity):
    """Representation of a per-machine MARO Model 1 sensor."""

    entity_description: MaroMachineSensorDescription

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        machine_id: str,
        description: MaroMachineSensorDescription,
    ) -> None:
        """Initialize the machine sensor."""
        super().__init__(coordinator, machine_id, f"sensor_{description.key}")
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.machine_stats)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes."""
        if not self.entity_description.attr_fn:
            return None
        return self.entity_description.attr_fn(self.machine_stats, self.coordinator)


class MaroAccountSensor(MaroBaseEntity, SensorEntity):
    """Representation of an account/shot/statistics MARO sensor."""

    entity_description: MaroAccountSensorDescription

    def __init__(
        self,
        coordinator: MaroDataUpdateCoordinator,
        description: MaroAccountSensorDescription,
    ) -> None:
        """Initialize the account/shot sensor."""
        super().__init__(coordinator, f"sensor_{description.key}")
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return optional extra state attributes."""
        if not self.entity_description.attr_fn:
            return None
        return self.entity_description.attr_fn(self.coordinator)
