"""Theme catalog and settings migration for the NEXUS phone client.

Pure Python on purpose: unit tests and the APK import this module without Kivy.
Existing settings files keep every saved key; new appearance keys receive defaults.
"""
from __future__ import annotations

import json
from pathlib import Path


def _rgb(hex_color: str, alpha: float = 1.0) -> tuple:
    h = hex_color.lstrip("#")
    return (
        int(h[0:2], 16) / 255.0,
        int(h[2:4], 16) / 255.0,
        int(h[4:6], 16) / 255.0,
        alpha,
    )


# Default "noir" matches the presplash (#0B0A10): matte violet-black, one muted accent.
THEMES = {
    "noir": {
        "label": "Nexus Noir",
        "bg": _rgb("#0B0A10"),
        "panel": _rgb("#14121C"),
        "assist": _rgb("#1C1928"),
        "user": _rgb("#6E5CC4"),
        "accent": _rgb("#6E5CC4"),
        "text": _rgb("#F5F3FA"),
        "muted": _rgb("#A89FBE"),
        "input": _rgb("#171522"),
        "danger": _rgb("#C46B8A"),
        "line": _rgb("#2A2540"),
        "focus": _rgb("#7EB6C9"),
    },
    "crimson": {
        "label": "Karmazyn",
        "bg": _rgb("#100C0E"),
        "panel": _rgb("#1A1416"),
        "assist": _rgb("#221C1E"),
        "user": _rgb("#8A4450"),
        "accent": _rgb("#A85562"),
        "text": _rgb("#F6F1F2"),
        "muted": _rgb("#B3A4A6"),
        "input": _rgb("#1C1618"),
        "danger": _rgb("#A85562"),
        "line": _rgb("#3A2C30"),
        "focus": _rgb("#C4A0A6"),
    },
    "amoled": {
        "label": "AMOLED",
        "bg": _rgb("#000000"),
        "panel": _rgb("#101014"),
        "assist": _rgb("#16161C"),
        "user": _rgb("#5C4E92"),
        "accent": _rgb("#7A6AAB"),
        "text": _rgb("#F4F4F8"),
        "muted": _rgb("#9A9AA6"),
        "input": _rgb("#0C0C10"),
        "danger": _rgb("#C46B8A"),
        "line": _rgb("#2A2A34"),
        "focus": _rgb("#7EB6C9"),
    },
    "light": {
        "label": "Jasny",
        "bg": _rgb("#F6F4F8"),
        "panel": _rgb("#FFFFFF"),
        "assist": _rgb("#EFEDF3"),
        "user": _rgb("#E4DDF4"),
        "accent": _rgb("#5C4E92"),
        "text": _rgb("#1C1824"),
        "muted": _rgb("#5E5870"),
        "input": _rgb("#E8E4F0"),
        "danger": _rgb("#8E3E55"),
        "line": _rgb("#DDD8E6"),
        "focus": _rgb("#3E6E80"),
    },
    "lagoon": {
        "label": "Laguna",
        "bg": _rgb("#0C1416"),
        "panel": _rgb("#142022"),
        "assist": _rgb("#1A2A2C"),
        "user": _rgb("#2A6568"),
        "accent": _rgb("#3D7A76"),
        "text": _rgb("#E7F3F2"),
        "muted": _rgb("#8AABAA"),
        "input": _rgb("#122022"),
        "danger": _rgb("#B45E58"),
        "line": _rgb("#243A3C"),
        "focus": _rgb("#7EB6C9"),
    },
    "aurora": {
        "label": "Zorza",
        "bg": _rgb("#100E16"),
        "panel": _rgb("#181622"),
        "assist": _rgb("#201C2C"),
        "user": _rgb("#5C4E86"),
        "accent": _rgb("#7A6AAB"),
        "text": _rgb("#F3F0F8"),
        "muted": _rgb("#A79FBA"),
        "input": _rgb("#16141E"),
        "danger": _rgb("#A86A84"),
        "line": _rgb("#2C2840"),
        "focus": _rgb("#7EB6C9"),
    },
    "sand": {
        "label": "Piasek",
        "bg": _rgb("#F3EDE4"),
        "panel": _rgb("#FFF9F2"),
        "assist": _rgb("#F0E6D8"),
        "user": _rgb("#E7D3C0"),
        "accent": _rgb("#8C5A3C"),
        "text": _rgb("#2A2118"),
        "muted": _rgb("#6E5E50"),
        "input": _rgb("#EADFC8"),
        "danger": _rgb("#8C4038"),
        "line": _rgb("#E0D4C4"),
        "focus": _rgb("#5E6E68"),
    },
}

