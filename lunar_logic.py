"""Lunar 9-stage and four-season calculation logic."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Literal

from lunar_python import LunarMonth, Solar

SeasonKey = Literal["spring", "summer", "autumn", "winter"]
SeasonRule = Literal["solar_term", "gregorian"]

# Solar terms grouped by traditional Chinese season boundaries (立春/立夏/立秋/立冬).
SOLAR_TERM_TO_SEASON: dict[str, SeasonKey] = {
    "立春": "spring",
    "雨水": "spring",
    "惊蛰": "spring",
    "春分": "spring",
    "清明": "spring",
    "谷雨": "spring",
    "立夏": "summer",
    "小满": "summer",
    "芒种": "summer",
    "夏至": "summer",
    "小暑": "summer",
    "大暑": "summer",
    "立秋": "autumn",
    "处暑": "autumn",
    "白露": "autumn",
    "秋分": "autumn",
    "寒露": "autumn",
    "霜降": "autumn",
    "立冬": "winter",
    "小雪": "winter",
    "大雪": "winter",
    "冬至": "winter",
    "小寒": "winter",
    "大寒": "winter",
}

SEASON_NAMES_ZH: dict[SeasonKey, str] = {
    "spring": "春",
    "summer": "夏",
    "autumn": "秋",
    "winter": "冬",
}


@dataclass(frozen=True)
class SeasonPalette:
    """Color specification for the active dot and its subtle halo."""

    color_rgb: tuple[int, int, int]
    glow_alpha: float
    # Subtle cool border used on light wallpapers so snow/ice white stays crisp.
    light_bg_ring_rgba: tuple[int, int, int, int]


SEASON_PALETTES: dict[SeasonKey, SeasonPalette] = {
    "spring": SeasonPalette(
        color_rgb=(0x35, 0xA6, 0x6B),
        glow_alpha=0.30,
        light_bg_ring_rgba=(35, 118, 74, 95),
    ),
    "summer": SeasonPalette(
        color_rgb=(0xE9, 0x9A, 0x36),
        glow_alpha=0.30,
        light_bg_ring_rgba=(186, 112, 22, 95),
    ),
    "autumn": SeasonPalette(
        color_rgb=(0xBD, 0x55, 0x47),
        glow_alpha=0.30,
        light_bg_ring_rgba=(140, 52, 41, 95),
    ),
    "winter": SeasonPalette(
        color_rgb=(0xDC, 0xE7, 0xF2),
        glow_alpha=0.35,
        light_bg_ring_rgba=(118, 142, 168, 130),
    ),
}


@dataclass(frozen=True)
class LunarStageInfo:
    """Snapshot of the current lunar date, 9-stage index, and season."""

    solar_date: date
    lunar_year: int
    lunar_month: int
    lunar_day: int
    lunar_month_days: int
    lunar_month_zh: str
    lunar_day_zh: str
    is_leap: bool
    stage: int
    season: SeasonKey
    season_zh: str
    solar_term: str


def compute_stage(lunar_day: int, month_days: int) -> int:
    """Map lunar day (1..month_days) into stage 1..9."""
    if month_days <= 0:
        raise ValueError(f"month_days must be positive, got {month_days}")
    if lunar_day < 1:
        return 1
    stage = math.ceil(lunar_day * 9 / month_days)
    return max(1, min(9, stage))


def season_from_gregorian_month(month: int) -> SeasonKey:
    """Determine season by Gregorian month (3-5 spring, 6-8 summer, 9-11 autumn, 12-2 winter)."""
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    if month in (9, 10, 11):
        return "autumn"
    return "winter"


def get_lunar_stage(target_date: date | None = None, season_rule: SeasonRule = "solar_term") -> LunarStageInfo:
    """Compute lunar day, total days in the current lunar month, 1..9 stage, and season."""
    d = target_date or date.today()
    solar = Solar.fromYmd(d.year, d.month, d.day)
    lunar = solar.getLunar()

    lunar_year = lunar.getYear()
    lunar_month = lunar.getMonth()  # negative for leap months in lunar_python
    lunar_day = lunar.getDay()

    lm = LunarMonth.fromYm(lunar_year, lunar_month)
    month_days = lm.getDayCount()
    stage = compute_stage(lunar_day, month_days)

    prev_jq = lunar.getPrevJieQi(True)
    solar_term = prev_jq.getName()

    if season_rule == "gregorian":
        season = season_from_gregorian_month(d.month)
    else:
        season = SOLAR_TERM_TO_SEASON.get(solar_term) or season_from_gregorian_month(d.month)

    month_zh = f"闰{lunar.getMonthInChinese()}月" if lunar_month < 0 else f"{lunar.getMonthInChinese()}月"
    return LunarStageInfo(
        solar_date=d,
        lunar_year=lunar_year,
        lunar_month=lunar_month,
        lunar_day=lunar_day,
        lunar_month_days=month_days,
        lunar_month_zh=month_zh,
        lunar_day_zh=lunar.getDayInChinese(),
        is_leap=lunar_month < 0,
        stage=stage,
        season=season,
        season_zh=SEASON_NAMES_ZH[season],
        solar_term=solar_term,
    )
