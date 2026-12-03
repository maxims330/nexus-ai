"""Complete theme definitions. Mint is default; mint neon is primary accent."""

from __future__ import annotations

THEMES: dict[str, dict] = {
    "mint": {
        "label": "NEXUS MINT",
        "bg": (0.018, 0.027, 0.030, 1.0),
        "panel": (0.035, 0.055, 0.058, 1.0),
        "card": (0.055, 0.085, 0.085, 1.0),
        "card_press": (0.080, 0.130, 0.120, 1.0),
        "accent": (0.080, 0.460, 0.390, 1.0),
        "accent_press": (0.100, 0.570, 0.480, 1.0),
        "accent_line": (0.360, 0.950, 0.780, 0.96),
        "text": (0.925, 0.965, 0.955, 1.0),
        "muted": (0.560, 0.735, 0.695, 1.0),
        "hint": (0.390, 0.510, 0.490, 1.0),
        "cursor": (0.360, 0.950, 0.780, 1.0),
        "user_bar": (0.150, 0.420, 0.380, 0.90),
        "assistant_bar": (0.320, 0.920, 0.750, 0.95),
        "divider": (0.120, 0.300, 0.270, 0.82),
        "overlay": (0.0, 0.0, 0.0, 0.48),
        "splash_tint": (1.0, 1.0, 1.0, 0.86),
        "chat_tint": (1.0, 1.0, 1.0, 0.58),
    },
    "reactor": {
        "label": "REACTOR",
        "bg": (0.03, 0.05, 0.055, 1.0),
        "panel": (0.04, 0.07, 0.075, 1.0),
        "card": (0.06, 0.12, 0.13, 1.0),
        "card_press": (0.09, 0.18, 0.19, 1.0),
        "accent": (0.05, 0.48, 0.42, 1.0),
        "accent_press": (0.08, 0.58, 0.50, 1.0),
        "accent_line": (0.30, 0.95, 0.82, 0.92),
        "text": (0.93, 0.98, 0.97, 1.0),
        "muted": (0.40, 0.78, 0.72, 1.0),
        "hint": (0.35, 0.52, 0.50, 1.0),
        "cursor": (0.30, 0.95, 0.82, 1.0),
        "user_bar": (0.28, 0.45, 0.48, 0.78),
        "assistant_bar": (0.25, 0.90, 0.78, 0.90),
        "divider": (0.15, 0.50, 0.45, 0.78),
        "overlay": (0.0, 0.0, 0.0, 0.50),
        "splash_tint": (1.0, 1.0, 1.0, 0.78),
        "chat_tint": (1.0, 1.0, 1.0, 0.50),
    },
    "obsidian": {
        "label": "OBSIDIAN",
        "bg": (0.02, 0.02, 0.025, 1.0),
        "panel": (0.05, 0.05, 0.06, 1.0),
        "card": (0.09, 0.09, 0.11, 1.0),
        "card_press": (0.14, 0.14, 0.16, 1.0),
        "accent": (0.22, 0.24, 0.28, 1.0),
        "accent_press": (0.30, 0.32, 0.36, 1.0),
        "accent_line": (0.70, 0.72, 0.76, 0.85),
        "text": (0.92, 0.92, 0.94, 1.0),
        "muted": (0.55, 0.56, 0.60, 1.0),
        "hint": (0.45, 0.46, 0.50, 1.0),
        "cursor": (0.75, 0.78, 0.82, 1.0),
        "user_bar": (0.40, 0.40, 0.45, 0.72),
        "assistant_bar": (0.55, 0.58, 0.62, 0.82),
        "divider": (0.25, 0.26, 0.30, 0.75),
        "overlay": (0.0, 0.0, 0.0, 0.55),
        "splash_tint": (1.0, 1.0, 1.0, 0.90),
        "chat_tint": (1.0, 1.0, 1.0, 0.70),
    },
    "ember": {
        "label": "EMBER",
        "bg": (0.05, 0.03, 0.025, 1.0),
        "panel": (0.08, 0.05, 0.04, 1.0),
        "card": (0.14, 0.08, 0.06, 1.0),
        "card_press": (0.20, 0.12, 0.08, 1.0),
        "accent": (0.55, 0.28, 0.12, 1.0),
        "accent_press": (0.65, 0.35, 0.15, 1.0),
        "accent_line": (0.95, 0.55, 0.28, 0.88),
        "text": (0.96, 0.93, 0.90, 1.0),
        "muted": (0.78, 0.55, 0.40, 1.0),
        "hint": (0.55, 0.42, 0.35, 1.0),
        "cursor": (0.95, 0.60, 0.30, 1.0),
        "user_bar": (0.50, 0.35, 0.25, 0.75),
        "assistant_bar": (0.90, 0.50, 0.25, 0.85),
        "divider": (0.45, 0.28, 0.18, 0.75),
        "overlay": (0.0, 0.0, 0.0, 0.48),
        "splash_tint": (1.0, 1.0, 1.0, 0.85),
        "chat_tint": (1.0, 1.0, 1.0, 0.55),
    },
    "phantom": {
        "label": "PHANTOM",
        "bg": (0.03, 0.04, 0.06, 1.0),
        "panel": (0.05, 0.06, 0.09, 1.0),
        "card": (0.08, 0.10, 0.14, 1.0),
        "card_press": (0.12, 0.15, 0.20, 1.0),
        "accent": (0.25, 0.45, 0.55, 1.0),
        "accent_press": (0.32, 0.55, 0.65, 1.0),
        "accent_line": (0.45, 0.75, 0.88, 0.88),
        "text": (0.88, 0.92, 0.96, 1.0),
        "muted": (0.50, 0.62, 0.72, 1.0),
        "hint": (0.40, 0.48, 0.55, 1.0),
        "cursor": (0.50, 0.80, 0.92, 1.0),
        "user_bar": (0.30, 0.40, 0.50, 0.75),
        "assistant_bar": (0.40, 0.70, 0.85, 0.85),
        "divider": (0.25, 0.35, 0.45, 0.75),
        "overlay": (0.0, 0.0, 0.0, 0.50),
        "splash_tint": (1.0, 1.0, 1.0, 0.80),
        "chat_tint": (1.0, 1.0, 1.0, 0.50),
    },
}

DEFAULT_THEME = "mint"
THEME_ORDER = ("mint", "reactor", "obsidian", "ember", "phantom")


def normalize_theme(key: str | None) -> str:
    value = str(key or DEFAULT_THEME).strip().lower()
    if value == "bloodline":
        return "ember"
    return value if value in THEMES else DEFAULT_THEME


def theme_labels() -> tuple[str, ...]:
    return tuple(THEMES[name]["label"] for name in THEME_ORDER)


def label_to_key(label: str) -> str:
    wanted = str(label or "").strip().upper()
    for key, data in THEMES.items():
        if data["label"] == wanted:
            return key
    return DEFAULT_THEME
