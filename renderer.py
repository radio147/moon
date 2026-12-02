"""High-DPI anti-aliased RGBA renderer for the 9-dot minimalist widget."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from PIL import Image, ImageDraw, ImageFilter

from lunar_logic import SEASON_PALETTES, SeasonKey

SizePreset = Literal["small", "medium", "large"]
WallpaperMode = Literal["auto", "dark", "light"]

SUPERSAMPLE = 4


@dataclass(frozen=True)
class LayoutMetrics:
    """Pixel geometry (at 1x logical DPI) for the 9-dot strip."""

    dot_diameter: int
    dot_gap: int
    glow_padding: int


SIZE_PRESETS: dict[SizePreset, LayoutMetrics] = {
    "small": LayoutMetrics(dot_diameter=8, dot_gap=11, glow_padding=12),
    "medium": LayoutMetrics(dot_diameter=14, dot_gap=18, glow_padding=20),
    "large": LayoutMetrics(dot_diameter=18, dot_gap=24, glow_padding=24),
}


def compute_canvas_size(size_preset: SizePreset = "medium", dpi_scale: float = 1.0) -> tuple[int, int]:
    """Return physical (width, height) in pixels for the widget window."""
    m = SIZE_PRESETS[size_preset]
    d = max(6, round(m.dot_diameter * dpi_scale))
    gap = max(8, round(m.dot_gap * dpi_scale))
    pad = max(10, round(m.glow_padding * dpi_scale))
    width = pad * 2 + 9 * d + 8 * gap
    height = pad * 2 + d
    return width, height


def render_nine_dots(
    stage: int,
    season: SeasonKey,
    *,
    size_preset: SizePreset = "medium",
    wallpaper_mode: WallpaperMode = "auto",
    dpi_scale: float = 1.0,
    clickable_strip: bool = True,
) -> Image.Image:
    """Render 9 horizontal dots on a fully transparent RGBA canvas.

    Args:
        stage: Active dot index (1..9).
        season: Current season key selecting the active dot color.
        size_preset: Dot size preset ('small', 'medium', 'large').
        wallpaper_mode: Contrast preset ('auto', 'dark', 'light').
        dpi_scale: Windows monitor DPI factor (e.g. 1.0, 1.25, 1.5).
        clickable_strip: When True, keeps alpha=1 on the dot strip so dragging is easy.
    """
    if not 1 <= stage <= 9:
        raise ValueError(f"stage must be in 1..9, got {stage}")

    m = SIZE_PRESETS[size_preset]
    d = max(6, round(m.dot_diameter * dpi_scale))
    gap = max(8, round(m.dot_gap * dpi_scale))
    pad = max(10, round(m.glow_padding * dpi_scale))

    width = pad * 2 + 9 * d + 8 * gap
    height = pad * 2 + d

    ss = SUPERSAMPLE
    sw, sh = width * ss, height * ss
    sd = d * ss
    sgap = gap * ss
    spad = pad * ss

    canvas = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))

    # Faint invisible hit-test strip (alpha=1) so user can grab anywhere between dots when unlocked.
    if clickable_strip:
        hit_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        hit_draw = ImageDraw.Draw(hit_layer)
        strip_margin = max(2 * ss, int(spad * 0.45))
        hit_draw.rounded_rectangle(
            [strip_margin, strip_margin, sw - strip_margin, sh - strip_margin],
            radius=(sh - 2 * strip_margin) // 2,
            fill=(0, 0, 0, 1),
        )
        canvas = Image.alpha_composite(canvas, hit_layer)

    palette = SEASON_PALETTES[season]
    active_idx = stage - 1

    # 1. Soft glow halo behind the active dot (rendered on a separate layer then blurred).
    glow_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)
    ax0 = spad + active_idx * (sd + sgap)
    ay0 = spad
    glow_expand = int(sd * 0.42)
    r, g, b = palette.color_rgb

    if wallpaper_mode == "light" and season == "winter":
        # On light wallpapers, a subtle cool slate halo ensures snow-white remains discernible.
        halo_rgba = (96, 122, 152, int(255 * 0.26))
    else:
        halo_rgba = (r, g, b, int(255 * min(1.0, palette.glow_alpha * 1.05)))

    glow_draw.ellipse(
        [
            ax0 - glow_expand,
            ay0 - glow_expand,
            ax0 + sd + glow_expand,
            ay0 + sd + glow_expand,
        ],
        fill=halo_rgba,
    )
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=sd * 0.36))
    canvas = Image.alpha_composite(canvas, glow_layer)

    # 2. Crisp foreground dots (8 dimmed dots + 1 active dot).
    dots_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    dots_draw = ImageDraw.Draw(dots_layer)

    for idx in range(9):
        x0 = spad + idx * (sd + sgap)
        y0 = spad
        x1 = x0 + sd
        y1 = y0 + sd

        if idx == active_idx:
            dots_draw.ellipse([x0, y0, x1, y1], fill=(r, g, b, 240))
            if wallpaper_mode == "light" or (wallpaper_mode == "auto" and season == "winter"):
                ring_w = max(ss, round(ss * 0.85))
                dots_draw.ellipse(
                    [x0, y0, x1, y1],
                    outline=palette.light_bg_ring_rgba,
                    width=ring_w,
                )
        else:
            if wallpaper_mode == "dark":
                dots_draw.ellipse([x0, y0, x1, y1], fill=(232, 236, 242, 46))
            elif wallpaper_mode == "light":
                dots_draw.ellipse([x0, y0, x1, y1], fill=(48, 54, 66, 44))
            else:
                # Auto mode: subdued neutral dot with a whisper-thin soft outline to survive both tones.
                dots_draw.ellipse([x0, y0, x1, y1], fill=(225, 232, 240, 52))
                dots_draw.ellipse(
                    [x0, y0, x1, y1],
                    outline=(24, 30, 40, 26),
                    width=max(ss, round(ss * 0.7)),
                )

    canvas = Image.alpha_composite(canvas, dots_layer)
    return canvas.resize((width, height), Image.Resampling.LANCZOS)


def to_premultiplied_bgra(img: Image.Image) -> bytes:
    """Convert an RGBA Pillow image to Windows UpdateLayeredWindow premultiplied BGRA bytes."""
    rgba = img.convert("RGBA")
    r, g, b, a = rgba.split()
    # Premultiply RGB by alpha for Win32 AC_SRC_ALPHA.
    import PIL.ImageChops as ImageChops

    # Use alpha composite over black? Wait: ImageChops.multiply computes (c * a) / 255.
    r_p = ImageChops.multiply(r, a)
    g_p = ImageChops.multiply(g, a)
    b_p = ImageChops.multiply(b, a)
    bgra = Image.merge("RGBA", (b_p, g_p, r_p, a))
    return bgra.tobytes()
