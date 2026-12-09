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

# Full personalization catalog. Default = matte violet on night black.
_PALETTES = {
    "Nexus Noir": dict(
        bg="#0B0A10", panel="#12101A", input="#191522", assist="#171321",
        user="#39265F", accent="#8055D6", text="#F7F4FC", muted="#A79BBE",
        line="#2C2340", focus="#B99BFF",
    ),
    "Noc": dict(
        bg="#050508", panel="#0E0E14", input="#14141C", assist="#121218",
        user="#2E2450", accent="#6E55B8", text="#F2F0F7", muted="#8E889E",
        line="#22202C", focus="#A898E0",
    ),
    "AMOLED": dict(
        bg="#000000", panel="#101014", input="#0C0C10", assist="#16161C",
        user="#5C4E92", accent="#7A6AAB", text="#F4F4F8", muted="#9A9AA6",
        line="#2A2A34", focus="#7EB6C9",
    ),
    "Karmazyn": dict(
        bg="#100C0E", panel="#1A1416", input="#1C1618", assist="#221C1E",
        user="#8A4450", accent="#A85562", text="#F6F1F2", muted="#B3A4A6",
        line="#3A2C30", focus="#C4A0A6",
    ),
    "Rubin": dict(
        bg="#12080C", panel="#1C1014", input="#241418", assist="#221216",
        user="#7A3040", accent="#C43A52", text="#F8F1F3", muted="#B39AA0",
        line="#3A2228", focus="#E08A9A",
    ),
    "Indygo": dict(
        bg="#080A16", panel="#101428", input="#141830", assist="#12162A",
        user="#3A4880", accent="#5B6FE8", text="#F0F2FC", muted="#949AB8",
        line="#242A48", focus="#9AA8FF",
    ),
    "Szafir": dict(
        bg="#061018", panel="#0C1A24", input="#102230", assist="#0E1E2A",
        user="#1E5A78", accent="#2F8FD6", text="#EAF4FA", muted="#87A4B4",
        line="#1C3444", focus="#7EC4F0",
    ),
    "Laguna": dict(
        bg="#0C1416", panel="#142022", input="#122022", assist="#1A2A2C",
        user="#2A6568", accent="#3D7A76", text="#E7F3F2", muted="#8AABAA",
        line="#243A3C", focus="#7EB6C9",
    ),
    "Mięta": dict(
        bg="#071210", panel="#0E1C18", input="#12241E", assist="#10201A",
        user="#2A6A58", accent="#2FA88A", text="#EAF7F2", muted="#8AB0A4",
        line="#1E3A32", focus="#7ED8BC",
    ),
    "Las": dict(
        bg="#07100A", panel="#101A12", input="#142016", assist="#121C14",
        user="#2E6A40", accent="#3FA65E", text="#EEF7F0", muted="#90B098",
        line="#244030", focus="#86D49A",
    ),
    "Zorza": dict(
        bg="#100E16", panel="#181622", input="#16141E", assist="#201C2C",
        user="#5C4E86", accent="#7A6AAB", text="#F3F0F8", muted="#A79FBA",
        line="#2C2840", focus="#7EB6C9",
    ),
    "Ember": dict(
        bg="#100804", panel="#1A1008", input="#221408", assist="#1C1208",
        user="#8A4820", accent="#E07028", text="#FAF3EA", muted="#B89A80",
        line="#3A2818", focus="#F0A868",
    ),
    "Koral": dict(
        bg="#140A0A", panel="#1E1212", input="#261616", assist="#201414",
        user="#8A4040", accent="#E06060", text="#FAF0F0", muted="#B89898",
        line="#3A2424", focus="#F09898",
    ),
    "Grafit": dict(
        bg="#0C0C0E", panel="#161618", input="#1C1C1E", assist="#18181A",
        user="#4A4A52", accent="#8A9AA8", text="#F0F0F2", muted="#8E8E96",
        line="#2A2A2E", focus="#B0BCC8",
    ),
    "Sepia": dict(
        bg="#14100C", panel="#1E1812", input="#262016", assist="#221C14",
        user="#7A6040", accent="#C49A5A", text="#F7F1E6", muted="#A89880",
        line="#3A3224", focus="#E0C090",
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
    "Perła": dict(
        bg="#F4F6F8", panel="#FFFFFF", input="#E6ECF0", assist="#EEF2F4",
        user="#D8E4EE", accent="#3E6E90", text="#182028", muted="#5A6870",
        line="#D2DAE0", focus="#5A90B0",
    ),
}

# Full accent wheel — „Z motywu” keeps the selected theme accent.
ACCENTS = {
    "theme": {"label": "Z motywu", "rgba": None},
    "violet": {"label": "Fiolet", "rgba": _rgb("#7B5CD6")},
    "indigo": {"label": "Indygo", "rgba": _rgb("#5B6FE8")},
    "blue": {"label": "Błękit", "rgba": _rgb("#3D74E8")},
    "cyan": {"label": "Cyjan", "rgba": _rgb("#2AABB8")},
    "teal": {"label": "Morski", "rgba": _rgb("#1FA89A")},
    "green": {"label": "Zieleń", "rgba": _rgb("#2E9E55")},
    "lime": {"label": "Limonka", "rgba": _rgb("#8BC34A")},
    "gold": {"label": "Złoto", "rgba": _rgb("#D9A441")},
    "orange": {"label": "Pomarańcz", "rgba": _rgb("#E07028")},
    "coral": {"label": "Koral", "rgba": _rgb("#E06060")},
    "crimson": {"label": "Karmazyn", "rgba": _rgb("#C42534")},
    "rose": {"label": "Róż", "rgba": _rgb("#D45A8A")},
    "magenta": {"label": "Magenta", "rgba": _rgb("#C44AB0")},
    "slate": {"label": "Stal", "rgba": _rgb("#8A9AA8")},
    "silver": {"label": "Srebro", "rgba": _rgb("#C0C4CC")},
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

# Legacy display names from earlier builds.
THEME_ALIASES = {
    "Crimson Night": "Karmazyn",
    "crimson": "Karmazyn",
    "noir": "Nexus Noir",
    "light": "Jasny",
    "sand": "Piasek",
    "lagoon": "Laguna",
    "aurora": "Zorza",
    "amoled": "AMOLED",
    "Graphite": "Grafit",
    "graphite": "Grafit",
    "Forest": "Las",
    "forest": "Las",
    "Ocean": "Szafir",
    "ocean": "Szafir",
    "night": "Noc",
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
