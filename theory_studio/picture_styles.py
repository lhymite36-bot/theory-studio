from __future__ import annotations
import math
import random
from pathlib import Path
from typing import Optional
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .config import get_font_path

W, H = 1920, 1080

GOLD = (232, 176, 68)
GOLD_BRIGHT = (242, 210, 122)
CRIMSON = (220, 59, 45)
TEAL = (54, 209, 183)
WHITE = (248, 248, 248)
OBSIDIAN = (8, 10, 14)

PICTURE_STYLES = [
    {"id": "framed_crimson", "name": "Framed Evidence Card (Crimson)", "desc": "Red-bordered card with glow & red caption over blurred dark footage (e.g. TWO-STAGE TRAP)"},
    {"id": "framed_gold", "name": "Framed Evidence Card (Gold)", "desc": "Gold-bordered comic/still card with warm glow & gold caption (e.g. PRAISING A GOD)"},
    {"id": "ken_burns", "name": "Ken Burns Full-Frame Still", "desc": "Full-bleed dark-graded still with cinematic vignette & slow 1.00x->1.08x zoom"},
    {"id": "slide_panel", "name": "Slide-In Comic Panel", "desc": "Comic panel with gold frame & heavy shadow sliding smoothly over blurred footage"},
    {"id": "spotlight", "name": "Cut-Out Character Spotlight", "desc": "Feathered hero/villain portrait over obsidian backdrop with emerald rim glow & gold dust"},
    {"id": "pointer_arrow", "name": "Annotated Pointer Arrow", "desc": "Framed still with hand-drawn curved white arrow & label pointing to a key detail"},
    {"id": "vs_split", "name": "Split-Screen VS Card", "desc": "Two images split by a diagonal gold divider with circular VS badge (THREAT vs DESECRATION)"},
]


def _font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(get_font_path(kind)), size)
    except Exception:
        return ImageFont.load_default()


def _fit_cover(img: Image.Image, tw: int, th: int) -> Image.Image:
    iw, ih = img.size
    scale = max(tw / iw, th / ih)
    nw, nh = int(iw * scale), int(ih * scale)
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    return resized.crop((left, top, left + tw, top + th))


def _fit_contain(img: Image.Image, max_w: int, max_h: int) -> Image.Image:
    iw, ih = img.size
    scale = min(max_w / iw, max_h / ih)
    return img.resize((max(1, int(iw * scale)), max(1, int(ih * scale))), Image.Resampling.LANCZOS)


def _apply_vignette(img: Image.Image, strength: float = 0.65) -> Image.Image:
    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # Fast radial vignette via small grid upscaled
    gw, gh = 96, 54
    vig = Image.new("L", (gw, gh), 0)
    px = vig.load()
    cx, cy = gw / 2.0, gh / 2.0
    max_d = math.hypot(cx, cy)
    for y in range(gh):
        for x in range(gw):
            d = math.hypot((x - cx) * 0.9, (y - cy) * 1.15) / max_d
            a = int(max(0.0, min(1.0, (d - 0.35) / 0.65)) ** 1.8 * 255 * strength)
            px[x, y] = a
    vig = vig.resize((w, h), Image.Resampling.BICUBIC)
    black = Image.new("RGBA", (w, h), (4, 7, 10, 255))
    overlay.paste(black, (0, 0), vig)
    return Image.alpha_composite(img.convert("RGBA"), overlay)


