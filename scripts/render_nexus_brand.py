#!/usr/bin/env python3
"""Draw the NEXUS launcher icon and portrait presplash.

Brand: near-black #0B0A10 (Nexus Noir), violet ring #8055D6, cool highlight,
off-white N. Geometry matches the in-app NexusMark so native splash and the
first Kivy frame agree. v2 mark uses a thinner outer halo + diamond node
accents so the launcher tile is distinct from the old flat purple disc.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "phone" / "assets"
BG = (11, 10, 16, 255)  # #0B0A10
ACCENT = (128, 85, 214, 255)  # #8055D6 Nexus Noir
ACCENT_SOFT = (185, 155, 255, 255)  # #B99BFF focus
FG = (247, 244, 252, 255)  # #F7F4FC
MUTED = (167, 155, 190, 255)  # #A79BBE
HIGHLIGHT = (126, 182, 201, 200)  # cool rim light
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
    reach = diameter * (0.58 + 0.22 * glow)
    glow_draw.ellipse(
        [cx - reach, cy - reach, cx + reach, cy + reach],
        fill=(128, 85, 214, int(48 * glow)),
    )
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(8, int(diameter * 0.08))))
    base.alpha_composite(glow_layer)

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    radius = diameter / 2
    box = [cx - radius, cy - radius, cx + radius, cy + radius]

    # Soft outer halo ring (new vs old solid disc).
    outer = diameter * 0.045
    draw.ellipse(box, outline=ACCENT_SOFT, width=max(2, int(outer)))

    # Primary violet band.
    band = diameter * 0.11
    inner_box = [
        cx - radius + band * 0.35,
        cy - radius + band * 0.35,
        cx + radius - band * 0.35,
        cy + radius - band * 0.35,
    ]
    draw.ellipse(inner_box, outline=ACCENT, width=max(3, int(band)))

    # Core disc.
    core_inset = diameter * 0.22
    draw.ellipse(
        [
            cx - radius + core_inset,
            cy - radius + core_inset,
            cx + radius - core_inset,
            cy + radius - core_inset,
        ],
        fill=BG,
    )

    # Cool highlight arc on the upper ring.
    ring = max(2, int(diameter * 0.02))
    draw.arc(inner_box, start=210, end=330, fill=HIGHLIGHT, width=ring)

    # Four tiny nexus nodes on the cardinal points of the ring.
    node_r = max(2.5, diameter * 0.028)
    node_orbit = radius - band * 0.55
    for ox, oy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
        _diamond(
            draw,
            cx + ox * node_orbit,
            cy + oy * node_orbit,
            node_r,
            ACCENT_SOFT,
        )

    font = _font(FONT_BOLD, int(diameter * 0.42))
    bbox = font.getbbox("N")
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    draw.text(
        (cx - width / 2 - bbox[0], cy - height / 2 - bbox[1] - diameter * 0.015),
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
    # Subtle vignette so the tile isn't a flat slab on Android launchers.
    vignette = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vignette)
    vdraw.ellipse(
        [size * 0.08, size * 0.08, size * 0.92, size * 0.92],
        fill=(18, 14, 28, 90),
    )
    vignette = vignette.filter(ImageFilter.GaussianBlur(radius=size * 0.08))
    image.alpha_composite(vignette)
    draw_mark(image, size / 2, size / 2, size * 0.70, glow=0.22)
    return image.convert("RGB")


def presplash(width: int = 1080, height: int = 1920) -> Image.Image:
    image = Image.new("RGBA", (width, height), BG)
    # Soft vertical wash so splash ≠ flat black rectangle.
    wash = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    wdraw = ImageDraw.Draw(wash)
    wdraw.rectangle(
        [0, 0, width, int(height * 0.55)],
        fill=(22, 16, 34, 70),
    )
    wash = wash.filter(ImageFilter.GaussianBlur(radius=90))
    image.alpha_composite(wash)

    mark = width * 0.42
    cx = width / 2
    cy = height * 0.38
    draw_mark(image, cx, cy, mark, glow=0.85)
    draw = ImageDraw.Draw(image)
    word = _font(FONT_BOLD, 96)
    draw_tracked(draw, "NEXUS", cy + mark * 0.68, word, FG, 20, cx)
    line_y = cy + mark * 0.68 + 124
    draw.rounded_rectangle(
        [cx - 56, line_y, cx + 56, line_y + 5],
        radius=3,
        fill=ACCENT,
    )
    tag = _font(FONT_SEMI if Path(FONT_SEMI).is_file() else FONT_REGULAR, 34)
    tag_text = "Twój lokalny asystent AI"
    tag_w = tag.getlength(tag_text)
    draw.text((cx - tag_w / 2, line_y + 32), tag_text, font=tag, fill=MUTED)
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
