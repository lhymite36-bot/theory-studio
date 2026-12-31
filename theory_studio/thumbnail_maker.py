from __future__ import annotations
import math
from pathlib import Path
from typing import Optional
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .config import get_font_path
from .picture_styles import _draw_curved_arrow, _fit_cover

TW, TH = 1280, 720


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(get_font_path(kind)), size)
    except Exception:
        return ImageFont.load_default()


def generate_thumbnail(
    out_path: Path,
    top_italic: str = "won't",
    bottom_bold: str = "KNEEL.",
    hero_image_path: Optional[Path] = None,
    show_arrow: bool = True,
    rim_glow: bool = True,
) -> Path:
    """Generate a 1280x720 thumbnail in the exact Twisted Takes formula."""
    canvas = Image.new("RGBA", (TW, TH), (0, 0, 0, 255))

    # Subtle dark emerald rim glow on far left edge (observed in ref thumb.jpg)
    if rim_glow:
        glow = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for r in range(380, 40, -25):
            a = int(28 * (1 - r / 380))
            gd.ellipse((-r // 2, TH // 2 - r, r, TH // 2 + r), fill=(18, 72, 62, a))
        canvas = Image.alpha_composite(canvas, glow)

    # Hero portrait on left 50% with smooth right-edge fade into pure black
    if hero_image_path and Path(hero_image_path).exists():
        hero = Image.open(hero_image_path).convert("RGB")
        hero = _fit_cover(hero, int(TW * 0.54), TH)
        hero = ImageEnhance.Contrast(hero).enhance(1.16)
        hero = ImageEnhance.Color(hero).enhance(0.92)
        hw, hh = hero.size
        mask = Image.new("L", (hw, hh), 255)
        px = mask.load()
        fade_start = int(hw * 0.72)
        for x in range(fade_start, hw):
            alpha = int(255 * (1.0 - (x - fade_start) / max(1, hw - fade_start)) ** 1.4)
            for y in range(hh):
                px[x, y] = alpha
        canvas.paste(hero.convert("RGBA"), (0, 0), mask)

    d = ImageDraw.Draw(canvas)

    # Curved white arrow pointing from text leftward toward hero's face
    if show_arrow:
        _draw_curved_arrow(
            d,
            start=(760, 295),
            ctrl=(670, 215),
            end=(545, 240),
            color=(255, 255, 255, 245),
            width=5,
        )

    # Right-half typography: Serif Italic above Massive Bold All-Caps
    rx_center = 945
    f_top = _font("serif_italic", 112)
    f_bot = _font("condensed", 172)

    t1 = top_italic.strip()
    t2 = bottom_bold.strip().upper()

    bb1 = d.textbbox((0, 0), t1, font=f_top)
    w1 = bb1[2] - bb1[0]
    d.text((rx_center - w1 // 2, 230), t1, font=f_top, fill=(255, 255, 255, 255))

    # Scale bottom font down if long
    bot_size = 172
    while bot_size > 80:
        f_bot = _font("condensed", bot_size)
        bb2 = d.textbbox((0, 0), t2, font=f_bot)
        if (bb2[2] - bb2[0]) <= 560:
            break
        bot_size -= 10
    w2 = bb2[2] - bb2[0]
    d.text((rx_center - w2 // 2, 345), t2, font=f_bot, fill=(255, 255, 255, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(str(out_path), quality=95)
    return out_path