ACCENTS = {
    "theme": {"label": "Z motywu", "rgba": None},
    "crimson": {"label": "Karmazyn", "rgba": _rgb("#C42534")},
    "gold": {"label": "Złoto", "rgba": _rgb("#D9A441")},
    "teal": {"label": "Morski", "rgba": _rgb("#1FA89A")},
    "blue": {"label": "Błękit", "rgba": _rgb("#3D74E8")},
    "violet": {"label": "Fiolet", "rgba": _rgb("#8A5CF6")},
    "green": {"label": "Zieleń", "rgba": _rgb("#2E9E55")},
}

BUBBLE_STYLES = {
    "rounded": {"label": "Zaokrąglone", "radius": 18},
    "soft": {"label": "Miękkie", "radius": 10},
    "pill": {"label": "Pigułka", "radius": 28},
    "sharp": {"label": "Ostre", "radius": 2},
}

FONT_SCALES = {
    "small": {"label": "Mała", "value": 0.88},
    "normal": {"label": "Normalna", "value": 1.0},
    "large": {"label": "Duża", "value": 1.16},
    "xlarge": {"label": "Bardzo duża", "value": 1.32},
}

DENSITIES = {
    "compact": {"label": "Zwarty", "value": 0.86},
    "comfortable": {"label": "Wygodny", "value": 1.0},
    "spacious": {"label": "Przestronny", "value": 1.18},
}

BACKGROUNDS = {
    "none": {"label": "Jednolite"},
    "gradient": {"label": "Gradient"},
    "glow": {"label": "Poświata"},
}

_DEFAULT_URL = "http://10.0.2.2:8000"
_LIMITS = {
    "assistant_name": 32,
    "personality": 80,
    "custom_instructions": 2000,
    "api_key": 256,
    "api_url": 500,
    "active_conversation_id": 64,
    "preferred_mode": 64,
    "preferred_model": 80,
}


def default_settings() -> dict:
    return {
        "assistant_name": "NEXUS",
        "personality": "Przyjazny i konkretny",
        "custom_instructions": "",
        "api_url": _DEFAULT_URL,
        "api_key": "",
        "active_conversation_id": "",
        "theme_id": "noir",
        "accent_id": "theme",
        "bubble_style": "rounded",
        "font_scale": "normal",
        "density": "comfortable",
        "background": "none",
        "preferred_mode": "auto",
        "preferred_model": "",
        "answer_quality": "Dokładny",
    }


def _as_limited_str(value, default: str, limit: int, *, empty_default: bool = False) -> str:
    if not isinstance(value, str):
        return default
    text = value[:limit]
    if empty_default and not text.strip():
        return default
    return text


