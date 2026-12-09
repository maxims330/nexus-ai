"""Complete theme definitions. Mint is default; mint neon is primary accent."""

from __future__ import annotations

THEMES: dict[str, dict] = {
    "violet": {
        "label": "Nexus Fiolet",
        "bg": (0.0353, 0.0275, 0.0549, 1.0),
        "panel": (0.0667, 0.051, 0.098, 1.0),
        "card": (0.0824, 0.0667, 0.1137, 1.0),
        "card_press": (0.1333, 0.102, 0.1882, 1.0),
        "accent": (0.4824, 0.1725, 0.9608, 1.0),
        "accent_press": (0.3922, 0.1255, 0.8392, 1.0),
        "accent_line": (0.7176, 0.5804, 1.0, 1.0),
        "text": (0.9608, 0.9529, 0.9804, 1.0),
        "muted": (0.6196, 0.6, 0.6784, 1.0),
        "hint": (0.4353, 0.4118, 0.502, 1.0),
        "cursor": (0.7176, 0.5804, 1.0, 1.0),
        "divider": (0.1647, 0.1333, 0.2196, 1.0),
        "grad_top": (0.5451, 0.2392, 1.0, 1.0),
        "grad_bottom": (0.2314, 0.0392, 0.4784, 1.0),
        "sheen": (0.7686, 0.7098, 0.9922, 1.0),
        "user_bar": (0.4275, 0.1569, 0.851, 0.9),
        "assistant_bar": (0.5451, 0.2392, 1.0, 0.9),
        "overlay": (0.0, 0.0, 0.0, 0.60),
        "splash_tint": (1.0, 1.0, 1.0, 0.85),
        "chat_tint": (1.0, 1.0, 1.0, 0.55),
    },
    "mint": {
        "label": "NEXUS RED",
        "bg": (0.025, 0.018, 0.028, 1.0),
        "panel": (0.055, 0.025, 0.038, 1.0),
        "card": (0.105, 0.035, 0.055, 1.0),
        "card_press": (0.17, 0.045, 0.075, 1.0),
        "accent": (0.68, 0.035, 0.12, 1.0),
        "accent_press": (0.88, 0.045, 0.16, 1.0),
        "accent_line": (1.0, 0.16, 0.30, 0.96),
        "text": (0.91, 0.96, 0.96, 1.0),
        "muted": (0.72, 0.36, 0.43, 1.0),
        "hint": (0.48, 0.30, 0.35, 1.0),
        "cursor": (1.0, 0.18, 0.34, 1.0),
        "user_bar": (0.52, 0.12, 0.22, 0.9),
        "assistant_bar": (1.0, 0.14, 0.3, 0.95),
        "divider": (0.42, 0.12, 0.20, 0.82),
        "overlay": (0.0, 0.0, 0.0, 0.45),
        "splash_tint": (1.0, 1.0, 1.0, 0.82),
        "chat_tint": (1.0, 1.0, 1.0, 0.55),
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

DEFAULT_THEME = "violet"
THEME_ORDER = ("violet", "mint", "reactor", "obsidian", "ember", "phantom")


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
