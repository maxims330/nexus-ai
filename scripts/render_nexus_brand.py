#!/usr/bin/env python3
"""Draw the NEXUS launcher icon and portrait presplash.

Brand: near-black #09070A, crimson ring, off-white N. Same geometry as the
in-app mark so the native splash and the first Kivy frame agree.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "phone" / "assets"
BG = (9, 7, 10, 255)
ACCENT = (196, 37, 52, 255)
FG = (246, 241, 241, 255)
MUTED = (179, 154, 156, 255)
FONT_BOLD = "/usr/share/fonts/truetype/macos/Inter-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/macos/Inter-Regular.ttf"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def draw_mark(base: Image.Image, cx: float, cy: float, diameter: float, *, glow: float = 1.0) -> None:
    glow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)
    reach = diameter * (0.62 + 0.28 * glow)
    glow_draw.ellipse(
        [cx - reach, cy - reach, cx + reach, cy + reach],
        fill=(196, 37, 52, int(70 * glow)),
    )
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(6, int(diameter * 0.07))))
    base.alpha_composite(glow_layer)

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    radius = diameter / 2
    box = [cx - radius, cy - radius, cx + radius, cy + radius]
    draw.ellipse(box, fill=ACCENT)
    inset = diameter * 0.155
    draw.ellipse(
        [cx - radius + inset, cy - radius + inset, cx + radius - inset, cy + radius - inset],
        fill=BG,
    )
    # Thin highlight on the upper ring so the mark reads at launcher size.
    highlight = (232, 120, 128, 180)
    ring = max(2, int(diameter * 0.018))
    draw.arc(box, start=206, end=334, fill=highlight, width=ring)

    font = _font(FONT_BOLD, int(diameter * 0.46))
    bbox = font.getbbox("N")
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    draw.text(
        (cx - width / 2 - bbox[0], cy - height / 2 - bbox[1] - diameter * 0.02),
        "N",
        font=font,
        fill=FG,
    )
    base.alpha_composite(overlay)


def draw_tracked(draw, text, y, font, fill, tracking, center_x):
    widths = [font.getlength(char) for char in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = center_x - total / 2
    for char, width in zip(text, widths):
        draw.text((x, y), char, font=font, fill=fill)
        x += width + tracking


def icon(size: int = 512) -> Image.Image:
    image = Image.new("RGBA", (size, size), BG)
    # Keep the launcher tile near-black; the splash carries the stronger glow.
    draw_mark(image, size / 2, size / 2, size * 0.74, glow=0.22)
    return image.convert("RGB")


def presplash(width: int = 1080, height: int = 1920) -> Image.Image:
    image = Image.new("RGBA", (width, height), BG)
    mark = width * 0.46
    cx = width / 2
    cy = height * 0.40
    draw_mark(image, cx, cy, mark)
    draw = ImageDraw.Draw(image)
    word = _font(FONT_BOLD, 92)
    draw_tracked(draw, "NEXUS", cy + mark * 0.62, word, FG, 18, cx)
    line_y = cy + mark * 0.62 + 120
    draw.rounded_rectangle(
        [cx - 72, line_y, cx + 72, line_y + 6],
        radius=3,
        fill=ACCENT,
    )
    tag = _font(FONT_REGULAR, 36)
    tag_text = "Osobisty asystent AI"
    tag_w = tag.getlength(tag_text)
    draw.text((cx - tag_w / 2, line_y + 28), tag_text, font=tag, fill=MUTED)
    return image.convert("RGB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    brand = icon()
    brand.save(OUT / "nexus_icon.png", optimize=True)
    brand.save(OUT / "icon.png", optimize=True)
    presplash().save(OUT / "nexus_presplash.png", optimize=True)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
