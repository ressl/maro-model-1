"""Tests for MARO shot analytics, timestamp parsing, and firmware changelog comparison."""

from __future__ import annotations

from datetime import UTC, datetime

from custom_components.maro_model_1.analytics import (
    analyze_shot,
    classify_grind_feedback,
    compare_firmware_versions,
    extract_latest_changelog_version,
    parse_maro_timestamp,
)

from .conftest import SAMPLE_CHANGELOG, build_sample_shot


def test_parse_maro_timestamp_formats() -> None:
    """Verify legacy DD.MM.YY HH:MM, ISO-8601, and diaryId fallback parsing."""
    dt1 = parse_maro_timestamp("27.11.26 09:53")
    assert dt1 == datetime(2026, 11, 27, 9, 53, tzinfo=UTC)

    dt2 = parse_maro_timestamp("2026-11-27T09:53:10Z")
    assert dt2 == datetime(2026, 11, 27, 9, 53, 10, tzinfo=UTC)

    dt3 = parse_maro_timestamp("", diary_id=1795769604)
    assert dt3 == datetime(2026, 11, 27, 8, 53, 24, tzinfo=UTC)

    # Prefer exact UTC diaryId over naive local 'DD.MM.YY HH:MM' string
    dt4 = parse_maro_timestamp("27.11.26 09:53", diary_id=1795769604)
    assert dt4 == datetime(2026, 11, 27, 8, 53, 24, tzinfo=UTC)


def test_sparse_targets_stay_aligned_with_measurements() -> None:
    """A missing target cannot shift the next one onto an earlier sample."""
    shot = {
        "time": [0, 1, 2],
        "pressure": [2, 4, 9],
        "flow": [1, 2, 6],
        "pressure_target": [2, None, 9],
        "flow_target": [1, None, 6],
    }
    assert analyze_shot(shot).target_match == "close"
    assert analyze_shot({**shot, "pressure_target": [], "flow_target": [None]}).target_match is None


def test_classify_grind_feedback_zones() -> None:
    """Verify all 5 MARO grind feedback zones."""
    assert classify_grind_feedback(0.70) == "coarser"
    assert classify_grind_feedback(0.85) == "ok_coarser"
    assert classify_grind_feedback(1.00) == "perfect"
    assert classify_grind_feedback(1.15) == "ok_finer"
    assert classify_grind_feedback(1.43) == "finer"
    assert classify_grind_feedback(None) is None


def test_analyze_smooth_shot() -> None:
    """Verify accurate extraction metrics for a clean espresso shot."""
    shot = build_sample_shot(feedback_grind=1.02, channeling=False)
    ana = analyze_shot(shot)

    assert ana.dose_g == 18.0
    assert ana.yield_g == 35.1
    assert ana.brew_ratio == 1.95
    assert ana.ratio_category == "normale"
    assert ana.peak_pressure_bar is not None and 8.5 <= ana.peak_pressure_bar <= 9.0
    assert ana.first_drip_s is not None and ana.first_drip_s == 3.0
    assert ana.avg_puck_resistance is not None and ana.avg_puck_resistance > 4.0
    assert ana.grind_feedback_label == "perfect"
    assert ana.channeling_suspected is False
    assert ana.channeling_level == "low"
    assert ana.target_match == "close"
    assert "Mahlgrad: perfekt" in ana.summary_de
    assert "Grind size: spot on" in ana.summary_en


def test_analyze_channeling_shot() -> None:
    """Verify severe oscillations flag channeling_suspected."""
    shot = build_sample_shot(feedback_grind=1.43, channeling=True)
    ana = analyze_shot(shot)

    assert ana.channeling_score >= 51
    assert ana.channeling_suspected is True
    assert ana.headline_key == "variable_extraction"
    assert ana.grind_feedback_label == "finer"
    assert "Channeling" in ana.summary_de


def test_changelog_version_extraction_and_comparison() -> None:
    """Verify changelog HTML parsing and major.minor vs major.minor.patch comparison."""
    ver, notes = extract_latest_changelog_version(SAMPLE_CHANGELOG)
    assert ver == "2.1"
    assert "New Bluetooth scales" in notes

    # 2.1 announcement must NOT falsely flag installed 2.1.37 as outdated
    assert compare_firmware_versions("2.1.37", "2.1") is False
    # 2.2 announcement MUST flag 2.1.37 as outdated
    assert compare_firmware_versions("2.1.37", "2.2") is True
    # 2.1.40 patch release MUST flag 2.1.37 as outdated
    assert compare_firmware_versions("2.1.37", "2.1.40") is True
    assert compare_firmware_versions("2.1.37", "2.0.99") is False
