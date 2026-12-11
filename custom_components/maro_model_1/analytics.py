"""MARO Model 1 shot analytics, date parsing, and changelog version extraction.

Faithfully mirrors the extraction analysis algorithms from MARO Home (`chunk-QpO5es9k.js`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, tzinfo
import math
import re
from typing import Any

# Threshold constants directly aligned with MARO Home ShotNarrationService
_PEAK_SEARCH_START_S = 1.0
_FIRST_FLOW_THRESHOLD = 0.4
_FIRST_DRIP_DELTA = 0.3
_PRESSURE_DELTA_STABLE = 0.45
_FLOW_DELTA_STABLE = 0.35
_PRESSURE_VARIABLE_RANGE = 1.4
_FLOW_VARIABLE_RANGE = 1.2
_PRESSURE_RESIDUAL_MINOR = 0.14
_PRESSURE_RESIDUAL_OSCILLATING = 0.32
_FLOW_RESIDUAL_MINOR = 0.10
_FLOW_RESIDUAL_OSCILLATING = 0.24
_DELAYED_FLOW_RATIO = 0.12
_EARLY_PEAK_RATIO = 0.35
_LATE_PEAK_RATIO = 0.60
_ABRUPT_FINISH_DROP_RATIO = 0.45
_FADING_FINISH_DROP_RATIO = 0.22
_TURBO_MAX_DURATION_S = 16.0
_PRESSURE_CLOSE_DEV = 0.6
_PRESSURE_SLIGHT_DEV = 1.2
_FLOW_CLOSE_DEV = 0.6
_FLOW_SLIGHT_DEV = 1.2

_LEGACY_DATE_RE = re.compile(
    r"^\s*(\d{2})\.(\d{2})\.(\d{2,4})[\sT]+(\d{2}):(\d{2})(?::(\d{2}))?\s*$"
)
_VERSION_RE = re.compile(
    r"(?:version|v)\s*([0-9]+\.[0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class ShotAnalytics:
    """Computed espresso extraction metrics for a MARO Model 1 shot."""

    duration_s: float
    dose_g: float | None
    yield_g: float | None
    brew_ratio: float | None
    ratio_category: str | None
    first_drip_s: float | None
    peak_pressure_bar: float | None
    peak_pressure_time_s: float | None
    peak_flow_gs: float | None
    peak_flow_time_s: float | None
    flow_category: str | None
    avg_puck_resistance: float | None
    pressure_shape: str
    pressure_smoothness: str
    flow_shape: str
    flow_smoothness: str
    channeling_score: int
    channeling_level: str
    channeling_suspected: bool
    target_match: str | None
    finish: str
    grind_feedback_score: float | None
    grind_feedback_label: str | None
    headline_key: str
    summary_de: str
    summary_en: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize analytics to plain dictionary."""
        return asdict(self)


def parse_maro_timestamp(raw: Any, diary_id: Any = None) -> datetime | None:
    """Parse MARO shot timestamps (ISO-8601 with tz, exact UTC epoch diaryId, or 'DD.MM.YY HH:MM')."""
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=UTC)

    # 1. Prefer ISO-8601 when an explicit timezone/offset is included
    if isinstance(raw, str) and raw.strip():
        text = raw.strip()
        if "T" in text and (text.endswith("Z") or "+" in text[10:] or "-" in text[10:]):
            try:
                dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
                return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
            except ValueError:
                pass

    # 2. Prefer numeric diaryId (exact UTC Unix epoch from MARO) over naive local-time 'DD.MM.YY HH:MM'
    if isinstance(diary_id, (int, float)) and diary_id > 1_000_000_000:
        ts = float(diary_id)
        if ts > 1_000_000_000_000:
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=UTC)
        except (ValueError, OSError):
            pass

    if isinstance(raw, str) and raw.strip():
        text = raw.strip()
        # 3. Legacy MARO format: "27.11.26 09:53"
        m = _LEGACY_DATE_RE.match(text)
        if m:
            day, month, year_s, hour, minute, sec_s = m.groups()
            year = int(year_s)
            if year < 100:
                year += 2000
            sec = int(sec_s) if sec_s else 0
            try:
                return datetime(year, int(month), int(day), int(hour), int(minute), sec, tzinfo=UTC)
            except ValueError:
                pass

        # 4. Naive ISO-8601 fallback
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        except ValueError:
            pass

    return None