def _dark_cinematic_bg(source: Optional[Image.Image] = None, dim: float = 0.24, blur: int = 18) -> Image.Image:
    if source is not None:
        bg = _fit_cover(source.convert("RGB"), W, H)
        bg = ImageEnhance.Color(bg).enhance(0.55)
        bg = ImageEnhance.Brightness(bg).enhance(dim)
        bg = bg.filter(ImageFilter.GaussianBlur(radius=blur))
        # Subtle emerald/obsidian tint
        tint = Image.new("RGBA", (W, H), (8, 22, 24, 90))
        bg = Image.alpha_composite(bg.convert("RGBA"), tint)
    else:
        bg = Image.new("RGBA", (W, H), (6, 9, 12, 255))
        # Radial dark emerald glow
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(glow)
        for r in range(700, 50, -35):
            alpha = int(14 * (1 - r / 700))
            d.ellipse((W // 2 - r, H // 2 - int(r * 0.65), W // 2 + r, H // 2 + int(r * 0.65)), fill=(16, 56, 52, alpha))
        bg = Image.alpha_composite(bg, glow)
    return _apply_vignette(bg, 0.72)


def _add_gold_particles(img: Image.Image, seed: int = 42, count: int = 65) -> Image.Image:
    rng = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(count):
        x = rng.randint(40, W - 40)
        y = rng.randint(40, H - 40)
        r = rng.choice([1, 2, 2, 3, 4])
        alpha = rng.randint(70, 210)
        col = (242, 206, 118, alpha) if rng.random() > 0.25 else (255, 240, 195, alpha)
        d.ellipse((x - r, y - r, x + r, y + r), fill=col)
    layer = layer.filter(ImageFilter.GaussianBlur(radius=0.8))
    return Image.alpha_composite(img.convert("RGBA"), layer)


def _draw_centered_text(draw: ImageDraw.ImageDraw, text: str, y: int, font: ImageFont.FreeTypeFont, fill: tuple, shadow: int = 4, tracking: int = 0) -> None:
    if tracking == 0:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        x = (W - tw) // 2
        if shadow:
            draw.text((x + shadow, y + shadow), text, font=font, fill=(0, 0, 0, 210))
        draw.text((x, y), text, font=font, fill=fill)
    else:
        widths = [draw.textbbox((0, 0), ch, font=font)[2] for ch in text]
        total_w = sum(widths) + tracking * max(0, len(text) - 1)
        x = (W - total_w) // 2
        for ch, cw in zip(text, widths):
            if shadow:
                draw.text((x + shadow, y + shadow), ch, font=font, fill=(0, 0, 0, 200))
            draw.text((x, y), ch, font=font, fill=fill)
            x += cw + tracking


def _draw_curved_arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], ctrl: tuple[int, int], end: tuple[int, int], color: tuple = WHITE, width: int = 6) -> None:
    pts = []
    steps = 36
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * ctrl[0] + t ** 2 * end[0]
        y = (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * ctrl[1] + t ** 2 * end[1]
        pts.append((x, y))
    draw.line(pts, fill=color, width=width, joint="curve")
    # Arrowhead at end
    dx = pts[-1][0] - pts[-4][0]
    dy = pts[-1][1] - pts[-4][1]
    ang = math.atan2(dy, dx)
    head_len = 28
    for side in (-0.52, 0.52):
        hx = end[0] - head_len * math.cos(ang + side)
        hy = end[1] - head_len * math.sin(ang + side)
        draw.line([end, (hx, hy)], fill=color, width=width)


def render_picture_style(
    style_id: str,
    image_path: Path,
    caption: str = "",
    second_image_path: Optional[Path] = None,
    right_caption: str = "",
    bg_path: Optional[Path] = None,
    arrow_x: float = 0.45,
    arrow_y: float = 0.45,
) -> Image.Image:
    """Render any of the 7 named Twisted Takes Picture Styles at 1920x1080."""
    src = Image.open(image_path).convert("RGB")
    bg_src = Image.open(bg_path).convert("RGB") if bg_path and Path(bg_path).exists() else src

    if style_id in ("framed_crimson", "framed_gold", "slide_panel"):
        accent = CRIMSON if style_id == "framed_crimson" else GOLD
        bg = _dark_cinematic_bg(bg_src, dim=0.22 if style_id != "slide_panel" else 0.30, blur=16)
        card_max_w = 1120 if style_id != "slide_panel" else 1180
        card_max_h = 620 if style_id != "slide_panel" else 670
        card = _fit_contain(src, card_max_w, card_max_h)
        cw, ch = card.size
        cx = (W - cw) // 2
        cy = (H - ch) // 2 - (38 if caption else 0)

        # Outer glow + drop shadow
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.rectangle((cx - 8, cy - 8, cx + cw + 8, cy + ch + 8), fill=(*accent, 120))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=18))
        bg = Image.alpha_composite(bg, glow)

        shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.rectangle((cx + 16, cy + 20, cx + cw + 16, cy + ch + 20), fill=(0, 0, 0, 210))
        shadow = shadow.filter(ImageFilter.GaussianBlur(radius=16))
        bg = Image.alpha_composite(bg, shadow)

        bg.paste(card.convert("RGBA"), (cx, cy))
        d = ImageDraw.Draw(bg)
        bw = 4 if style_id != "slide_panel" else 3
        d.rectangle((cx - bw, cy - bw, cx + cw + bw, cy + ch + bw), outline=(*accent, 255), width=bw)

        if caption:
            f_cap = _font("condensed", 52)
            _draw_centered_text(d, caption.upper(), cy + ch + 26, f_cap, (*accent, 255), shadow=3, tracking=3)
        return bg.convert("RGB")

    if style_id == "ken_burns":
        img = _fit_cover(src, W, H)
        img = ImageEnhance.Color(img).enhance(0.76)
        img = ImageEnhance.Contrast(img).enhance(1.12)
        img = ImageEnhance.Brightness(img).enhance(0.90)
        out = _apply_vignette(img, 0.58)
        if caption:
            d = ImageDraw.Draw(out)
            _draw_centered_text(d, caption.upper(), H - 135, _font("condensed", 56), (*GOLD, 255), shadow=4, tracking=2)
        return out.convert("RGB")

    if style_id == "spotlight":
        bg = _dark_cinematic_bg(None)
        bg = _add_gold_particles(bg, seed=77, count=55)
        portrait = _fit_contain(src, 900, 920)
        pw, ph = portrait.size
        # Soft radial feather mask around portrait
        mask = Image.new("L", (pw, ph), 0)
        md = ImageDraw.Draw(mask)
        md.ellipse((20, 10, pw - 20, ph - 10), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(radius=38))
        px = (W - pw) // 2 if not caption else int(W * 0.08)
        py = (H - ph) // 2 + 20
        bg.paste(portrait.convert("RGBA"), (px, py), mask)
        if caption:
            d = ImageDraw.Draw(bg)
            f_big = _font("condensed", 96)
            d.text((int(W * 0.56), int(H * 0.42)), caption.upper(), font=f_big, fill=(*WHITE, 255))
        return bg.convert("RGB")

    if style_id == "pointer_arrow":
        bg = _dark_cinematic_bg(bg_src, dim=0.25, blur=14)
        card = _fit_contain(src, 1180, 680)
        cw, ch = card.size
        cx = (W - cw) // 2
        cy = (H - ch) // 2
        bg.paste(card.convert("RGBA"), (cx, cy))
        d = ImageDraw.Draw(bg)
        d.rectangle((cx - 3, cy - 3, cx + cw + 3, cy + ch + 3), outline=(*GOLD, 255), width=3)
        tx = int(cx + cw * max(0.15, min(0.85, arrow_x)))
        ty = int(cy + ch * max(0.15, min(0.85, arrow_y)))
        sx = min(W - 140, tx + 290)
        sy = max(120, ty - 140)
        ctrl = ((sx + tx) // 2, sy - 50)
        _draw_curved_arrow(d, (sx, sy), ctrl, (tx, ty), color=WHITE, width=7)
        label = (caption or "KEY DETAIL").upper()
        f_lbl = _font("condensed", 56)
        d.text((sx - 10, sy - 70), label, font=f_lbl, fill=(*GOLD_BRIGHT, 255))
        return bg.convert("RGB")

    if style_id == "vs_split":
        src2 = Image.open(second_image_path).convert("RGB") if second_image_path and Path(second_image_path).exists() else src
        left_img = ImageEnhance.Brightness(ImageEnhance.Color(_fit_cover(src, W, H)).enhance(0.72)).enhance(0.78)
        right_img = ImageEnhance.Brightness(ImageEnhance.Color(_fit_cover(src2, W, H)).enhance(0.72)).enhance(0.78)
        # Diagonal mask
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        md.polygon([(W // 2 + 80, 0), (W, 0), (W, H), (W // 2 - 80, H)], fill=255)
        comp = Image.composite(right_img, left_img, mask)
        comp = _apply_vignette(comp, 0.55)
        d = ImageDraw.Draw(comp)
        # Diagonal gold divider
        d.line([(W // 2 + 80, 0), (W // 2 - 80, H)], fill=(*GOLD_BRIGHT, 255), width=8)
        # Circular VS badge
        r = 54
        d.ellipse((W // 2 - r, H // 2 - r, W // 2 + r, H // 2 + r), fill=(12, 14, 18, 245), outline=(*GOLD_BRIGHT, 255), width=5)
        f_vs = _font("condensed", 44)
        bb = d.textbbox((0, 0), "VS", font=f_vs)
        d.text((W // 2 - (bb[2] - bb[0]) // 2, H // 2 - (bb[3] - bb[1]) // 2 - 6), "VS", font=f_vs, fill=(*GOLD_BRIGHT, 255))
        f_lbl = _font("condensed", 58)
        l_txt = (caption or "THREAT").upper()
        r_txt = (right_caption or "DESECRATION").upper()
        d.text((int(W * 0.22), int(H * 0.76)), l_txt, font=f_lbl, fill=(*GOLD_BRIGHT, 255))
        d.text((int(W * 0.65), int(H * 0.76)), r_txt, font=f_lbl, fill=(*CRIMSON, 255))
        return comp.convert("RGB")

    return _fit_cover(src, W, H)


def render_chapter_card(number: str, title: str, bg_image: Optional[Path] = None) -> Image.Image:
    """Render The Twisted Takes chapter card: CHAPTER 01 over big gold serif title + drifting particles."""
    src = Image.open(bg_image).convert("RGB") if bg_image and Path(bg_image).exists() else None
    bg = _dark_cinematic_bg(src, dim=0.22, blur=10)
    bg = _add_gold_particles(bg, seed=int(number) if number.isdigit() else 11, count=75)
    d = ImageDraw.Draw(bg)
    f_sub = _font("serif", 42)
    f_main = _font("serif", 118)
    _draw_centered_text(d, f"CHAPTER {number}".upper(), int(H * 0.40), f_sub, (*GOLD, 255), shadow=3, tracking=10)
    _draw_centered_text(d, title.upper(), int(H * 0.48), f_main, (*GOLD_BRIGHT, 255), shadow=6, tracking=5)
    return bg.convert("RGB")


def render_keyword_overlay(text: str, color_name: str = "gold") -> Image.Image:
    """Render transparent 1920x1080 RGBA overlay for center kinetic key-word pop-up."""
    color_map = {"gold": GOLD_BRIGHT, "red": CRIMSON, "teal": TEAL, "white": WHITE}
    col = color_map.get(color_name.lower(), GOLD_BRIGHT)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # Subtle dark band behind text for readability
    band = Image.new("RGBA", (W, H), (0, 0, 0, 72))
    layer = Image.alpha_composite(layer, band)
    d = ImageDraw.Draw(layer)
    f_big = _font("condensed", 142)
    txt = text.upper()
    bb = d.textbbox((0, 0), txt, font=f_big)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x = (W - tw) // 2
    y = (H - th) // 2 - 14
    # Glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.text((x, y), txt, font=f_big, fill=(*col, 140))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=14))
    layer = Image.alpha_composite(layer, glow)
    d = ImageDraw.Draw(layer)
    d.text((x + 6, y + 6), txt, font=f_big, fill=(0, 0, 0, 220))
    d.text((x, y), txt, font=f_big, fill=(*col, 255))
    return layer


def render_left_callout_overlay(eyebrow: str, line1: str, highlight: str, color_name: str = "gold") -> Image.Image:
    """Render Twisted Takes left-aligned highlight callout card with slanted gold/crimson bar."""
    bar_col = CRIMSON if color_name.lower() == "red" else (212, 155, 42)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x = 180
    y = 400
    f_eye = _font("serif", 34)
    f_l1 = _font("condensed", 72)
    f_hi = _font("condensed", 76)

    d.text((x + 2, y + 2), eyebrow.upper(), font=f_eye, fill=(0, 0, 0, 200))
    d.text((x, y), eyebrow.upper(), font=f_eye, fill=(*GOLD_BRIGHT, 255))

    y1 = y + 48
    d.text((x + 4, y1 + 4), line1.upper(), font=f_l1, fill=(0, 0, 0, 220))
    d.text((x, y1), line1.upper(), font=f_l1, fill=(*WHITE, 255))

    y2 = y1 + 88
    hi_txt = highlight.upper()
    bb = d.textbbox((0, 0), hi_txt, font=f_hi)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad_x, pad_y = 22, 10
    # Slightly slanted parallelogram highlight bar
    poly = [
        (x - pad_x + 12, y2 - pad_y),
        (x + tw + pad_x + 16, y2 - pad_y),
        (x + tw + pad_x - 4, y2 + th + pad_y + 12),
        (x - pad_x - 8, y2 + th + pad_y + 12),
    ]
    d.polygon(poly, fill=(*bar_col, 245))
    d.text((x + 4, y2 - 2), hi_txt, font=f_hi, fill=(*WHITE, 255))
    return layer


def render_end_screen(channel_name: str = "THEORY STUDIO") -> Image.Image:
    """Render Twisted Takes dark obsidian end screen with gold SUBSCRIBE ring & two video boxes."""
    bg = _dark_cinematic_bg(None)
    bg = _add_gold_particles(bg, seed=99, count=85)
    d = ImageDraw.Draw(bg)
    _draw_centered_text(d, channel_name.upper(), 110, _font("serif", 76), (*GOLD_BRIGHT, 255), shadow=4, tracking=8)
    # Center SUBSCRIBE gold circle
    r = 115
    cx, cy = W // 2, 540
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(10, 12, 16, 230), outline=(*GOLD_BRIGHT, 255), width=5)
    _draw_centered_text(d, "SUBSCRIBE", cy - 22, _font("serif", 34), (*GOLD_BRIGHT, 255), shadow=2, tracking=3)
    # Flanking 16:9 boxes
    bw, bh = 500, 280
    for bx, label in [(140, "NEXT THEORY"), (W - 140 - bw, "WATCH NEXT")]:
        by = 400
        d.rectangle((bx, by, bx + bw, by + bh), fill=(14, 18, 22, 210), outline=(*GOLD, 255), width=4)
        f_sm = _font("condensed", 34)
        bb = d.textbbox((0, 0), label, font=f_sm)
        d.text((bx + (bw - (bb[2] - bb[0])) // 2, by + bh + 22), label, font=f_sm, fill=(*WHITE, 220))
    return bg.convert("RGB")
