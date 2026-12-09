#!/usr/bin/env python3
"""Draw the NEXUS launcher icon and portrait presplash (v3).

Brand: near-black #0B0A10 (Nexus Noir), violet #8B5CF6, cool rim, large N.
v3 is intentionally louder than v2 so launcher tiles and native splash read
as a new release (bigger mark, stronger glow, tracked wordmark).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "phone" / "assets"
BG = (11, 10, 16, 255)  # #0B0A10
ACCENT = (139, 92, 246, 255)  # #8B5CF6
ACCENT_SOFT = (196, 168, 255, 255)
FG = (250, 248, 255, 255)
MUTED = (168, 158, 190, 255)
HIGHLIGHT = (140, 210, 230, 220)
FONT_BOLD = "/usr/share/fonts/truetype/macos/Inter-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/macos/Inter-Regular.ttf"
FONT_SEMI = "/usr/share/fonts/truetype/macos/Inter-SemiBold.ttf"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)


def _diamond(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill) -> None:
    draw.polygon(
        [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)],
        fill=fill,
    )


def draw_mark(base: Image.Image, cx: float, cy: float, diameter: float, *, glow: float = 1.0) -> None:
    glow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)
    reach = diameter * (0.62 + 0.28 * glow)
    glow_draw.ellipse(
        [cx - reach, cy - reach, cx + reach, cy + reach],
        fill=(139, 92, 246, int(70 * glow)),
    )
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(10, int(diameter * 0.1))))
    base.alpha_composite(glow_layer)

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    radius = diameter / 2
    box = [cx - radius, cy - radius, cx + radius, cy + radius]

    # Soft outer halo.
    draw.ellipse(box, outline=ACCENT_SOFT, width=max(3, int(diameter * 0.05)))

    # Primary violet band.
    band = diameter * 0.125
    inner_box = [
        cx - radius + band * 0.32,
        cy - radius + band * 0.32,
        cx + radius - band * 0.32,
        cy + radius - band * 0.32,
    ]
    draw.ellipse(inner_box, outline=ACCENT, width=max(4, int(band)))

    # Core disc.
    core_inset = diameter * 0.20
    draw.ellipse(
        [
            cx - radius + core_inset,
            cy - radius + core_inset,
            cx + radius - core_inset,
            cy + radius - core_inset,
        ],
        fill=BG,
    )

    # Cool highlight arc.
    ring = max(3, int(diameter * 0.025))
    draw.arc(inner_box, start=205, end=335, fill=HIGHLIGHT, width=ring)

    # Cardinal nexus nodes.
    node_r = max(3.0, diameter * 0.032)
    node_orbit = radius - band * 0.5
    for ox, oy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        _diamond(
            draw,
            cx + ox * node_orbit,
            cy + oy * node_orbit,
            node_r,
            ACCENT_SOFT,
        )

    font = _font(FONT_BOLD, int(diameter * 0.48))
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
    vignette = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vignette)
    vdraw.ellipse(
        [size * 0.04, size * 0.04, size * 0.96, size * 0.96],
        fill=(28, 18, 48, 110),
    )
    vignette = vignette.filter(ImageFilter.GaussianBlur(radius=size * 0.1))
    image.alpha_composite(vignette)
    draw_mark(image, size / 2, size / 2, size * 0.78, glow=0.45)
    return image.convert("RGB")


def presplash(width: int = 1080, height: int = 1920) -> Image.Image:
    image = Image.new("RGBA", (width, height), BG)
    wash = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    wdraw = ImageDraw.Draw(wash)
    wdraw.rectangle([0, 0, width, int(height * 0.62)], fill=(32, 20, 54, 100))
    wdraw.ellipse(
        [width * 0.05, height * 0.12, width * 0.95, height * 0.62],
        fill=(139, 92, 246, 36),
    )
    wash = wash.filter(ImageFilter.GaussianBlur(radius=110))
    image.alpha_composite(wash)

    mark = width * 0.48
    cx = width / 2
    cy = height * 0.36
    draw_mark(image, cx, cy, mark, glow=1.0)
    draw = ImageDraw.Draw(image)
    word = _font(FONT_BOLD, 108)
    draw_tracked(draw, "NEXUS", cy + mark * 0.66, word, FG, 26, cx)
    line_y = cy + mark * 0.66 + 136
    draw.rounded_rectangle(
        [cx - 72, line_y, cx + 72, line_y + 6],
        radius=3,
        fill=ACCENT,
    )
    tag = _font(FONT_SEMI if Path(FONT_SEMI).is_file() else FONT_REGULAR, 36)
    tag_text = "Lokalny mózg · czat · narzędzia"
    tag_w = tag.getlength(tag_text)
    draw.text((cx - tag_w / 2, line_y + 36), tag_text, font=tag, fill=MUTED)
    load = _font(FONT_SEMI if Path(FONT_SEMI).is_file() else FONT_REGULAR, 30)
    load_text = "Startuję NEXUS…"
    load_w = load.getlength(load_text)
    draw.text((cx - load_w / 2, height * 0.82), load_text, font=load, fill=ACCENT_SOFT)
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