def migrate_settings(raw) -> dict:
    """Return a complete settings dict. Does not mutate ``raw``.

    Unknown keys are kept so a newer or older file is not stripped.
    Invalid appearance values fall back to defaults; legacy strings stay.
    """
    merged = default_settings()
    if not isinstance(raw, dict):
        return merged

    for key, value in raw.items():
        if key not in merged:
            merged[key] = value

    merged["assistant_name"] = _as_limited_str(
        raw.get("assistant_name", merged["assistant_name"]),
        merged["assistant_name"],
        _LIMITS["assistant_name"],
        empty_default=True,
    ).strip() or "NEXUS"
    merged["personality"] = _as_limited_str(
        raw.get("personality", merged["personality"]),
        merged["personality"],
        _LIMITS["personality"],
        empty_default=True,
    )
    merged["custom_instructions"] = _as_limited_str(
        raw.get("custom_instructions", ""),
        "",
        _LIMITS["custom_instructions"],
    )
    url = raw.get("api_url", merged["api_url"])
    if isinstance(url, str) and url.strip():
        merged["api_url"] = url.strip()[: _LIMITS["api_url"]]
    merged["api_key"] = _as_limited_str(raw.get("api_key", ""), "", _LIMITS["api_key"])
    merged["active_conversation_id"] = _as_limited_str(
        raw.get("active_conversation_id", ""),
        "",
        _LIMITS["active_conversation_id"],
    )

    theme_id = raw.get("theme_id", merged["theme_id"])
    merged["theme_id"] = theme_id if theme_id in THEMES else "noir"
    accent_id = raw.get("accent_id", merged["accent_id"])
    merged["accent_id"] = accent_id if accent_id in ACCENTS else "theme"
    bubble = raw.get("bubble_style", merged["bubble_style"])
    merged["bubble_style"] = bubble if bubble in BUBBLE_STYLES else "rounded"
    font_scale = raw.get("font_scale", merged["font_scale"])
    merged["font_scale"] = font_scale if font_scale in FONT_SCALES else "normal"
    density = raw.get("density", merged["density"])
    merged["density"] = density if density in DENSITIES else "comfortable"
    background = raw.get("background", merged["background"])
    merged["background"] = background if background in BACKGROUNDS else "none"

    mode = raw.get("preferred_mode", merged["preferred_mode"])
    merged["preferred_mode"] = _as_limited_str(mode, "auto", _LIMITS["preferred_mode"], empty_default=True)
    model = raw.get("preferred_model", "")
    merged["preferred_model"] = _as_limited_str(model, "", _LIMITS["preferred_model"]).strip()
    quality = raw.get("answer_quality", merged.get("answer_quality", "Dokładny"))
    merged["answer_quality"] = quality if quality in ("Szybki", "Dokładny") else "Dokładny"
    return merged


def load_settings_file(path) -> tuple:
    """Load and migrate settings.

    Returns ``(settings, rewrite)``. Corrupt or missing files do not request
    a rewrite, so a bad file is left on disk. A readable dict that lacks new
    keys sets ``rewrite`` so the caller can fill defaults once.
    """
    path = Path(path)
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError:
        return default_settings(), False
    try:
        raw = json.loads(raw_text)
    except ValueError:
        return default_settings(), False
    migrated = migrate_settings(raw)
    rewrite = isinstance(raw, dict) and migrated != raw
    return migrated, rewrite


def dump_settings(settings) -> str:
    return json.dumps(migrate_settings(settings), ensure_ascii=False, indent=2) + "\n"


def on_accent_color(rgba) -> tuple:
    r, g, b = rgba[:3]
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if luminance >= 0.60:
        return (0.11, 0.09, 0.09, 1.0)
    return (0.98, 0.96, 0.96, 1.0)


def mix(a, b, t: float) -> tuple:
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(4))


