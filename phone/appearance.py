"""Colour palettes for the NEXUS phone client ("Nexus Noir" and friends).

Pure Python on purpose: unit tests and the APK import this module without Kivy.
``THEME_PRESETS`` uses the ``c_*`` keys the client binds to in KV.

Theme set restored from Nexus Noir (d77f135): Nexus Noir, Karmazyn, AMOLED,
Laguna, Zorza, Jasny, Piasek — plus extra dark looks kept for choice.
"""
from __future__ import annotations


def _rgb(hex_color: str, alpha: float = 1.0) -> tuple:
    h = hex_color.lstrip("#")
    return (
        int(h[0:2], 16) / 255.0,
        int(h[2:4], 16) / 255.0,
        int(h[4:6], 16) / 255.0,
        alpha,
    )


def mix(a, b, t: float) -> tuple:
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(4))


def on_accent_color(rgba) -> tuple:
    """Readable text colour (dark or light) for a given background."""
    r, g, b = rgba[:3]
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if luminance >= 0.60:
        return (0.11, 0.09, 0.09, 1.0)
    return (0.98, 0.96, 0.96, 1.0)


DEFAULT_THEME = "Nexus Noir"
DEFAULT_ACCENT = "theme"

# Ported from d77f135 THEMES (+ labels as display names).
_PALETTES = {
    "Nexus Noir": dict(
        bg="#0B0A10", panel="#14121C", input="#171522", assist="#1C1928",
        user="#6E5CC4", accent="#6E5CC4", text="#F5F3FA", muted="#A89FBE",
        line="#2A2540", focus="#7EB6C9",
    ),
    "Karmazyn": dict(
        bg="#100C0E", panel="#1A1416", input="#1C1618", assist="#221C1E",
        user="#8A4450", accent="#A85562", text="#F6F1F2", muted="#B3A4A6",
        line="#3A2C30", focus="#C4A0A6",
    ),
    "AMOLED": dict(
        bg="#000000", panel="#101014", input="#0C0C10", assist="#16161C",
        user="#5C4E92", accent="#7A6AAB", text="#F4F4F8", muted="#9A9AA6",
        line="#2A2A34", focus="#7EB6C9",
    ),
    "Laguna": dict(
        bg="#0C1416", panel="#142022", input="#122022", assist="#1A2A2C",
        user="#2A6568", accent="#3D7A76", text="#E7F3F2", muted="#8AABAA",
        line="#243A3C", focus="#7EB6C9",
    ),
    "Zorza": dict(
        bg="#100E16", panel="#181622", input="#16141E", assist="#201C2C",
        user="#5C4E86", accent="#7A6AAB", text="#F3F0F8", muted="#A79FBA",
        line="#2C2840", focus="#7EB6C9",
    ),
    "Jasny": dict(
        bg="#F6F4F8", panel="#FFFFFF", input="#E8E4F0", assist="#EFEDF3",
        user="#E4DDF4", accent="#5C4E92", text="#1C1824", muted="#5E5870",
        line="#DDD8E6", focus="#3E6E80",
    ),
    "Piasek": dict(
        bg="#F3EDE4", panel="#FFF9F2", input="#EADFC8", assist="#F0E6D8",
        user="#E7D3C0", accent="#8C5A3C", text="#2A2118", muted="#6E5E50",
        line="#E0D4C4", focus="#5E6E68",
    ),
    "Neon Spray": dict(
        bg="#0A0A12", panel="#12121C", input="#101018", assist="#181824",
        user="#00E5FF", accent="#FF2E63", text="#F0F0FF", muted="#8A8AAA",
        line="#2A2A40", focus="#00FF9F",
    ),
    "Sunset Spray": dict(
        bg="#1A0E12", panel="#241418", input="#201216", assist="#2C1A1E",
        user="#FF6B35", accent="#FF9F1C", text="#FFF5F0", muted="#C4A89A",
        line="#3A2428", focus="#FF6B9D",
    ),
    "Ocean Spray": dict(
        bg="#081418", panel="#0E1C22", input="#0C1A20", assist="#142428",
        user="#00B4D8", accent="#48CAE4", text="#E0F7FA", muted="#7A9AAA",
        line="#1A3038", focus="#90E0EF",
    ),
    "Forest Spray": dict(
        bg="#0C1410", panel="#141C16", input="#121A14", assist="#1A241C",
        user="#2D6A4F", accent="#40916C", text="#E8F5E9", muted="#8AAA92",
        line="#243028", focus="#74C69D",
    ),
    "Cyber Spray": dict(
        bg="#050510", panel="#0C0C1C", input="#0A0A18", assist="#141428",
        user="#7B2CBF", accent="#9D4EDD", text="#F0E6FF", muted="#A08AC4",
        line="#201C40", focus="#C77DFF",
    ),
    "Rose Spray": dict(
        bg="#140C10", panel="#1C1216", input="#1A1014", assist="#24181C",
        user="#C9184A", accent="#FF4D6D", text="#FFF0F3", muted="#C4A0A8",
        line="#3A2028", focus="#FF8FA3",
    ),
}

