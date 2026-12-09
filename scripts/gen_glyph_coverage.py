"""Regenerate nexus_ui/glyph_coverage.py from Kivy's bundled fonts.

Dev-only helper (needs `pip install fonttools kivy`). The app itself never
imports fontTools; it only reads the generated range tables.
"""
from __future__ import annotations

import os
from pathlib import Path

import kivy
from fontTools.ttLib import TTFont

FONTS = Path(os.path.dirname(kivy.__file__)) / "data" / "fonts"
OUT = Path(__file__).resolve().parent.parent / "nexus_ui" / "glyph_coverage.py"


def cmap(name: str) -> set:
    return set(TTFont(str(FONTS / name)).getBestCmap())


def ranges(points: set) -> list:
    items = sorted(points)
    out, start, prev = [], items[0], items[0]
    for cp in items[1:]:
        if cp == prev + 1:
            prev = cp
            continue
        out.append((start, prev))
        start = prev = cp
    out.append((start, prev))
    return out


def fmt(name: str, rng: list) -> str:
    rows = ["{} = (".format(name)]
    for i in range(0, len(rng), 6):
        rows.append("    " + " ".join("(0x{:04X}, 0x{:04X}),".format(a, b) for a, b in rng[i:i + 6]))
    rows.append(")")
    return "\n".join(rows)


def main() -> None:
    roboto = cmap("Roboto-Regular.ttf")
    for style in ("Roboto-Bold.ttf", "Roboto-Italic.ttf", "Roboto-BoldItalic.ttf"):
        roboto &= cmap(style)
    dejavu = cmap("DejaVuSans.ttf")
    body = [
        '"""Glyph coverage of the fonts Kivy bundles (generated; do not edit).',
        "",
        "Regenerate with: python scripts/gen_glyph_coverage.py",
        "ROBOTO_RANGES: code points every Roboto style (the default Label font) draws.",
        "DEJAVU_RANGES: code points DejaVuSans (also bundled with Kivy) draws.",
        '"""',
        "",
        fmt("ROBOTO_RANGES", ranges(roboto)),
        "",
        fmt("DEJAVU_RANGES", ranges(dejavu)),
        "",
    ]
    OUT.write_text("\n".join(body), encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