def classify_grind_feedback(score: Any) -> str | None:
    """Map numeric feedback_grind float to canonical MARO enum label."""
    if not isinstance(score, (int, float)) or not math.isfinite(score) or score <= 0:
        return None
    if score < 0.8:
        return "coarser"
    if score < 0.9:
        return "ok_coarser"
    if score <= 1.1:
        return "perfect"
    if score < 1.2:
        return "ok_finer"
    return "finer"


def _is_finite(val: Any) -> bool:
    return isinstance(val, (int, float)) and math.isfinite(val)


def _avg(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _smooth_series(values: list[float], radius: int = 2) -> list[float]:
    n = len(values)
    if n < 3:
        return list(values)
    out: list[float] = []
    for i in range(n):
        lo = max(0, i - radius)
        hi = min(n, i + radius + 1)
        out.append(_avg(values[lo:hi]))
    return out


def _get_peak(times: list[float], values: list[float]) -> tuple[float | None, float | None]:
    best_val: float | None = None
    best_time: float | None = None
    for t, v in zip(times, values, strict=False):
        if t < _PEAK_SEARCH_START_S:
            continue
        if best_val is None or v > best_val:
            best_val = v
            best_time = t
    if best_val is None and values:
        best_val = max(values)
        idx = values.index(best_val)
        best_time = times[idx] if idx < len(times) else 0.0
    return (round(best_val, 2) if best_val is not None else None), (
        round(best_time, 2) if best_time is not None else None
    )


def _get_segment(
    values: list[float],
    times: list[float],
    start_frac: float,
    end_frac: float,
) -> list[float]:
    if not times or not values:
        return []
    total = times[-1]
    if total <= 0:
        return []
    lo = total * start_frac
    hi = total * end_frac
    return [
        v
        for t, v in zip(times, values, strict=False)
        if t >= lo and (t < hi or end_frac >= 1.0)
    ]


def _classify_trend(values: list[float], delta_stable: float, var_range: float) -> str:
    if len(values) < 2:
        return "stable"
    delta = values[-1] - values[0]
    span = max(values) - min(values)
    if span >= var_range and abs(delta) <= delta_stable * 1.5:
        return "fluctuating"
    if abs(delta) <= delta_stable:
        return "stable"
    return "rising" if delta > 0 else "falling"


def _classify_smoothness(raw: list[float], smooth: list[float], minor: float, osc: float) -> str:
    if not raw or len(raw) != len(smooth):
        return "smooth"
    residual = _avg([abs(a - b) for a, b in zip(raw, smooth, strict=True)])
    if residual >= osc:
        return "oscillating"
    if residual >= minor:
        return "minor_fluctuations"
    return "smooth"


def _oscillation_score(raw: list[float], smooth: list[float], minor: float, osc: float) -> float:
    if not raw or len(raw) != len(smooth):
        return 0.0
    residual = _avg([abs(a - b) for a, b in zip(raw, smooth, strict=True)])
    if residual <= minor:
        return 0.0
    if residual >= osc:
        return 25.0
    return ((residual - minor) / (osc - minor)) * 25.0


def _divergence_score(flow: list[float], flow_smooth: list[float], times: list[float]) -> float:
    if not times or not flow:
        return 0.0
    total = times[-1]
    if total <= 0:
        return 0.0
    lo, hi = total * 0.2, total * 0.8
    count = 0
    spikes = 0
    for t, raw_f, sm_f in zip(times, flow, flow_smooth, strict=False):
        if lo <= t <= hi:
            count += 1
            if raw_f - sm_f > 0.3:
                spikes += 1
    return (spikes / count) * 50.0 if count > 0 else 0.0


def _score_to_channeling_label(score: int) -> str:
    if score <= 20:
        return "low"
    if score <= 50:
        return "moderate"
    if score <= 75:
        return "high"
    return "severe"


def _classify_ratio_category(ratio: float | None) -> str | None:
    if ratio is None:
        return None
    if ratio < 1.5:
        return "ristretto"
    if ratio < 2.5:
        return "normale"
    if ratio < 3.5:
        return "lungo"
    return "allonge"


def _classify_flow_category(peak_flow: float | None, duration_s: float) -> str | None:
    if peak_flow is None:
        return None
    if duration_s <= _TURBO_MAX_DURATION_S and peak_flow >= 3.0:
        return "turbo"
    if peak_flow <= 1.0:
        return "restricted"
    if peak_flow <= 2.0:
        return "typical"
    if peak_flow <= 3.0:
        return "strong"
    return "turbo"


def _find_first_drip(
    times: list[float],
    weight: list[float],
    volume: list[float],
    flow_smooth: list[float],
) -> float | None:
    # Prefer Bluetooth scale weight, fallback to virtual scale volume, then flow
    has_weight = any(w > _FIRST_DRIP_DELTA for w in weight)
    series = weight if has_weight else volume
    if any(v > _FIRST_DRIP_DELTA for v in series):
        for t, val in zip(times, series, strict=False):
            if val >= _FIRST_DRIP_DELTA:
                return round(t, 2)
    for t, f in zip(times, flow_smooth, strict=False):
        if f >= _FIRST_FLOW_THRESHOLD and t >= 0.5:
            return round(t, 2)
    return None


def _avg_target_deviation(actual: list[float], target: list[float]) -> float | None:
    if not actual or not target:
        return None
    diffs = [
        abs(a - t)
        for a, t in zip(actual, target, strict=False)
        if _is_finite(a) and _is_finite(t) and t >= 0
    ]
    return _avg(diffs) if diffs else None


def _classify_target_match(
    pressure: list[float],
    flow: list[float],
    p_target: list[float],
    f_target: list[float],
) -> str | None:
    p_dev = _avg_target_deviation(pressure, p_target)
    f_dev = _avg_target_deviation(flow, f_target)
    if p_dev is None and f_dev is None:
        return None

    levels: list[str] = []
    if p_dev is not None:
        if p_dev < _PRESSURE_CLOSE_DEV:
            levels.append("close")
        elif p_dev < _PRESSURE_SLIGHT_DEV:
            levels.append("slightly_off")
        else:
            levels.append("far_off")
    if f_dev is not None:
        if f_dev < _FLOW_CLOSE_DEV:
            levels.append("close")
        elif f_dev < _FLOW_SLIGHT_DEV:
            levels.append("slightly_off")
        else:
            levels.append("far_off")

    if "far_off" in levels:
        return "far_off"
    if "slightly_off" in levels:
        return "slightly_off"
    return "close"


def _classify_finish(
    p_smooth: list[float],
    f_smooth: list[float],
    times: list[float],
) -> str:
    p_mid = _avg(_get_segment(p_smooth, times, 0.65, 0.85))
    p_end = _avg(_get_segment(p_smooth, times, 0.85, 1.0))
    f_mid = _avg(_get_segment(f_smooth, times, 0.65, 0.85))
    f_end = _avg(_get_segment(f_smooth, times, 0.85, 1.0))
    p_drop = max(0.0, (p_mid - p_end) / p_mid) if p_mid > 0 else 0.0
    f_drop = max(0.0, (f_mid - f_end) / f_mid) if f_mid > 0 else 0.0
    drop = max(p_drop, f_drop)
    if drop >= _ABRUPT_FINISH_DROP_RATIO:
        return "abrupt"
    if drop >= _FADING_FINISH_DROP_RATIO:
        return "fading"
    return "smooth"


def _build_summaries(
    *,
    duration_s: float,
    yield_g: float | None,
    ratio: float | None,
    headline_key: str,
    grind_label: str | None,
    channeling_suspected: bool,
) -> tuple[str, str]:
    headlines_de = {
        "variable_extraction": "Instabile Extraktion — Channeling wahrscheinlich",
        "ristretto": "Ristretto — konzentriert und kompakt",
        "turbo_shot": "Turbo-Shot — schnell und offen",
        "delayed_flow": "Verlängerte Präinfusion",
        "early_pressure_peak": "Abfallendes Profil — Druck sinkt nach dem Peak",
        "gradual_build": "Rampe — Druck steigt langsam an",
        "steady_plateau": "Konstanter Druck",
        "balanced_extraction": "Ausgewogene Extraktion",
    }
    headlines_en = {
        "variable_extraction": "Variable extraction — channeling suspected",
        "ristretto": "Ristretto — concentrated and compact",
        "turbo_shot": "Turbo shot — fast and open",
        "delayed_flow": "Extended pre-infusion",
        "early_pressure_peak": "Declining profile — pressure drops after peak",
        "gradual_build": "Ramp — pressure builds gradually",
        "steady_plateau": "Steady pressure plateau",
        "balanced_extraction": "Balanced extraction",
    }
    grind_de = {
        "coarser": "Empfehlung: gröber mahlen.",
        "ok_coarser": "Empfehlung: etwas gröber mahlen.",
        "perfect": "Mahlgrad: perfekt getroffen!",
        "ok_finer": "Empfehlung: etwas feiner mahlen.",
        "finer": "Empfehlung: feiner mahlen.",
    }
    grind_en = {
        "coarser": "Recommendation: grind coarser.",
        "ok_coarser": "Recommendation: grind slightly coarser.",
        "perfect": "Grind size: spot on!",
        "ok_finer": "Recommendation: grind slightly finer.",
        "finer": "Recommendation: grind finer.",
    }

    parts_de = [headlines_de.get(headline_key, "Extraktion")]
    parts_en = [headlines_en.get(headline_key, "Extraction")]

    if yield_g is not None:
        ratio_txt = f" (1:{ratio:.1f})" if ratio is not None else ""
        parts_de.append(f"{duration_s:.1f} s, {yield_g:.1f} g{ratio_txt}.")
        parts_en.append(f"{duration_s:.1f} s, {yield_g:.1f} g{ratio_txt}.")
    if grind_label and grind_label in grind_de:
        parts_de.append(grind_de[grind_label])
        parts_en.append(grind_en[grind_label])
    if channeling_suspected:
        parts_de.append("Achtung: Channeling-Anzeichen erkannt.")
        parts_en.append("Warning: possible channeling detected.")

    return " ".join(parts_de), " ".join(parts_en)


def analyze_shot(shot: dict[str, Any]) -> ShotAnalytics:
    """Run full MARO Home-compatible analytics on a shot payload."""
    raw_time = shot.get("time") or []
    raw_pressure = shot.get("pressure") or []
    raw_flow = shot.get("flow") or []
    raw_weight = shot.get("weight") or []
    raw_volume = shot.get("volume") or []
    raw_p_target = shot.get("pressure_target") or []
    raw_f_target = shot.get("flow_target") or []

    n = min(len(raw_time), len(raw_pressure), len(raw_flow))
    times: list[float] = []
    pressure: list[float] = []
    flow: list[float] = []
    weight: list[float] = []
    volume: list[float] = []
    p_target: list[float] = []
    f_target: list[float] = []

    for i in range(n):
        t, p, f = raw_time[i], raw_pressure[i], raw_flow[i]
        if _is_finite(t) and _is_finite(p) and _is_finite(f):
            times.append(float(t))
            pressure.append(float(p))
            flow.append(float(f))
            weight.append(float(raw_weight[i]) if i < len(raw_weight) and _is_finite(raw_weight[i]) else 0.0)
            volume.append(float(raw_volume[i]) if i < len(raw_volume) and _is_finite(raw_volume[i]) else 0.0)
            # Keep targets aligned with their sample. Deviation ignores non-finite pairs.
            p_target.append(
                float(raw_p_target[i])
                if i < len(raw_p_target) and _is_finite(raw_p_target[i]) else math.nan
            )
            f_target.append(
                float(raw_f_target[i])
                if i < len(raw_f_target) and _is_finite(raw_f_target[i]) else math.nan
            )

    duration_s = round(
        times[-1] if times else (float(shot["duration"]) if _is_finite(shot.get("duration")) else 0.0),
        2,
    )
    dose_g = round(float(shot["dose"]), 2) if _is_finite(shot.get("dose")) else None
    yield_g = round(float(shot["yield"]), 2) if _is_finite(shot.get("yield")) else None
    brew_ratio = round(yield_g / dose_g, 2) if (dose_g and dose_g > 0 and yield_g is not None) else None
    ratio_category = _classify_ratio_category(brew_ratio)

    p_smooth = _smooth_series(pressure)
    f_smooth = _smooth_series(flow)

    peak_p, peak_p_t = _get_peak(times, p_smooth)

    # Mask flow by active extraction (where cup weight/volume is building) for realistic peak flow
    has_cup_data = any(w > 0.3 for w in weight) or any(v > 0.3 for v in volume)
    cup_series = weight if any(w > 0.3 for w in weight) else volume
    if has_cup_data:
        masked_flow = [f if c > 0.3 else 0.0 for f, c in zip(f_smooth, cup_series, strict=False)]
        peak_f, peak_f_t = _get_peak(times, masked_flow)
    else:
        peak_f, peak_f_t = _get_peak(times, f_smooth)

    flow_category = _classify_flow_category(peak_f, duration_s)
    first_drip_s = _find_first_drip(times, weight, volume, f_smooth)

    # Average puck resistance during steady mid-extraction (25%–85% of duration)
    resistances: list[float] = []
    if times and duration_s > 0:
        for t, p, f in zip(times, pressure, flow, strict=False):
            if duration_s * 0.25 <= t <= duration_s * 0.85 and p > 1.0 and f > 0.2:
                resistances.append(p / f)
    avg_puck_resistance = round(_avg(resistances), 2) if resistances else None

    # Pressure & flow shapes
    p_seg_early = _classify_trend(_get_segment(p_smooth, times, 0.0, 0.2), _PRESSURE_DELTA_STABLE, _PRESSURE_VARIABLE_RANGE)
    p_seg_mid = _classify_trend(_get_segment(p_smooth, times, 0.2, 0.7), _PRESSURE_DELTA_STABLE, _PRESSURE_VARIABLE_RANGE)
    p_seg_late = _classify_trend(_get_segment(p_smooth, times, 0.7, 1.0), _PRESSURE_DELTA_STABLE, _PRESSURE_VARIABLE_RANGE)
    p_mid_avg = _avg(_get_segment(p_smooth, times, 0.2, 0.7))
    p_peak_ratio = (peak_p_t / duration_s) if (peak_p_t is not None and duration_s > 0) else 0.0

    if p_peak_ratio <= _EARLY_PEAK_RATIO and p_seg_late == "falling":
        pressure_shape = "early_peak_decline"
    elif p_peak_ratio >= _LATE_PEAK_RATIO:
        pressure_shape = "late_rise"
    elif p_seg_mid == "stable" and peak_p is not None and p_mid_avg >= peak_p * 0.82:
        pressure_shape = "flat_high_plateau"
    elif p_seg_early == "rising" and p_seg_mid in {"rising", "stable"}:
        pressure_shape = "gradual_build"
    else:
        pressure_shape = "early_peak_decline" if times else "unstable"

    f_seg_mid = _classify_trend(_get_segment(f_smooth, times, 0.2, 0.7), _FLOW_DELTA_STABLE, _FLOW_VARIABLE_RANGE)
    f_seg_late = _classify_trend(_get_segment(f_smooth, times, 0.7, 1.0), _FLOW_DELTA_STABLE, _FLOW_VARIABLE_RANGE)
    f_peak_ratio = (peak_f_t / duration_s) if (peak_f_t is not None and duration_s > 0) else 0.0

    if first_drip_s is not None and duration_s > 0 and (first_drip_s / duration_s) >= _DELAYED_FLOW_RATIO and f_seg_mid == "stable":
        flow_shape = "delayed_then_stable"
    elif f_seg_late == "falling":
        flow_shape = "fading_finish"
    elif f_peak_ratio <= 0.2 and times:
        flow_shape = "fast_start"
    elif 0.3 < f_peak_ratio < 0.7 and f_seg_mid in {"rising", "stable"}:
        flow_shape = "mid_shot_surge"
    else:
        flow_shape = "steady_build"

    p_smoothness = _classify_smoothness(pressure, p_smooth, _PRESSURE_RESIDUAL_MINOR, _PRESSURE_RESIDUAL_OSCILLATING)
    f_smoothness = _classify_smoothness(flow, f_smooth, _FLOW_RESIDUAL_MINOR, _FLOW_RESIDUAL_OSCILLATING)

    ch_score = min(
        100,
        round(
            _oscillation_score(pressure, p_smooth, _PRESSURE_RESIDUAL_MINOR, _PRESSURE_RESIDUAL_OSCILLATING)
            + _oscillation_score(flow, f_smooth, _FLOW_RESIDUAL_MINOR, _FLOW_RESIDUAL_OSCILLATING)
            + _divergence_score(flow, f_smooth, times)
        ),
    )
    ch_level = _score_to_channeling_label(ch_score)
    ch_suspected = ch_level in {"high", "severe"}

    target_match = _classify_target_match(pressure, flow, p_target, f_target)
    finish = _classify_finish(p_smooth, f_smooth, times)

    grind_score = (
        round(float(shot["feedback_grind"]), 2)
        if _is_finite(shot.get("feedback_grind")) and float(shot["feedback_grind"]) > 0
        else None
    )
    grind_label = classify_grind_feedback(grind_score)

    if ch_suspected:
        headline_key = "variable_extraction"
    elif ratio_category == "ristretto" and flow_category == "restricted":
        headline_key = "ristretto"
    elif ratio_category == "allonge" and flow_category == "turbo":
        headline_key = "turbo_shot"
    elif flow_shape == "delayed_then_stable":
        headline_key = "delayed_flow"
    elif pressure_shape == "early_peak_decline":
        headline_key = "early_pressure_peak"
    elif pressure_shape == "gradual_build":
        headline_key = "gradual_build"
    elif pressure_shape == "flat_high_plateau":
        headline_key = "steady_plateau"
    else:
        headline_key = "balanced_extraction"

    summary_de, summary_en = _build_summaries(
        duration_s=duration_s,
        yield_g=yield_g,
        ratio=brew_ratio,
        headline_key=headline_key,
        grind_label=grind_label,
        channeling_suspected=ch_suspected,
    )

    return ShotAnalytics(
        duration_s=duration_s,
        dose_g=dose_g,
        yield_g=yield_g,
        brew_ratio=brew_ratio,
        ratio_category=ratio_category,
        first_drip_s=first_drip_s,
        peak_pressure_bar=peak_p,
        peak_pressure_time_s=peak_p_t,
        peak_flow_gs=peak_f,
        peak_flow_time_s=peak_f_t,
        flow_category=flow_category,
        avg_puck_resistance=avg_puck_resistance,
        pressure_shape=pressure_shape,
        pressure_smoothness=p_smoothness,
        flow_shape=flow_shape,
        flow_smoothness=f_smoothness,
        channeling_score=ch_score,
        channeling_level=ch_level,
        channeling_suspected=ch_suspected,
        target_match=target_match,
        finish=finish,
        grind_feedback_score=grind_score,
        grind_feedback_label=grind_label,
        headline_key=headline_key,
        summary_de=summary_de,
        summary_en=summary_en,
    )


def strip_html(html: str) -> str:
    """Convert MARO changelog HTML snippets to crisp plain text."""
    text = re.sub(r"<br\s*/?>", "\n", html, flags=re.IGNORECASE)
    text = re.sub(r"</(h[1-6]|p|li|div)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<li[^>]*>", "• ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _format_minutes_hhmm(minutes_of_day: int) -> str:
    """Format wrapped minutes-of-day (0..1439) as `HH:MM`."""
    wrapped = minutes_of_day % (24 * 60)
    return f"{wrapped // 60:02d}:{wrapped % 60:02d}"


def compute_typical_first_shot_time(
    recent_shots: list[dict[str, Any]],
    *,
    preheat_lead_minutes: int = 15,
    local_tz: tzinfo | None = None,
) -> dict[str, Any] | None:
    """Estimate the barista's typical first morning shot time from recent shot timestamps.

    Groups shots by local date, selects each day's earliest shot (preferring 04:00–14:00
    to ignore late-night decaf/outliers), and returns the median `HH:MM` plus a suggested
    preheat time once at least 2 distinct days are observed.
    """
    morning_by_day: dict[str, int] = {}

    for shot in recent_shots:
        if not isinstance(shot, dict):
            continue
        ts = parse_maro_timestamp(
            shot.get("date") or shot.get("timestamp"),
            shot.get("diaryId"),
        )
        if ts is None:
            continue
        if local_tz is not None:
            ts = ts.astimezone(local_tz)
        day_key = ts.date().isoformat()
        minute_of_day = ts.hour * 60 + ts.minute
        if 4 * 60 <= minute_of_day <= 14 * 60 and (
            day_key not in morning_by_day or minute_of_day < morning_by_day[day_key]
        ):
            morning_by_day[day_key] = minute_of_day

    # Drop the oldest boundary day when the 20-shot window is full (it may be truncated mid-day)
    if len(recent_shots) >= 20 and len(morning_by_day) >= 3:
        oldest_day = min(morning_by_day)
        morning_by_day.pop(oldest_day, None)

    samples = list(morning_by_day.values())
    if len(samples) < 2:
        return None

    samples.sort()
    mid = len(samples) // 2
    median_min = samples[mid] if len(samples) % 2 == 1 else (samples[mid - 1] + samples[mid]) // 2

    return {
        "typical_time": _format_minutes_hhmm(median_min),
        "suggested_preheat_time": _format_minutes_hhmm(median_min - preheat_lead_minutes),
        "earliest": _format_minutes_hhmm(samples[0]),
        "latest": _format_minutes_hhmm(samples[-1]),
        "sample_days": len(samples),
        "median_minutes_of_day": median_min,
    }


def extract_latest_changelog_version(changelog_entries: list[Any]) -> tuple[str | None, str]:
    """Extract latest firmware version string and clean release notes from MARO changelog HTML."""
    for entry in changelog_entries:
        if not isinstance(entry, str) or not entry.strip():
            continue
        plain = strip_html(entry)
        first_line = plain.splitlines()[0] if plain else ""
        match = _VERSION_RE.search(first_line) or _VERSION_RE.search(plain)
        if match:
            return match.group(1), plain[:4000]
    return None, ""


def compare_firmware_versions(installed: str | None, latest_changelog: str | None) -> bool:
    """Return True if latest_changelog represents a newer release than installed firmware.

    Note: MARO changelogs often announce major.minor (e.g. '2.1') while machines report
    major.minor.patch (e.g. '2.1.37'). Compare up to the shared precision so '2.1' is
    NOT falsely flagged as newer than '2.1.37'.
    """
    if not installed or not latest_changelog:
        return False

    def _parse(ver: str) -> tuple[int, ...]:
        cleaned = ver.strip().lstrip("vV").split("-")[0]
        parts = [int(p) for p in cleaned.split(".") if p.isdigit()]
        return tuple(parts)

    inst = _parse(installed)
    cand = _parse(latest_changelog)
    if not inst or not cand:
        return False

    # Compare on the precision provided by changelog (e.g. (2, 1) vs (2, 1))
    shared_len = min(len(inst), len(cand))
    if cand[:shared_len] > inst[:shared_len]:
        return True
    if cand[:shared_len] < inst[:shared_len]:
        return False
    # Only newer if changelog specifies a higher patch level (e.g. 2.1.40 > 2.1.37)
    return len(cand) > len(inst) and any(p > 0 for p in cand[shared_len:])