ACCENTS = {
    "theme": {"label": "Z motywu", "rgba": None},
    "crimson": {"label": "Karmazyn", "rgba": _rgb("#C42534")},
    "gold": {"label": "Złoto", "rgba": _rgb("#D9A441")},
    "teal": {"label": "Morski", "rgba": _rgb("#1FA89A")},
    "blue": {"label": "Błękit", "rgba": _rgb("#3D74E8")},
    "violet": {"label": "Fiolet", "rgba": _rgb("#8A5CF6")},
    "green": {"label": "Zieleń", "rgba": _rgb("#2E9E55")},
    "neon": {"label": "Neon", "rgba": _rgb("#00FF9F")},
    "orange": {"label": "Pomarańcz", "rgba": _rgb("#FF6B35")},
    "pink": {"label": "Róż", "rgba": _rgb("#FF4D6D")},
    "cyan": {"label": "Cyjan", "rgba": _rgb("#00E5FF")},
    "amber": {"label": "Bursztyn", "rgba": _rgb("#FF9F1C")},
}


def _preset(p: dict) -> dict:
    bg, accent = _rgb(p["bg"]), _rgb(p["accent"])
    return {
        "c_bg": bg,
        "c_bg_top": mix(bg, accent, 0.07),
        "c_panel": _rgb(p["panel"]),
        "c_panel_hi": _rgb(p["input"]),
        "c_assist": _rgb(p["assist"]),
        "c_user": _rgb(p["user"]),
        "c_accent": accent,
        "c_accent_dim": mix(accent, bg, 0.55),
        "c_text": _rgb(p["text"]),
        "c_muted": _rgb(p["muted"]),
        "c_line": _rgb(p["line"]),
        "c_focus": _rgb(p["focus"]),
        "mark": accent,
        "mark_core": mix(accent, (1, 1, 1, 1), 0.28),
    }


NOIR_PRESETS = {name: _preset(p) for name, p in _PALETTES.items()}

# Legacy display name from earlier builds → Karmazyn.
THEME_ALIASES = {
    "Crimson Night": "Karmazyn",
    "crimson": "Karmazyn",
    "noir": "Nexus Noir",
    "light": "Jasny",
    "sand": "Piasek",
    "lagoon": "Laguna",
    "aurora": "Zorza",
    "amoled": "AMOLED",
    "neon": "Neon Spray",
    "sunset": "Sunset Spray",
    "ocean": "Ocean Spray",
    "forest": "Forest Spray",
    "cyber": "Cyber Spray",
    "rose": "Rose Spray",
    "spray": "Neon Spray",
}


def canonicalize_theme(name: str) -> str:
    if not isinstance(name, str) or not name:
        return DEFAULT_THEME
    if name in NOIR_PRESETS:
        return name
    return THEME_ALIASES.get(name, name)


def with_accent(colors: dict, accent_id: str) -> dict:
    """Return ``colors`` re-tinted with the chosen accent ("theme" = unchanged)."""
    spec = ACCENTS.get(accent_id)
    if not spec or spec["rgba"] is None:
        return dict(colors)
    accent = spec["rgba"]
    out = dict(colors)
    out["c_accent"] = accent
    out["c_accent_dim"] = mix(accent, colors["c_bg"], 0.55)
    out["c_user"] = mix(accent, colors["c_bg"], 0.25)
    out["mark"] = accent
    out["mark_core"] = mix(accent, (1, 1, 1, 1), 0.28)
    return out


def contrast_ratio(a, b) -> float:
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    def lum(rgba):
        r, g, bl = (lin(x) for x in rgba[:3])
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl

    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)