def resolve_appearance(settings) -> dict:
    clean = migrate_settings(settings if isinstance(settings, dict) else {})
    theme = THEMES[clean["theme_id"]]
    if clean["accent_id"] == "theme":
        accent = theme["accent"]
    else:
        accent = ACCENTS[clean["accent_id"]]["rgba"]
    font_scale = FONT_SCALES[clean["font_scale"]]["value"]
    density = DENSITIES[clean["density"]]["value"]
    return {
        "theme_id": clean["theme_id"],
        "theme_label": theme["label"],
        "accent_id": clean["accent_id"],
        "accent_label": ACCENTS[clean["accent_id"]]["label"],
        "bg": theme["bg"],
        "panel": theme["panel"],
        "assist": theme["assist"],
        "user": theme["user"],
        "user_text": on_accent_color(theme["user"]),
        "accent": accent,
        "accent_text": on_accent_color(accent),
        "text": theme["text"],
        "muted": theme["muted"],
        "input": theme["input"],
        "danger": theme["danger"],
        "line": theme["line"],
        "focus": theme["focus"],
        "font_scale": font_scale,
        "density": density,
        "control_scale": density * max(1.0, font_scale),
        "bubble_radius": BUBBLE_STYLES[clean["bubble_style"]]["radius"],
        "bubble_label": BUBBLE_STYLES[clean["bubble_style"]]["label"],
        "background": clean["background"],
    }


def appearance_summary(settings) -> str:
    view = resolve_appearance(settings)
    return "{} · {} · dymki: {}".format(
        view["theme_label"], view["accent_label"], view["bubble_label"]
    )


def _as_options(value) -> list:
    if isinstance(value, dict):
        value = value.get("items") or value.get("values") or []
    if not isinstance(value, list):
        return []
    options = []
    seen = set()
    for item in value:
        ident = None
        label = None
        if isinstance(item, str) and item.strip():
            ident = item.strip()
            label = ident
        elif isinstance(item, dict):
            raw_id = item.get("id") or item.get("name") or item.get("model")
            raw_label = item.get("label") or item.get("title") or item.get("name") or raw_id
            if isinstance(raw_id, str) and raw_id.strip():
                ident = raw_id.strip()
                label = str(raw_label).strip() if raw_label is not None else ident
        if not ident or ident in seen:
            continue
        seen.add(ident)
        options.append({"id": ident[:80], "label": (label or ident)[:80]})
    return options


def parse_capabilities(payload) -> dict:
    """Normalize GET /capabilities. Missing model lists are not an error.

    The current NEXUS CORE payload advertises synthesis, streaming, provenance
    and Local Instant Brain, and does not offer a single-model picker.
    """
    result = {
        "ok": False,
        "choice": False,
        "modes": [],
        "models": [],
        "multi_model": False,
        "stream": False,
        "local_instant": False,
        "provenance": False,
        "ghost_hand": False,
        "notes": [],
        "summary": "Serwer nie zwrócił opisu możliwości.",
        "pending": False,
    }
    if not isinstance(payload, dict):
        return result
    root = payload.get("capabilities") if isinstance(payload.get("capabilities"), dict) else payload
    if not isinstance(root, dict):
        return result
    result["ok"] = True
    result["modes"] = _as_options(root.get("modes") or root.get("chat_modes"))
    result["models"] = _as_options(
        root.get("models") or root.get("available_models") or root.get("providers")
    )
    result["choice"] = bool(
        result["modes"]
        or result["models"]
        or root.get("model_choice")
        or root.get("supports_model_choice")
    )
    result["multi_model"] = bool(root.get("multi_model_synthesis") or root.get("nexus_core"))
    # Advertise server quality modes (fast/precise) when present.
    qm = root.get("quality_modes")
    if isinstance(qm, list) and qm and not result["modes"]:
        result["modes"] = _as_options(
            [{"id": str(x), "label": ("Dokładny" if str(x) == "precise" else "Szybki" if str(x) == "fast" else str(x))} for x in qm]
        )
        result["choice"] = True
    result["stream"] = bool(root.get("stream") or root.get("streaming"))
    result["local_instant"] = bool(root.get("local_instant_brain"))
    result["provenance"] = bool(root.get("provenance"))
    result["ghost_hand"] = bool(root.get("ghost_hand"))
    for key in ("local_instant_note", "streaming_note", "ghost_hand_note", "note"):
        note = root.get(key)
        if isinstance(note, str) and note.strip():
            result["notes"].append(note.strip())
    if result["choice"]:
        result["summary"] = "Serwer pozwala wybrać tryb lub model. Zapis działa od razu."
    elif result["multi_model"]:
        result["summary"] = (
            "Ten backend łączy odpowiedzi kilku modeli i nie udostępnia wyboru "
            "jednego modelu. Local Instant Brain i tak działa na telefonie."
        )
    else:
        result["summary"] = (
            "Serwer nie publikuje listy modeli. Czat zostaje przy domyślnej ścieżce."
        )
    return result


