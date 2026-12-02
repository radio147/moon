"""Unit tests for lunar 9-stage calculation, seasonal colors, and RGBA rendering."""

from __future__ import annotations

from datetime import date

import pytest

from lunar_logic import (
    SEASON_PALETTES,
    compute_stage,
    get_lunar_stage,
    season_from_gregorian_month,
)
from renderer import compute_canvas_size, render_nine_dots, to_premultiplied_bgra


def test_compute_stage_boundaries_29_and_30_days() -> None:
    assert compute_stage(1, 29) == 1
    assert compute_stage(29, 29) == 9
    assert compute_stage(1, 30) == 1
    assert compute_stage(30, 30) == 9

    for month_days in (29, 30):
        stages = [compute_stage(d, month_days) for d in range(1, month_days + 1)]
        assert set(stages) == set(range(1, 10))
        assert stages == sorted(stages)


def test_today_2026_12_02_lunar_and_winter() -> None:
    info = get_lunar_stage(date(2026, 12, 2), season_rule="solar_term")
    assert info.lunar_year == 2026
    assert info.lunar_month == 10
    assert info.lunar_day == 24
    assert info.lunar_month_days == 30
    assert info.stage == 8
    assert info.season == "winter"
    assert info.solar_term == "小雪"


def test_leap_month_handling_2025() -> None:
    # 2025-08-01 is 闰六月初八 (29-day leap month)
    info = get_lunar_stage(date(2025, 8, 1), season_rule="solar_term")
    assert info.is_leap is True
    assert info.lunar_month == -6
    assert info.lunar_day == 8
    assert info.lunar_month_days == 29
    assert info.stage == 3
    assert info.season == "summer"


def test_solar_term_season_transitions() -> None:
    # 2026 立春 (2026-02-04), 立夏 (2026-05-05), 立秋 (2026-08-07), 立冬 (2026-11-07)
    assert get_lunar_stage(date(2026, 2, 3), season_rule="solar_term").season == "winter"
    assert get_lunar_stage(date(2026, 2, 4), season_rule="solar_term").season == "spring"

    assert get_lunar_stage(date(2026, 5, 4), season_rule="solar_term").season == "spring"
    assert get_lunar_stage(date(2026, 5, 5), season_rule="solar_term").season == "summer"

    assert get_lunar_stage(date(2026, 8, 6), season_rule="solar_term").season == "summer"
    assert get_lunar_stage(date(2026, 8, 7), season_rule="solar_term").season == "autumn"

    assert get_lunar_stage(date(2026, 11, 6), season_rule="solar_term").season == "autumn"
    assert get_lunar_stage(date(2026, 11, 7), season_rule="solar_term").season == "winter"


def test_gregorian_season_mapping() -> None:
    assert [season_from_gregorian_month(m) for m in range(1, 13)] == [
        "winter", "winter",
        "spring", "spring", "spring",
        "summer", "summer", "summer",
        "autumn", "autumn", "autumn",
        "winter",
    ]


@pytest.mark.parametrize("season", ["spring", "summer", "autumn", "winter"])
@pytest.mark.parametrize("wallpaper_mode", ["auto", "dark", "light"])
def test_render_nine_dots_rgba_and_premultiplied(season: str, wallpaper_mode: str) -> None:
    w, h = compute_canvas_size("medium", dpi_scale=1.0)
    img = render_nine_dots(
        stage=5,
        season=season,  # type: ignore[arg-type]
        size_preset="medium",
        wallpaper_mode=wallpaper_mode,  # type: ignore[arg-type]
        dpi_scale=1.0,
        clickable_strip=True,
    )
    assert img.size == (w, h)
    assert img.mode == "RGBA"

    # Outer corners must be completely transparent.
    assert img.getpixel((0, 0))[3] == 0
    assert img.getpixel((w - 1, h - 1))[3] == 0

    # Center of active 5th dot must be opaque and match season palette.
    center_px = img.getpixel((w // 2, h // 2))
    assert center_px[3] >= 230
    expected_rgb = SEASON_PALETTES[season].color_rgb  # type: ignore[index]
    # Center pixel may sit right inside solid fill (or close if light mode ring is outer edge).
    assert abs(center_px[0] - expected_rgb[0]) <= 5
    assert abs(center_px[1] - expected_rgb[1]) <= 5
    assert abs(center_px[2] - expected_rgb[2]) <= 5

    raw = to_premultiplied_bgra(img)
    assert len(raw) == w * h * 4