def describe_capabilities(parsed) -> list:
    if not isinstance(parsed, dict):
        return ["Brak danych o serwerze."]
    lines = []
    summary = parsed.get("summary")
    if isinstance(summary, str) and summary.strip():
        lines.append(summary.strip())
    if parsed.get("pending"):
        return lines or ["Sprawdzam /capabilities…"]
    if not parsed.get("ok"):
        return lines or ["Nie udało się odczytać /capabilities."]
    if parsed.get("local_instant"):
        lines.append("Local Instant Brain: włączony (0 quota, także offline).")
    if parsed.get("stream"):
        lines.append("Streaming: włączony. Stop przerywa generowanie.")
    if parsed.get("provenance"):
        lines.append("Pochodzenie odpowiedzi: włączone (etykieta „via …”).")
    if parsed.get("multi_model"):
        lines.append("Synteza wielu modeli: włączona.")
    if parsed.get("choice"):
        lines.append("Wybór modelu: dostępny na tym serwerze.")
    else:
        lines.append("Wybór pojedynczego modelu: serwer go nie udostępnia.")
    if parsed.get("ghost_hand"):
        lines.append("Ghost Hand: włączony.")
    for note in parsed.get("notes") or []:
        if note not in lines:
            lines.append(note)
    return lines


def preference_fields(settings, capabilities) -> dict:
    """Extra chat fields only when /capabilities says the server accepts a choice.

    The current backend ignores unknown fields, but we still omit them unless
    a model or mode list (or an explicit flag) is advertised.
    """
    if not isinstance(capabilities, dict) or not capabilities.get("choice"):
        return {}
    clean = migrate_settings(settings if isinstance(settings, dict) else {})
    extra = {}
    modes = {item["id"] for item in capabilities.get("modes") or []}
    models = {item["id"] for item in capabilities.get("models") or []}
    mode = clean.get("preferred_mode") or "auto"
    model = clean.get("preferred_model") or ""
    if mode and mode != "auto" and (not modes or mode in modes):
        extra["preferred_mode"] = mode
    if model and (not models or model in models):
        extra["preferred_model"] = model
    return extra


def attach_active_conversation(conversations, active):
    """Make sure the live conversation object is the one that gets saved.

    ``persist`` rebuilds the stored list. If the on-screen conversation is a
    previous object, new messages would be dropped.
    """
    if not isinstance(conversations, list):
        conversations = []
    if not isinstance(active, dict) or not active.get("id"):
        return list(conversations)
    active_id = active.get("id")
    updated = []
    found = False
    for conv in conversations:
        if isinstance(conv, dict) and conv.get("id") == active_id:
            updated.append(active)
            found = True
        else:
            updated.append(conv)
    if not found:
        updated.insert(0, active)
    return updated


def kept_message(message):
    """Keep a stored chat message, including its provenance label."""
    if (
        isinstance(message, dict)
        and message.get("role") in ("user", "assistant")
        and isinstance(message.get("content"), str)
    ):
        return message
    return None


def brand_hex() -> str:
    bg = THEMES["noir"]["bg"]
    return "#{:02X}{:02X}{:02X}".format(*(round(channel * 255) for channel in bg[:3]))


def contrast_ratio(a, b) -> float:
    """WCAG contrast of two RGBA tuples."""

    def channel(value):
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    def luminance(color):
        red, green, blue = (channel(color[0]), channel(color[1]), channel(color[2]))
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)
