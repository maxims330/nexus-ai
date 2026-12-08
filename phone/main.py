__version__ = "0.3.4"

import json
import os
import sys
import tempfile
import threading
import time
import traceback
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests
from kivy.app import App
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.text import LabelBase
# Do NOT import kivy.core.window at module level — on Android/SDL2 that can
# crash the bootstrap before the activity Window exists (0.3.3 launch crash).
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.lang import Builder
from kivy.properties import ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager
from kivy.uix.widget import Widget



_LOCAL_HTTP_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "10.0.2.2", "10.0.3.2"})


def _validate_api_base(url):
    """Reject cleartext public endpoints before any request can carry credentials."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("Brak adresu backendu.")
    try:
        parsed = urlsplit(url.strip())
        hostname = parsed.hostname
        _ = parsed.port  # Validate malformed and out-of-range ports.
    except ValueError as exc:
        raise ValueError("Nieprawidłowy adres backendu.") from exc
    if parsed.scheme not in ("http", "https") or not hostname:
        raise ValueError("Adres backendu musi używać http:// lub https://.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Adres backendu nie może zawierać danych logowania.")
    if parsed.query or parsed.fragment:
        raise ValueError("Adres backendu nie może zawierać query ani fragmentu URL.")
    hostname = hostname.rstrip(".").lower()
    if parsed.scheme == "http" and hostname not in _LOCAL_HTTP_HOSTS:
        raise ValueError("Niezabezpieczone HTTP jest zablokowane. Użyj publicznego adresu HTTPS.")
    return True


def _auth_headers_for_url(url, api_key, accept=None):
    """Never put the API key on cleartext HTTP, including local emulator URLs."""
    _validate_api_base(url)
    headers = {}
    if accept:
        headers["Accept"] = accept
    key = (api_key or "").strip()
    if key and urlsplit(url.strip()).scheme.lower() == "https":
        headers["X-Nexus-Api-Key"] = key
    return headers


try:
    from local_brain import try_local_answer
except ImportError:  # pragma: no cover - repo layout vs APK flat layout
    from phone.local_brain import try_local_answer

try:
    from appearance import (
        ACCENTS,
        DEFAULT_ACCENT,
        DEFAULT_THEME,
        NOIR_PRESETS,
        canonicalize_theme,
        mix,
        on_accent_color,
        with_accent,
    )
except ImportError:  # pragma: no cover - repo layout vs APK flat layout
    from phone.appearance import (
        ACCENTS,
        DEFAULT_ACCENT,
        DEFAULT_THEME,
        NOIR_PRESETS,
        canonicalize_theme,
        mix,
        on_accent_color,
        with_accent,
    )

try:
    from text_format import format_chat_text
except Exception:  # pragma: no cover - regex/import failure must not brick APK
    def format_chat_text(text):
        return text or ""


def _resolve_app_dir():
    """Writable data dir; never raise during import (Android storage quirks)."""
    candidates = []
    env = (os.environ.get("NEXUS_DATA_DIR") or "").strip()
    if env:
        candidates.append(Path(env))
    try:
        from android.storage import app_storage_path  # type: ignore

        candidates.append(Path(app_storage_path()))
    except Exception:
        pass
    try:
        candidates.append(Path.home() / ".nexus_ai")
    except Exception:
        pass
    candidates.append(Path(tempfile.gettempdir()) / "nexus_ai")
    candidates.append(Path("."))
    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".nexus_write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return path
        except Exception:
            continue
    return Path(".")


APP_DIR = _resolve_app_dir()
SETTINGS_FILE = APP_DIR / "settings.json"
CONVERSATIONS_FILE = APP_DIR / "conversations.json"
PINNED_FACTS_FILE = APP_DIR / "pinned_facts.json"
DRAFT_FILE = APP_DIR / "draft.txt"
PASSPORTS_FILE = APP_DIR / "reply_passports.json"
CRASH_LOG_FILE = APP_DIR / "last_crash.txt"

# Render Free cold start (~60s) + hedged free models + one soft retry budget.
CHAT_TIMEOUT_SECONDS = 210
HISTORY_SEND_LIMIT = 16
HEALTH_WAKE_TIMEOUT_SECONDS = 8

_PRODUCTION_API_URL = "https://nexus-ai-backend-4z66.onrender.com"
_LEGACY_EMULATOR_URLS = (
    "http://10.0.2.2:8000",
    "http://10.0.3.2:8000",
)

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    # Production HTTPS backend. Emulator loopback still allowed if set manually.
    "api_url": _PRODUCTION_API_URL,
    "api_key": "",
    "active_conversation_id": "",
    # Typical AI-chat preferences (applied client-side; no backend schema break).
    "language": "Polski",
    "response_length": "Normalna",
    "creativity": "Zbalansowana",
    # Dokładny = synteza z kilku modeli (cel NEXUS); Szybki = 1 hedged model.
    "answer_quality": "Dokładny",
    "streaming_enabled": True,
    "show_provenance": True,
    "show_suggestions": True,
    "context_messages": "16",
    "memory_note": "Pamiętaj kontekst tej rozmowy; nie wymyślaj faktów spoza historii.",
    "quota_guard": True,
    "pinned_facts": "",
    # Personalizacja wyglądu i mowy (tylko lokalnie na telefonie).
    "theme": DEFAULT_THEME,
    "accent": DEFAULT_ACCENT,
    "font_size": "Normalny",
    "bubble_radius": "Normalne",
    "ui_density": "Komfortowa",
    "spray_style": "Brak",
    "speech_form": "Na Ty",
    "speech_pace": "Naturalna",
    # Inter has no emoji glyphs on APK — default off so replies don't render as boxes.
    "emoji_style": "Bez emoji",
    "local_brain_enabled": True,
    "quota_guard_level": "Normalny",
    "passport_enabled": True,
    "auto_diag_on_error": True,
    "focus_mode": False,
    "moments_enabled": True,
}

_ON = "Włączone"
_OFF = "Wyłączone"
_BOOL_VALUES = (_ON, _OFF)

_LENGTH_HINTS = {
    "Krótka": "Odpowiadaj zwięźle, max kilka zdań.",
    "Normalna": "Odpowiadaj normalną długością — jasno, bez lania wody.",
    "Szczegółowa": "Możesz odpowiadać dłużej i dokładniej, z przykładami gdy pomaga.",
}
_CREATIVITY_HINTS = {
    "Precyzyjna": "Bądź precyzyjny i ostrożny; unikaj spekulacji.",
    "Zbalansowana": "Balansuj precyzję z naturalnym stylem.",
    "Kreatywna": "Możesz być bardziej kreatywny i obrazowy, nadal trzymając się faktów.",
}
_QUALITY_VALUES = ("Szybki", "Dokładny")
_QUALITY_API = {
    "Szybki": "fast",
    "Dokładny": "precise",
}
_LANGUAGE_HINTS = {
    "Polski": "Zawsze odpowiadaj po polsku.",
    "English": "Always reply in English.",
    "Auto": "Odpowiadaj w języku ostatniej wiadomości użytkownika.",
}
_SPEECH_FORM_HINTS = {
    "Na Ty": "Zwracaj się do użytkownika na Ty, bezpośrednio i ciepło.",
    "Pan/Pani": "Zwracaj się grzecznościowo (Pan/Pani); unikaj nadmiernej poufałości.",
    "Luźna": "Mów luźno i naturalnie, jak do znajomego — bez sztywnej etykiety.",
}
_SPEECH_PACE_HINTS = {
    "Spokojna": "Pisz spokojnym rytmem: krótkie akapity, bez pośpiechu.",
    "Naturalna": "Używaj naturalnego tempa rozmowy.",
    "Dynamiczna": "Bądź energiczny i konkretny; zaczynaj od sedna.",
}
_EMOJI_HINTS = {
    "Bez emoji": "Nie używaj emoji.",
    "Oszczędnie": "Emoji tylko gdy naprawdę pomaga (max 1–2).",
    "Swobodnie": "Możesz używać emoji swobodnie, gdy pasują do tonu.",
}
_FONT_SIZES = {
    "Mały": "13sp",
    "Normalny": "15sp",
    "Duży": "18sp",
    "Bardzo duży": "21sp",
}
_BUBBLE_RADIUS = {
    "Ostre": 8,
    "Normalne": 16,
    "Miękkie": 22,
    "Okrągłe": 28,
}
_UI_DENSITY = {
    "Kompaktowa": 0.85,
    "Komfortowa": 1.0,
    "Przestronna": 1.15,
}
_SPRAY_STYLE = {
    "Brak": 0.0,
    "Delikatny": 0.08,
    "Wyraźny": 0.16,
    "Neon": 0.28,
}

# Named color themes — applied live via App ListProperty bindings in KV.
THEME_PRESETS = {
    **NOIR_PRESETS,
    "Ember": {
        "c_bg": (0.04, 0.02, 0.01, 1),
        "c_bg_top": (0.08, 0.04, 0.02, 1),
        "c_panel": (0.12, 0.07, 0.04, 1),
        "c_panel_hi": (0.16, 0.09, 0.05, 1),
        "c_assist": (0.18, 0.08, 0.04, 1),
        "c_user": (0.12, 0.1, 0.08, 1),
        "c_accent": (0.92, 0.42, 0.12, 1),
        "c_accent_dim": (0.55, 0.25, 0.08, 1),
        "c_text": (0.98, 0.95, 0.9, 1),
        "c_muted": (0.62, 0.52, 0.42, 1),
        "c_line": (0.28, 0.16, 0.08, 1),
        "mark": (0.85, 0.35, 0.1, 1),
        "mark_core": (0.95, 0.5, 0.15, 1),
    },
    "Graphite": {
        "c_bg": (0.05, 0.05, 0.055, 1),
        "c_bg_top": (0.08, 0.08, 0.09, 1),
        "c_panel": (0.12, 0.12, 0.13, 1),
        "c_panel_hi": (0.16, 0.16, 0.17, 1),
        "c_assist": (0.14, 0.14, 0.16, 1),
        "c_user": (0.1, 0.1, 0.11, 1),
        "c_accent": (0.55, 0.72, 0.78, 1),
        "c_accent_dim": (0.28, 0.38, 0.42, 1),
        "c_text": (0.94, 0.94, 0.95, 1),
        "c_muted": (0.55, 0.55, 0.58, 1),
        "c_line": (0.22, 0.22, 0.24, 1),
        "mark": (0.45, 0.62, 0.68, 1),
        "mark_core": (0.65, 0.82, 0.88, 1),
    },
    "Forest": {
        "c_bg": (0.02, 0.04, 0.03, 1),
        "c_bg_top": (0.04, 0.07, 0.05, 1),
        "c_panel": (0.07, 0.11, 0.08, 1),
        "c_panel_hi": (0.1, 0.15, 0.11, 1),
        "c_assist": (0.08, 0.14, 0.1, 1),
        "c_user": (0.09, 0.1, 0.09, 1),
        "c_accent": (0.35, 0.72, 0.48, 1),
        "c_accent_dim": (0.18, 0.4, 0.26, 1),
        "c_text": (0.93, 0.96, 0.93, 1),
        "c_muted": (0.5, 0.58, 0.52, 1),
        "c_line": (0.14, 0.24, 0.17, 1),
        "mark": (0.28, 0.6, 0.4, 1),
        "mark_core": (0.45, 0.82, 0.55, 1),
    },
    "Ocean": {
        "c_bg": (0.02, 0.04, 0.06, 1),
        "c_bg_top": (0.03, 0.07, 0.1, 1),
        "c_panel": (0.06, 0.1, 0.14, 1),
        "c_panel_hi": (0.08, 0.14, 0.18, 1),
        "c_assist": (0.06, 0.12, 0.18, 1),
        "c_user": (0.09, 0.1, 0.12, 1),
        "c_accent": (0.2, 0.62, 0.78, 1),
        "c_accent_dim": (0.1, 0.35, 0.45, 1),
        "c_text": (0.93, 0.96, 0.98, 1),
        "c_muted": (0.48, 0.56, 0.62, 1),
        "c_line": (0.12, 0.22, 0.28, 1),
        "mark": (0.15, 0.5, 0.65, 1),
        "mark_core": (0.3, 0.75, 0.9, 1),
    },
}
THEME_NAMES = tuple(THEME_PRESETS.keys())

SUGGESTION_PROMPTS = (
    "Kim jesteś?",
    "Co jest unikalne?",
    "Czy to zużywa quota?",
    "Paszport",
)

# Module-level colors stay in sync with the active theme for Python-side widgets.
_DEFAULT_THEME = THEME_PRESETS[DEFAULT_THEME]
C_BG = _DEFAULT_THEME["c_bg"]
C_BG_TOP = _DEFAULT_THEME["c_bg_top"]
C_PANEL = _DEFAULT_THEME["c_panel"]
C_PANEL_HI = _DEFAULT_THEME["c_panel_hi"]
C_ASSIST = _DEFAULT_THEME["c_assist"]
C_USER = _DEFAULT_THEME["c_user"]
C_ACCENT = _DEFAULT_THEME["c_accent"]
C_ACCENT_DIM = _DEFAULT_THEME["c_accent_dim"]
C_TEXT = _DEFAULT_THEME["c_text"]
C_MUTED = _DEFAULT_THEME["c_muted"]
C_LINE = _DEFAULT_THEME["c_line"]


def sync_module_colors(theme_name, accent_id=DEFAULT_ACCENT):
    """Keep C_* globals aligned with THEME_PRESETS for non-KV Python UI."""
    global C_BG, C_BG_TOP, C_PANEL, C_PANEL_HI, C_ASSIST, C_USER
    global C_ACCENT, C_ACCENT_DIM, C_TEXT, C_MUTED, C_LINE
    colors = with_accent(
        THEME_PRESETS.get(theme_name) or THEME_PRESETS[DEFAULT_THEME], accent_id
    )
    C_BG = colors["c_bg"]
    C_BG_TOP = colors["c_bg_top"]
    C_PANEL = colors["c_panel"]
    C_PANEL_HI = colors["c_panel_hi"]
    C_ASSIST = colors["c_assist"]
    C_USER = colors["c_user"]
    C_ACCENT = colors["c_accent"]
    C_ACCENT_DIM = colors["c_accent_dim"]
    C_TEXT = colors["c_text"]
    C_MUTED = colors["c_muted"]
    C_LINE = colors["c_line"]
    return colors


def _font_file(name):
    here = Path(__file__).resolve().parent
    relative = Path("assets") / "fonts" / name
    for base in (here, here / "phone", here.parent):
        candidate = base / relative
        if candidate.is_file():
            return str(candidate)
    return ""


def _register_fonts():
    """Inter replaces Kivy's default font app-wide; JetBrains Mono for status text."""
    regular = _font_file("Inter-Regular.ttf")
    semibold = _font_file("Inter-SemiBold.ttf")
    mono = _font_file("JetBrainsMono-Regular.ttf")
    if regular and semibold:
        LabelBase.register(name="Roboto", fn_regular=regular, fn_bold=semibold)
    if mono:
        LabelBase.register(name="Mono", fn_regular=mono)
    return bool(mono)


KV = r"""
#:import dp kivy.metrics.dp

<GhostButton@Button>:
    background_normal: ""
    background_down: ""
    background_disabled_normal: ""
    background_color: 0, 0, 0, 0
    color: app.c_text
    font_size: "13sp"
    size_hint_y: None
    height: dp(40)
    canvas.before:
        Color:
            rgba: app.c_accent_dim if self.state == "down" else app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [min(dp(14), self.height / 2)]

<AccentButton@Button>:
    background_normal: ""
    background_down: ""
    background_disabled_normal: ""
    background_color: 0, 0, 0, 0
    color: app.c_on_accent
    bold: True
    font_size: "14sp"
    size_hint_y: None
    height: dp(44)
    canvas.before:
        Color:
            rgba: app.c_accent_dim if self.state == "down" else app.c_accent
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [self.height / 2]

<SectionLabel@Label>:
    size_hint_y: None
    height: dp(28)
    bold: True
    color: app.c_accent
    font_size: "11sp"
    halign: "left"
    valign: "bottom"
    text_size: self.size

<FieldLabel@Label>:
    size_hint_y: None
    height: dp(18)
    color: app.c_muted
    font_size: "12sp"
    halign: "left"
    text_size: self.size

<ChatBubble>:
    size_hint_y: None
    size_hint_x: 0.92 if self.role == "user" else 0.96
    pos_hint: {"right": 0.98} if self.role == "user" else {"x": 0.02}
    markup: True
    height: max(self.texture_size[1] + dp(16), dp(36))
    text_size: self.width - dp(24), None
    padding: dp(12), dp(8)
    halign: "left"
    valign: "middle"
    color: app.c_on_accent if self.role == "user" else app.c_text
    font_size: app.bubble_font
    canvas.before:
        Color:
            rgba: app.c_accent if self.role == "user" else app.c_assist
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18) if self.role == "user" else dp(16)]
        Color:
            rgba: (0, 0, 0, 0.08) if self.role == "assistant" else (1, 1, 1, 0.06)
        RoundedRectangle:
            pos: self.x + dp(1), self.y + dp(1)
            size: self.width - dp(2), self.height - dp(2)
            radius: [dp(17) if self.role == "user" else dp(15)]

<SplashScreen>:
    name: "splash"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
        Color:
            rgba: app.c_bg_top
        Rectangle:
            pos: self.x, self.center_y
            size: self.width, self.height * 0.5
        Color:
            rgba: app.c_accent_dim
        Rectangle:
            pos: self.x, self.top - dp(3)
            size: self.width, dp(3)
    BoxLayout:
        orientation: "vertical"
        padding: dp(32)
        spacing: dp(14)
        Widget:
            size_hint_y: 0.26
        NexusMark:
            id: mark
            size_hint: None, None
            size: dp(112), dp(112)
            pos_hint: {"center_x": 0.5}
        Label:
            id: brand
            text: "NEXUS"
            font_size: "46sp"
            bold: True
            color: app.c_text
            size_hint_y: None
            height: dp(56)
            opacity: 0
        Label:
            id: tagline
            text: "Darmowy asystent multi-model"
            color: app.c_muted
            font_size: "15sp"
            size_hint_y: None
            height: dp(28)
            opacity: 0
        Label:
            id: version_label
            font_name: app.mono_font
            text: ""
            color: app.c_muted
            font_size: "12sp"
            size_hint_y: None
            height: dp(22)
            opacity: 0
        Widget:

<ChatScreen>:
    name: "chat"
    status_text: "Gotowy"
    link_text: "Połączono z NEXUS"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(16), dp(10), dp(16), dp(12)
        spacing: dp(8)

        # Lekki pasek aplikacji zamiast panelu z szeregiem ciężkich przycisków.
        BoxLayout:
            size_hint_y: None
            height: dp(54)
            spacing: dp(8)
            BoxLayout:
                orientation: "vertical"
                spacing: dp(1)
                Label:
                    id: header_title
                    text: "NEXUS"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    text_size: self.size
                    valign: "bottom"
                    font_size: "21sp"
                    shorten: True
                    shorten_from: "right"
                Label:
                    id: header_link
                    text: root.link_text
                    color: app.c_muted
                    halign: "left"
                    text_size: self.size
                    valign: "top"
                    font_size: "11sp"
                    shorten: True
                    shorten_from: "right"
            GhostButton:
                text: "+"
                font_size: "22sp"
                size_hint_x: None
                width: dp(42)
                height: dp(42)
                on_release: app.new_conversation()
            GhostButton:
                text: "Historia"
                font_size: "11sp"
                size_hint_x: None
                width: dp(66)
                height: dp(42)
                on_release: app.open_history()
            GhostButton:
                text: "Menu"
                font_size: "11sp"
                size_hint_x: None
                width: dp(52)
                height: dp(42)
                on_release: app.open_settings()

        # Delikatny separator, bez kart i tabel.
        Widget:
            size_hint_y: None
            height: dp(1)
            canvas.before:
                Color:
                    rgba: app.c_line
                Rectangle:
                    pos: self.pos
                    size: self.size

        # Historia rozmowy zajmuje całą dostępną przestrzeń.
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(2)
            bar_color: app.c_accent_dim
            scroll_type: ["bars", "content"]
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(10)
                padding: dp(6), dp(14), dp(6), dp(20)

        # Status jest dyskretny i nie konkuruje z treścią rozmowy.
        Label:
            text: root.status_text
            font_name: app.mono_font
            size_hint_y: None
            height: dp(18)
            color: app.c_muted
            font_size: "10sp"
            halign: "left"
            text_size: self.size
            shorten: True
            shorten_from: "right"

        # Jedno pole kompozycji, przyklejone do dołu jak w komunikatorze AI.
        BoxLayout:
            size_hint_y: None
            height: dp(58)
            spacing: dp(8)
            padding: dp(7), dp(6)
            canvas.before:
                Color:
                    rgba: app.c_line
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(22)]
                Color:
                    rgba: app.c_panel_hi
                RoundedRectangle:
                    pos: self.x + dp(1), self.y + dp(1)
                    size: self.width - dp(2), self.height - dp(2)
                    radius: [dp(21)]
            TextInput:
                id: message_input
                hint_text: "Napisz wiadomość lub /help…"
                hint_text_color: app.c_muted
                multiline: False
                foreground_color: app.c_text
                cursor_color: app.c_accent
                background_normal: ""
                background_active: ""
                background_color: 0, 0, 0, 0
                padding: dp(12), (self.height - self.line_height) / 2
                font_size: "15sp"
                on_text_validate: app.send_message()
            GhostButton:
                id: cancel_btn
                text: "Stop"
                size_hint_x: None
                width: dp(48)
                height: dp(44)
                font_size: "11sp"
                color: app.c_muted
                disabled: True
                opacity: 0.0
                on_release: app.cancel_generation()
            AccentButton:
                text: "Wyślij"
                size_hint_x: None
                width: dp(76)
                height: dp(44)
                font_size: "12sp"
                on_release: app.send_message()

<HistoryScreen>:
    name: "history"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(14)
        spacing: dp(10)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "Rozmowy"
                bold: True
                color: app.c_text
                font_size: "22sp"
                halign: "left"
                text_size: self.size
                valign: "middle"
            GhostButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(80)
                on_release: app.open_chat()
        Widget:
            size_hint_y: None
            height: dp(1)
            canvas.before:
                Color:
                    rgba: app.c_line
                Rectangle:
                    pos: self.pos
                    size: self.size
        ScrollView:
            bar_width: dp(2)
            bar_color: app.c_accent_dim
            BoxLayout:
                id: conversation_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: dp(0), dp(6)

<SettingsScreen>:
    name: "settings"
    connection_status: "Status połączenia: nie sprawdzono"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(14)
        spacing: dp(10)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "Ustawienia"
                bold: True
                color: app.c_text
                font_size: "22sp"
                text_size: self.size
                halign: "left"
                valign: "middle"
            GhostButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(80)
                on_release: app.open_chat()
        Widget:
            size_hint_y: None
            height: dp(1)
            canvas.before:
                Color:
                    rgba: app.c_line
                Rectangle:
                    pos: self.pos
                    size: self.size
        ScrollView:
            do_scroll_x: False
            bar_width: dp(2)
            bar_color: app.c_accent_dim
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: dp(2), dp(8)
                SectionLabel:
                    text: "POŁĄCZENIE"
                FieldLabel:
                    text: "Adres serwera (HTTPS w produkcji)"
                TextInput:
                    id: api_url
                    multiline: False
                    size_hint_y: None
                    height: dp(44)
                    foreground_color: app.c_text
                    background_color: app.c_panel_hi
                    padding: dp(12), dp(12)
                    font_size: "14sp"
                    hint_text: "https://twoj-serwis.onrender.com"
                FieldLabel:
                    text: "Klucz dostępu (opcjonalnie, NEXUS_API_KEY)"
                BoxLayout:
                    size_hint_y: None
                    height: dp(44)
                    spacing: dp(6)
                    TextInput:
                        id: api_key
                        multiline: False
                        password: True
                        foreground_color: app.c_text
                        background_color: app.c_panel_hi
                        padding: dp(12), dp(12)
                        font_size: "14sp"
                        hint_text: "Pozostaw puste, jeśli serwer jest otwarty"
                    GhostButton:
                        id: toggle_key_btn
                        text: "Pokaż"
                        size_hint_x: None
                        width: dp(72)
                        height: dp(44)
                        on_release: app.toggle_api_key_visibility()
                Label:
                    id: connection_status
                    text: root.connection_status
                    size_hint_y: None
                    height: dp(40)
                    color: app.c_muted
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                    valign: "middle"
                Label:
                    id: models_status
                    text: "Modele AI: nie sprawdzono (Testuj połączenie)"
                    size_hint_y: None
                    height: dp(88)
                    color: app.c_muted
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                    valign: "top"
                BoxLayout:
                    size_hint_y: None
                    height: dp(44)
                    spacing: dp(8)
                    GhostButton:
                        text: "Testuj połączenie"
                        height: dp(44)
                        on_release: app.test_connection()
                    AccentButton:
                        text: "Zapisz połączenie"
                        on_release: app.save_settings(stay=True)
                Label:
                    text: "Klucze Groq / Cloudflare zostają wyłącznie na serwerze — nigdy w APK."
                    size_hint_y: None
                    height: dp(36)
                    color: app.c_muted
                    font_size: "11sp"
                    halign: "left"
                    text_size: self.size
                SectionLabel:
                    text: "ASYSTENT"
                FieldLabel:
                    text: "Imię"
                TextInput:
                    id: assistant_name
                    multiline: False
                    size_hint_y: None
                    height: dp(42)
                    foreground_color: app.c_text
                    background_color: app.c_panel_hi
                FieldLabel:
                    text: "Styl odpowiedzi"
                Spinner:
                    id: personality
                    text: "Przyjazny i konkretny"
                    values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: app.c_panel_hi
                    color: app.c_text
                FieldLabel:
                    text: "Własne instrukcje (system)"
                TextInput:
                    id: custom_instructions
                    size_hint_y: None
                    height: dp(110)
                    foreground_color: app.c_text
                    background_color: app.c_panel_hi
                    hint_text: "Np. unikaj lania wody, używaj list…"
                SectionLabel:
                    text: "PERSONALIZACJA"
                Label:
                    text: "Motyw, mowa i tryb modelu — ekran z zakładkami Wygląd / Czat / Model."
                    size_hint_y: None
                    height: dp(40)
                    color: app.c_muted
                    font_size: "11sp"
                    halign: "left"
                    text_size: self.size
                AccentButton:
                    text: "Otwórz personalizację"
                    on_release: app.open_personalize()
                SectionLabel:
                    text: "UNIKALNE NEXUS"
                FieldLabel:
                    text: "Local Instant Brain (czas/math/diag bez quota)"
                Spinner:
                    id: local_brain_enabled
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: app.c_panel_hi
                    color: app.c_text
                FieldLabel:
                    text: "Strażnik quoty (ostrzeżenie przed 429)"
                Spinner:
                    id: quota_guard_level
                    text: "Normalny"
                    values: ("Wyłączony", "Delikatny", "Normalny", "Agresywny")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: app.c_panel_hi
                    color: app.c_text
                FieldLabel:
                    text: "Paszport odpowiedzi (lokalny audyt)"
                Spinner:
                    id: passport_enabled
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: app.c_panel_hi
                    color: app.c_text
                FieldLabel:
                    text: "Auto-diagnostyka przy błędzie"
                Spinner:
                    id: auto_diag_on_error
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: app.c_panel_hi
                    color: app.c_text
                FieldLabel:
                    text: "Tryb skupienia (ukrywa sugestie i statusy)"
                Spinner:
                    id: focus_mode
                    text: "Wyłączony"
                    values: ("Wyłączony", "Włączony")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: app.c_panel_hi
                    color: app.c_text
                FieldLabel:
                    text: "Dziennik momentów (lokalny, bez chmury)"
                Spinner:
                    id: moments_enabled
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: app.c_panel_hi
                    color: app.c_text
                GhostButton:
                    text: "Eksportuj aktywną rozmowę"
                    size_hint_y: None
                    height: dp(40)
                    on_release: app.export_active_conversation()
                GhostButton:
                    text: "Kopiuj ostatnią odpowiedź"
                    size_hint_y: None
                    height: dp(40)
                    on_release: app.copy_last_answer()
                GhostButton:
                    text: "Pokaż dziennik momentów"
                    size_hint_y: None
                    height: dp(40)
                    on_release: app.show_moments()
                GhostButton:
                    text: "Szybkie skróty NEXUS"
                    size_hint_y: None
                    height: dp(40)
                    on_release: app.show_shortcuts()
                GhostButton:
                    text: "Szybka notatka"
                    size_hint_y: None
                    height: dp(40)
                    on_release: app.quick_note()
                GhostButton:
                    text: "Dzisiejsze notatki"
                    size_hint_y: None
                    height: dp(40)
                    on_release: app.show_today_notes()
                GhostButton:
                    text: "Wyczyść szkic"
                    size_hint_y: None
                    height: dp(40)
                    on_release: app.clear_draft()
                Label:
                    text: "Premium lokalnie — zero subskrypcji, zero chmury."
                    size_hint_y: None
                    height: dp(28)
                    color: app.c_muted
                    font_size: "11sp"
                    halign: "left"
                    text_size: self.size
                SectionLabel:
                    text: "ROZMOWY"
                Button:
                    text: "Wyczyść aktywną rozmowę"
                    size_hint_y: None
                    height: dp(44)
                    background_normal: ""
                    background_color: (0.22, 0.07, 0.09, 1)
                    on_release: app.confirm_clear_history()
                Button:
                    text: "Usuń wszystkie rozmowy"
                    size_hint_y: None
                    height: dp(44)
                    background_normal: ""
                    background_color: (0.28, 0.06, 0.08, 1)
                    on_release: app.confirm_delete_all_conversations()
                SectionLabel:
                    text: "O APLIKACJI"
                Label:
                    id: build_info
                    text: ""
                    size_hint_y: None
                    height: dp(72)
                    color: app.c_muted
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                    valign: "top"
                BoxLayout:
                    size_hint_y: None
                    height: dp(48)
                    spacing: dp(8)
                    AccentButton:
                        text: "Zapisz wszystko"
                        on_release: app.save_settings()
                    GhostButton:
                        text: "Do czatu"
                        height: dp(44)
                        on_release: app.open_chat()

<PersonalizeScreen>:
    name: "personalize"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(8)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            Label:
                text: "Personalizacja"
                bold: True
                color: app.c_text
                font_size: "20sp"
                halign: "left"
                valign: "middle"
                text_size: self.size
            GhostButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(72)
                on_release: app.open_settings()
        BoxLayout:
            orientation: "vertical"
            size_hint_y: None
            height: dp(118)
            padding: dp(10), dp(8)
            spacing: dp(6)
            canvas.before:
                Color:
                    rgba: app.c_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(16)]
            Label:
                text: "Podgląd na żywo"
                color: app.c_muted
                font_size: "11sp"
                size_hint_y: None
                height: dp(16)
                halign: "left"
                text_size: self.size
            ChatBubble:
                text: "Która godzina?"
                role: "user"
                size_hint_y: None
                height: dp(36)
            ChatBubble:
                text: "Local Instant Brain odpowiada od razu, bez quota."
                role: "assistant"
                size_hint_y: None
                height: dp(40)
        BoxLayout:
            size_hint_y: None
            height: dp(40)
            padding: dp(3)
            spacing: dp(2)
            canvas.before:
                Color:
                    rgba: app.c_panel_hi
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(14)]
            Button:
                id: tab_look
                text: "Wygląd"
                background_normal: ""
                background_down: ""
                background_color: app.c_accent
                color: app.c_on_accent
                font_size: "14sp"
                on_release: app.show_personalize_section("look")
            Button:
                id: tab_chat
                text: "Czat"
                background_normal: ""
                background_down: ""
                background_color: 0, 0, 0, 0
                color: app.c_muted
                font_size: "14sp"
                on_release: app.show_personalize_section("chat")
            Button:
                id: tab_model
                text: "Model"
                background_normal: ""
                background_down: ""
                background_color: 0, 0, 0, 0
                color: app.c_muted
                font_size: "14sp"
                on_release: app.show_personalize_section("model")
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
            BoxLayout:
                id: personalize_body
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: 0, dp(2), 0, dp(16)
                BoxLayout:
                    id: section_look
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height
                    spacing: dp(8)
                    FieldLabel:
                        text: "Motyw kolorów"
                    ScrollView:
                        size_hint_y: None
                        height: dp(116)
                        do_scroll_y: False
                        bar_width: 0
                        BoxLayout:
                            id: theme_cards
                            size_hint_x: None
                            width: self.minimum_width
                            spacing: dp(8)
                    FieldLabel:
                        text: "Kolor akcentu"
                    BoxLayout:
                        id: accent_row
                        size_hint_y: None
                        height: dp(44)
                        spacing: dp(12)
                        padding: dp(4), dp(6)
                    FieldLabel:
                        text: "Rozmiar tekstu czatu"
                    Spinner:
                        id: chat_font_size
                        text: "Normalny"
                        values: ("Mały", "Normalny", "Duży", "Bardzo duży")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Zaokrąglenie bąbelków"
                    Spinner:
                        id: bubble_radius
                        text: "Normalne"
                        values: ("Ostre", "Normalne", "Miękkie", "Okrągłe")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Gęstość interfejsu"
                    Spinner:
                        id: ui_density
                        text: "Komfortowa"
                        values: ("Kompaktowa", "Komfortowa", "Przestronna")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Styl spray (gradient tła)"
                    Spinner:
                        id: spray_style
                        text: "Brak"
                        values: ("Brak", "Delikatny", "Wyraźny", "Neon")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    Label:
                        text: "Motyw, akcent, spray i detale zmieniają się od razu."
                        size_hint_y: None
                        height: dp(28)
                        color: app.c_muted
                        font_size: "11sp"
                        halign: "left"
                        text_size: self.size
                BoxLayout:
                    id: section_chat
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height
                    spacing: dp(8)
                    opacity: 0
                    disabled: True
                    FieldLabel:
                        text: "Forma zwracania"
                    Spinner:
                        id: speech_form
                        text: "Na Ty"
                        values: ("Na Ty", "Pan/Pani", "Luźna")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Tempo / rytm mowy"
                    Spinner:
                        id: speech_pace
                        text: "Naturalna"
                        values: ("Spokojna", "Naturalna", "Dynamiczna")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Emoji w odpowiedziach (Inter nie rysuje emoji — lepiej Bez emoji)"
                    Spinner:
                        id: emoji_style
                        text: "Bez emoji"
                        values: ("Bez emoji", "Oszczędnie", "Swobodnie")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Język"
                    Spinner:
                        id: language
                        text: "Polski"
                        values: ("Polski", "English", "Auto")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Długość odpowiedzi"
                    Spinner:
                        id: response_length
                        text: "Normalna"
                        values: ("Krótka", "Normalna", "Szczegółowa")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Kreatywność"
                    Spinner:
                        id: creativity
                        text: "Zbalansowana"
                        values: ("Precyzyjna", "Zbalansowana", "Kreatywna")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Pamięć rozmowy"
                    TextInput:
                        id: memory_note
                        size_hint_y: None
                        height: dp(72)
                        foreground_color: app.c_text
                        background_color: app.c_panel_hi
                    FieldLabel:
                        text: "Pinezki faktów"
                    TextInput:
                        id: pinned_facts
                        size_hint_y: None
                        height: dp(90)
                        foreground_color: app.c_text
                        background_color: app.c_panel_hi
                BoxLayout:
                    id: section_model
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height
                    spacing: dp(8)
                    opacity: 0
                    disabled: True
                    FieldLabel:
                        text: "Dokładność AI (wiele modeli -> synteza)"
                    Spinner:
                        id: answer_quality
                        text: "Dokładny"
                        values: ("Szybki", "Dokładny")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Kontekst historii"
                    Spinner:
                        id: context_messages
                        text: "16"
                        values: ("8", "12", "16", "20")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Streaming na żywo"
                    Spinner:
                        id: streaming_enabled
                        text: "Włączone"
                        values: ("Włączone", "Wyłączone")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Pokazuj źródło odpowiedzi"
                    Spinner:
                        id: show_provenance
                        text: "Włączone"
                        values: ("Włączone", "Wyłączone")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Podpowiedzi na starcie"
                    Spinner:
                        id: show_suggestions
                        text: "Włączone"
                        values: ("Włączone", "Wyłączone")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    FieldLabel:
                        text: "Strażnik quoty"
                    Spinner:
                        id: quota_guard
                        text: "Włączone"
                        values: ("Włączone", "Wyłączone")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    Button:
                        text: "Przywróć domyślne ustawienia AI"
                        size_hint_y: None
                        height: dp(44)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                        on_release: app.reset_ai_defaults()
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            AccentButton:
                text: "Zapisz"
                on_release: app.save_settings()
            GhostButton:
                text: "Do czatu"
                height: dp(44)
                on_release: app.open_chat()
"""


class ChatBubble(Label):
    role = StringProperty("assistant")
    markup = True
    raw_text = StringProperty("")

    def __init__(self, **kwargs):
        self.raw_text = kwargs.pop("raw_text", "")
        super().__init__(**kwargs)
        self._long_press_scheduled = False

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._long_press_scheduled = True
            Clock.schedule_once(self._on_long_press, 0.55)
            return super().on_touch_down(touch)
        return False

    def on_touch_up(self, touch):
        if self._long_press_scheduled:
            Clock.unschedule(self._on_long_press)
            self._long_press_scheduled = False
        return super().on_touch_up(touch)

    def _on_long_press(self, *_args):
        self._long_press_scheduled = False
        app = App.get_running_app()
        if app and hasattr(app, "show_bubble_actions"):
            app.show_bubble_actions(self)


class ThemeCard(BoxLayout):
    """Mini preview of a theme: surface, assistant bubble, user bubble, name."""

    def __init__(self, name, colors, selected, callback, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.size_hint = (None, None)
        self.size = (dp(104), dp(108))
        self.padding = [dp(8), dp(8), dp(8), dp(6)]
        self._colors = colors
        self._selected = selected
        self._callback = callback
        self.add_widget(Widget())
        caption = Label(
            text=name,
            font_size=sp(12),
            color=list(colors["c_text"]),
            size_hint_y=None,
            height=dp(18),
            halign="center",
            valign="middle",
        )
        caption.bind(size=lambda widget, size: setattr(widget, "text_size", size))
        self.add_widget(caption)
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_args):
        self.canvas.before.clear()
        c = self._colors
        ring = c["c_accent"] if self._selected else c["c_line"]
        with self.canvas.before:
            Color(*ring)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(16)])
            inset = dp(2 if self._selected else 1)
            Color(*c["c_panel"])
            RoundedRectangle(
                pos=(self.x + inset, self.y + inset),
                size=(self.width - 2 * inset, self.height - 2 * inset),
                radius=[dp(15)],
            )
            pw, ph = self.width - dp(20), dp(62)
            px, py = self.x + dp(10), self.top - dp(10) - ph
            Color(*c["c_bg"])
            RoundedRectangle(pos=(px, py), size=(pw, ph), radius=[dp(10)])
            Color(*c["c_assist"])
            RoundedRectangle(
                pos=(px + dp(8), py + dp(9)), size=(pw * 0.58, dp(15)), radius=[dp(7)]
            )
            Color(*c["c_user"])
            RoundedRectangle(
                pos=(px + pw * 0.34, py + dp(32)), size=(pw * 0.56, dp(15)), radius=[dp(7)]
            )

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._callback()
            return True
        return False


class ColorDot(Widget):
    """Round accent swatch; ``rgba`` None draws the "from theme" ring."""

    def __init__(self, rgba, ring_rgba, selected, callback, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(32), dp(32)), **kwargs)
        self._rgba = rgba
        self._ring = ring_rgba
        self._selected = selected
        self._callback = callback
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_args):
        self.canvas.clear()
        with self.canvas:
            if self._selected:
                Color(*self._ring)
                Ellipse(
                    pos=(self.x - dp(3), self.y - dp(3)),
                    size=(self.width + dp(6), self.height + dp(6)),
                )
            if self._rgba is None:
                Color(*self._ring)
                Line(circle=(self.center_x, self.center_y, self.width / 2), width=dp(1.4))
                Line(points=[self.x + dp(8), self.y + dp(8), self.right - dp(8), self.top - dp(8)], width=dp(1.2))
            else:
                Color(*self._rgba)
                Ellipse(pos=self.pos, size=self.size)
        if self._selected and self._rgba is not None:
            tick = on_accent_color(self._rgba)
            with self.canvas:
                Color(*tick)
                Line(
                    points=[
                        self.x + self.width * 0.28, self.center_y,
                        self.x + self.width * 0.44, self.y + self.height * 0.30,
                        self.x + self.width * 0.74, self.y + self.height * 0.70,
                    ],
                    width=dp(1.8),
                )

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._callback()
            return True
        return False


class NexusMark(Widget):
    pulse = NumericProperty(1.0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        theme = THEME_PRESETS[DEFAULT_THEME]
        with self.canvas:
            self._color = Color(*theme["mark"])
            self._outer = Ellipse(pos=self.pos, size=self.size)
            Color(0.02, 0.02, 0.03, 1)
            self._inner = Ellipse(pos=self.pos, size=self.size)
            self._core = Color(*theme["mark_core"])
            self._dot = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync, pulse=self._sync)

    def apply_theme_colors(self, mark, mark_core):
        self._color.rgba = mark
        self._core.rgba = mark_core

    def _sync(self, *_args):
        w, h = self.size
        scale = self.pulse
        ow, oh = w * scale, h * scale
        ox = self.x + (w - ow) / 2
        oy = self.y + (h - oh) / 2
        self._outer.pos = (ox, oy)
        self._outer.size = (ow, oh)
        inset = min(ow, oh) * 0.18
        self._inner.pos = (ox + inset, oy + inset)
        self._inner.size = (ow - 2 * inset, oh - 2 * inset)
        dw = min(ow, oh) * 0.28
        self._dot.pos = (self.center_x - dw / 2, self.center_y - dw / 2)
        self._dot.size = (dw, dw)


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("Gotowy")
    link_text = StringProperty("Połączenie: sprawdzanie…")


class SettingsScreen(Screen):
    connection_status = StringProperty("Status połączenia: nie sprawdzono")


class PersonalizeScreen(Screen):
    pass


class HistoryScreen(Screen):
    pass


def load_json(path, default):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default.copy() if isinstance(default, dict) else list(default)
    if isinstance(default, dict) and isinstance(data, dict):
        # Merge so upgrades keep new AI knobs without wiping user values.
        merged = default.copy()
        merged.update(data)
        return merged
    return data if data is not None else (
        default.copy() if isinstance(default, dict) else list(default)
    )


class NexusApp(App):
    title = "NEXUS AI"
    c_bg = ListProperty(list(_DEFAULT_THEME["c_bg"]))
    c_bg_top = ListProperty(list(_DEFAULT_THEME["c_bg_top"]))
    c_panel = ListProperty(list(_DEFAULT_THEME["c_panel"]))
    c_panel_hi = ListProperty(list(_DEFAULT_THEME["c_panel_hi"]))
    c_assist = ListProperty(list(_DEFAULT_THEME["c_assist"]))
    c_user = ListProperty(list(_DEFAULT_THEME["c_user"]))
    c_accent = ListProperty(list(_DEFAULT_THEME["c_accent"]))
    c_accent_dim = ListProperty(list(_DEFAULT_THEME["c_accent_dim"]))
    c_text = ListProperty(list(_DEFAULT_THEME["c_text"]))
    c_muted = ListProperty(list(_DEFAULT_THEME["c_muted"]))
    c_line = ListProperty(list(_DEFAULT_THEME["c_line"]))
    c_on_accent = ListProperty(list(on_accent_color(_DEFAULT_THEME["c_accent"])))
    bubble_font = StringProperty("15sp")
    mono_font = StringProperty("Roboto")

    def build(self):
        try:
            return self._build_ui()
        except Exception:
            return self._build_crash_screen(traceback.format_exc())

    def on_start(self):
        # Soft keyboard: only after the Android Window exists (never at import).
        try:
            from kivy.core.window import Window

            Window.softinput_mode = "below_target"
        except Exception:
            try:
                from kivy.core.window import Window

                Window.softinput_mode = "pan"
            except Exception:
                pass

    def _build_crash_screen(self, detail):
        _write_crash_log(detail)
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        root.add_widget(
            Label(
                text="NEXUS nie mógł się uruchomić",
                bold=True,
                color=(0.98, 0.96, 0.96, 1),
                size_hint_y=None,
                height=dp(36),
            )
        )
        root.add_widget(
            Label(
                text=(
                    "Zapisano raport w:\n{}\n\n"
                    "Wróć do poprzedniego APK albo wyślij ten plik do wsparcia."
                ).format(CRASH_LOG_FILE),
                color=(0.85, 0.8, 0.85, 1),
                halign="left",
                valign="top",
            )
        )
        # Keep last lines of traceback visible for field debugging.
        tail = "\n".join((detail or "").strip().splitlines()[-12:])
        crash_label = Label(
            text=tail or "(brak traceback)",
            color=(0.75, 0.55, 0.55, 1),
            font_size="11sp",
            halign="left",
            valign="top",
        )
        crash_label.bind(
            size=lambda widget, _sz: setattr(widget, "text_size", (widget.width, None))
        )
        root.add_widget(crash_label)
        return root

    def _build_ui(self):
        if _register_fonts():
            self.mono_font = "Mono"
        self.settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        self._normalize_settings()
        self._migrate_appearance()
        self.apply_theme(
            self.settings.get("theme", DEFAULT_THEME),
            self.settings.get("accent", DEFAULT_ACCENT),
            persist=False,
        )
        self.bubble_font = _FONT_SIZES.get(
            self.settings.get("font_size", "Normalny"), "15sp"
        )
        self.conversations = load_json(CONVERSATIONS_FILE, [])
        if not isinstance(self.conversations, list):
            self.conversations = []
        self.request_in_progress = False
        self._cancel_event = threading.Event()
        self._stream_response = None
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
        self._backend_awake = False
        self._last_cooling = 0
        self._request_started_at = 0.0
        self._passports = load_json(PASSPORTS_FILE, [])
        if not isinstance(self._passports, list):
            self._passports = []
        # Migrate pinned facts from dedicated file if settings key empty.
        if not (self.settings.get("pinned_facts") or "").strip() and PINNED_FACTS_FILE.is_file():
            try:
                pinned = json.loads(PINNED_FACTS_FILE.read_text(encoding="utf-8"))
                if isinstance(pinned, str):
                    self.settings["pinned_facts"] = pinned[:2000]
                elif isinstance(pinned, list):
                    self.settings["pinned_facts"] = "\n".join(str(x) for x in pinned)[:2000]
            except (OSError, ValueError):
                pass
        self._ensure_active_conversation()
        # KV binds colors via app.* ListProperties (live theme switching).
        Builder.load_string(KV)
        self.sm = ScreenManager(transition=FadeTransition(duration=0.25))
        self.splash = SplashScreen()
        self.chat_screen = ChatScreen()
        self.history_screen = HistoryScreen()
        self.settings_screen = SettingsScreen()
        self.personalize_screen = PersonalizeScreen()
        self._personalize_section = "look"
        for screen in (
            self.splash,
            self.chat_screen,
            self.history_screen,
            self.settings_screen,
            self.personalize_screen,
        ):
            self.sm.add_widget(screen)
        # Splash mark exists now — sync its canvas to the saved theme.
        self.apply_theme(
            self.settings.get("theme", DEFAULT_THEME),
            self.settings.get("accent", DEFAULT_ACCENT),
            persist=False,
        )
        Clock.schedule_once(self._run_splash, 0.15)
        Clock.schedule_once(self._restore_draft, 0.4)
        # Wake Render Free in the background while the user reads the splash.
        threading.Thread(target=self._wake_backend, daemon=True).start()
        return self.sm

    def _wake_backend(self):
        """Best-effort /health ping so cold start overlaps with UI, not first chat."""
        base = (self.settings.get("api_url") or "").rstrip("/")
        if not base:
            return
        try:
            _validate_api_base(base)
            response = requests.get(
                base + "/health",
                timeout=HEALTH_WAKE_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
            if response.status_code < 500:
                self._backend_awake = True
                cooling = None
                models = []
                models_ready = False
                try:
                    payload = response.json()
                    cooling = payload.get("providers_cooling")
                    models = payload.get("models") or []
                    models_ready = bool(
                        payload.get("models_ready", payload.get("models_configured"))
                    )
                except Exception:
                    payload = {}
                if isinstance(cooling, int) and cooling > 0:
                    self._last_cooling = cooling
                    msg = "Online · {} model(e) na cooldown".format(cooling)
                    link = "online · cooldown {}".format(cooling)
                else:
                    self._last_cooling = 0
                    if isinstance(models, list) and models:
                        msg = "Online · {} modeli{}".format(
                            len(models),
                            " gotowych" if models_ready else " (czekają na klucze)",
                        )
                    else:
                        msg = "Online · serwer gotowy"
                    link = "online"
                models_line = None
                if isinstance(models, list) and models:
                    models_line = "Modele AI ({}): {}{}".format(
                        len(models),
                        ", ".join(str(m) for m in models),
                        " · gotowe" if models_ready else " · ustaw klucze w Render",
                    )
                Clock.schedule_once(
                    lambda _dt, s=msg, l=link, m=models_line: self._set_connection_ui(s, l, m),
                    0,
                )
        except (requests.RequestException, ValueError):
            Clock.schedule_once(
                lambda _dt: self._set_connection_ui(
                    "Offline / cold start — Local Brain działa lokalnie",
                    "offline",
                ),
                0,
            )

    def _set_connection_ui(self, status, link, models_line=None):
        self.chat_screen.status_text = status
        self.chat_screen.link_text = link
        if hasattr(self, "settings_screen"):
            pretty = link.replace("Połączenie: ", "")
            self.settings_screen.connection_status = "Status połączenia: {}".format(pretty)
            if models_line and hasattr(self.settings_screen, "ids"):
                try:
                    self.settings_screen.ids.models_status.text = models_line
                except Exception:
                    pass

    def _ensure_active_conversation(self):
        active = self.settings.get("active_conversation_id") or ""
        found = next((c for c in self.conversations if c.get("id") == active), None)
        if found is None:
            found = self._create_conversation(title="Nowa rozmowa", persist=True)
        self.active = found

    def _create_conversation(self, title="Nowa rozmowa", persist=True):
        item = {
            "id": uuid.uuid4().hex,
            "title": title,
            "created_at": int(time.time()),
            "updated_at": int(time.time()),
            "messages": [],
        }
        if persist:
            self.conversations.insert(0, item)
            self.settings["active_conversation_id"] = item["id"]
            # Bind before persist() so the trim/copy rebind keeps this conversation.
            self.active = item
            self.persist()
            return self.active
        return item

    def persist(self):
        SETTINGS_FILE.write_text(
            json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        # Cap stored conversations and messages.
        active_id = ""
        try:
            active_id = (self.active or {}).get("id") or ""
        except Exception:
            active_id = self.settings.get("active_conversation_id") or ""
        trimmed = []
        for conv in self.conversations[:40]:
            if not isinstance(conv, dict):
                continue
            messages = [
                m for m in conv.get("messages", [])[-100:]
                if isinstance(m, dict)
                and m.get("role") in ("user", "assistant")
                and isinstance(m.get("content"), str)
            ]
            trimmed.append({
                "id": conv.get("id") or uuid.uuid4().hex,
                "title": str(conv.get("title") or "Rozmowa")[:80],
                "created_at": int(conv.get("created_at") or time.time()),
                "updated_at": int(conv.get("updated_at") or time.time()),
                "messages": messages,
            })
        self.conversations = trimmed
        # Rebuild copies break identity: rebind self.active to the matching dict
        # or later saves write into a detached object and history is lost.
        if active_id:
            rebound = next((c for c in self.conversations if c.get("id") == active_id), None)
            if rebound is not None:
                self.active = rebound
                self.settings["active_conversation_id"] = active_id
        CONVERSATIONS_FILE.write_text(
            json.dumps(self.conversations, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _run_splash(self, *_args):
        mark = self.splash.ids.mark
        brand = self.splash.ids.brand
        tagline = self.splash.ids.tagline
        version = self.splash.ids.version_label
        version.text = "v{}".format(__version__)
        Animation(pulse=1.18, duration=0.55, t="out_quad").start(mark)
        Animation(opacity=1, duration=0.45, t="out_quad").start(brand)
        Animation(opacity=1, duration=0.55, t="out_quad").start(tagline)
        Animation(opacity=1, duration=0.65, t="out_quad").start(version)
        Clock.schedule_once(lambda _dt: self._finish_splash(), 1.35)

    def _finish_splash(self):
        self.open_chat()
        self.render_history()
        # CI must verify that startup reached the actual chat screen, not only
        # that Android created a process/window while Python is still unpacking.
        print("NEXUS_UI_READY screen={}".format(self.sm.current), flush=True)
        # Real phones cannot reach the Android-emulator loopback default.
        url = (self.settings.get("api_url") or "").strip()
        if any(h in url for h in ("10.0.2.2", "10.0.3.2", "127.0.0.1", "localhost")):
            self.chat_screen.link_text = "ustaw HTTPS w Ustawieniach"
            if not self._backend_awake:
                self.chat_screen.status_text = (
                    "Local Brain OK lokalnie · ustaw adres serwera HTTPS"
                )

    def open_chat(self):
        self.sm.current = "chat"
        print("NEXUS_SCREEN_CHAT", flush=True)
        self._restore_draft()

    def _restore_draft(self, *_args):
        try:
            draft = DRAFT_FILE.read_text(encoding="utf-8")
        except OSError:
            return
        field = self.chat_screen.ids.message_input
        if draft and not (field.text or "").strip():
            field.text = draft[:4000]

    def _save_draft(self, text):
        try:
            if text.strip():
                DRAFT_FILE.write_text(text[:4000], encoding="utf-8")
            elif DRAFT_FILE.is_file():
                DRAFT_FILE.unlink()
        except OSError:
            pass

    def _record_passport(self, *, path, provenance, latency_ms, message_preview):
        """Unique: local reply passport — audit trail no cloud AI stores on-device."""
        entry = {
            "ts": int(time.time()),
            "path": path,
            "provenance": provenance or "",
            "latency_ms": int(latency_ms),
            "preview": (message_preview or "")[:80],
            "cooling": int(self._last_cooling or 0),
        }
        self._passports = ([entry] + list(self._passports))[:40]
        try:
            PASSPORTS_FILE.write_text(
                json.dumps(self._passports, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def last_passport_text(self):
        if not self._passports:
            return "Brak paszportów odpowiedzi — wyślij dowolne pytanie."
        lines = ["Ostatnie paszporty odpowiedzi (tylko na urządzeniu):"]
        for item in self._passports[:5]:
            lines.append(
                "· {} | {} | {} ms | cooling={} | {}".format(
                    time.strftime("%H:%M:%S", time.localtime(item.get("ts") or 0)),
                    item.get("path") or "?",
                    item.get("latency_ms") or 0,
                    item.get("cooling") or 0,
                    item.get("provenance") or item.get("preview") or "",
                )
            )
        return "\n".join(lines)

    def collect_diagnostic_report(self) -> str:
        """Clean, secret-free report for Ari / debugging."""
        lines = [
            "=== NEXUS Diagnostic Report (dla Ari) ===",
            "version: {}".format(__version__),
            "time: {}".format(time.strftime("%Y-%m-%d %H:%M:%S")),
            "api_url: {}".format((self.settings.get("api_url") or "(brak)")[:100]),
            "assistant: {}".format(self.settings.get("assistant_name", "NEXUS")),
            "theme: {} / accent: {}".format(
                self.settings.get("theme", "?"),
                self.settings.get("accent", "?"),
            ),
            "streaming: {}".format(bool(self.settings.get("streaming_enabled", True))),
            "font_size: {}".format(self.settings.get("font_size", "Normalny")),
            "",
            "--- Last crash (snippet) ---",
        ]
        try:
            if CRASH_LOG_FILE.exists():
                crash = CRASH_LOG_FILE.read_text(encoding="utf-8", errors="replace")[:1000]
                lines.append(crash or "(pusty)")
            else:
                lines.append("(brak last_crash.txt)")
        except Exception:
            lines.append("(nie udało się odczytać crash log)")
        lines.append("")
        lines.append("--- Recent passports ---")
        lines.append(self.last_passport_text())
        lines.append("")
        lines.append("Skopiuj cały ten raport i wyślij Ari.")
        return "\n".join(lines)

    def open_history(self):
        print("NEXUS_SCREEN_HISTORY", flush=True)
        container = self.history_screen.ids.conversation_list
        container.clear_widgets()
        if not self.conversations:
            empty = Label(
                text="Nie masz jeszcze zapisanych rozmów.\nNowa rozmowa zaczyna się na ekranie czatu.",
                color=C_MUTED,
                size_hint_y=None,
                height=dp(64),
                halign="left",
                valign="middle",
            )
            empty.bind(size=lambda widget, size: setattr(widget, "text_size", size))
            container.add_widget(empty)
        for conv in self.conversations:
            title = conv.get("title") or "Rozmowa"
            count = len(conv.get("messages") or [])
            row = BoxLayout(
                size_hint_y=None,
                height=dp(64),
                spacing=dp(8),
                padding=(dp(10), dp(6)),
            )
            with row.canvas.before:
                Color(*C_LINE)
                RoundedRectangle(pos=row.pos, size=row.size, radius=[dp(16)])
                Color(*C_PANEL)
                RoundedRectangle(
                    pos=(row.x + dp(1), row.y + dp(1)),
                    size=(row.width - dp(2), row.height - dp(2)),
                    radius=[dp(15)],
                )
            def redraw_row(widget, *_args):
                widget.canvas.before.clear()
                with widget.canvas.before:
                    Color(*C_LINE)
                    RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(16)])
                    Color(*C_PANEL)
                    RoundedRectangle(
                        pos=(widget.x + dp(1), widget.y + dp(1)),
                        size=(widget.width - dp(2), widget.height - dp(2)),
                        radius=[dp(15)],
                    )
            row.bind(pos=redraw_row, size=redraw_row)
            open_btn = Button(
                text="{}\\n{} wiadomości".format(title[:42], count),
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                color=C_TEXT,
                halign="left",
                valign="middle",
                font_size="13sp",
                shorten=True,
            )
            open_btn.bind(size=lambda btn, _sz: setattr(
                btn, "text_size", (btn.width - dp(8), btn.height)
            ))
            cid = conv.get("id")
            open_btn.bind(
                on_release=lambda _btn, conversation_id=cid: self.switch_conversation(
                    conversation_id
                )
            )
            del_btn = Button(
                text="Usuń",
                size_hint_x=None,
                width=dp(54),
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                color=C_MUTED,
                font_size="11sp",
            )
            del_btn.bind(
                on_release=lambda _btn, conversation_id=cid: self.confirm_delete_conversation(
                    conversation_id
                )
            )
            row.add_widget(open_btn)
            row.add_widget(del_btn)
            container.add_widget(row)
        self.sm.current = "history"

    def confirm_delete_conversation(self, conversation_id):
        title = next(
            (
                (c.get("title") or "Rozmowa")
                for c in self.conversations
                if c.get("id") == conversation_id
            ),
            "Rozmowa",
        )
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(
            Label(
                text="Usunąć rozmowę „{}”?".format(str(title)[:42]),
                color=C_TEXT,
            )
        )
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        yes = Button(text="Usuń", background_normal="", background_color=C_ACCENT, color=C_TEXT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL_HI, color=C_TEXT)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        popup = self._noir_popup("Potwierdź", content, size_hint=(0.88, 0.32))

        def _go(*_a):
            popup.dismiss()
            self.delete_conversation(conversation_id)

        yes.bind(on_release=_go)
        no.bind(on_release=popup.dismiss)
        popup.open()

    def delete_conversation(self, conversation_id):
        self.conversations = [
            c for c in self.conversations if c.get("id") != conversation_id
        ]
        if self.active.get("id") == conversation_id:
            if self.conversations:
                self.active = self.conversations[0]
                self.settings["active_conversation_id"] = self.active["id"]
            else:
                self.active = self._create_conversation(title="Nowa rozmowa", persist=False)
                self.conversations.insert(0, self.active)
                self.settings["active_conversation_id"] = self.active["id"]
            self._clear_composer()
            self.render_history()
        self.persist()
        self.open_history()
        self.chat_screen.status_text = "Usunięto rozmowę"

    def _clear_composer(self):
        """Drop lingering edit/draft text when changing conversations."""
        try:
            self.chat_screen.ids.message_input.text = ""
        except Exception:
            pass
        self._save_draft("")

    def switch_conversation(self, conversation_id):
        found = next((c for c in self.conversations if c.get("id") == conversation_id), None)
        if not found:
            return
        self.active = found
        self.settings["active_conversation_id"] = conversation_id
        self.persist()
        self._clear_composer()
        self.open_chat()
        self.render_history()
        self.chat_screen.status_text = "Przełączono rozmowę"

    def new_conversation(self):
        print("NEXUS_NEW_CONVERSATION", flush=True)
        self.active = self._create_conversation(title="Nowa rozmowa")
        self._clear_composer()
        self.open_chat()
        self.render_history()
        self.chat_screen.status_text = "Nowa rozmowa"

    def render_history(self):
        container = self.chat_screen.ids.messages
        container.clear_widgets()
        name = self.settings.get("assistant_name", "NEXUS")
        title = self.chat_screen.ids.get("header_title")
        if title is not None:
            title.text = name
        messages = self.active.get("messages") or []
        if not messages:
            self.add_bubble(
                "**Cześć. Jestem {}.**\n\n"
                "W czym mogę Ci dzisiaj pomóc? Możesz zapytać o cokolwiek, "
                "a ja zajmę się resztą.".format(name),
                "assistant",
            )
            if self.settings.get("show_suggestions", True) and not self.settings.get("focus_mode", False):
                self._add_suggestion_row()
        else:
            for item in messages[-100:]:
                content = item.get("content") or ""
                role = item.get("role") or "assistant"
                provenance = (item.get("provenance") or "").strip()
                if (
                    role == "assistant"
                    and provenance
                    and provenance not in content
                    and self.settings.get("show_provenance", True)
                ):
                    content = "{}\n\n· {}".format(content, provenance)
                self.add_bubble(content, role)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def _add_suggestion_row(self):
        # Compact, horizontally scrolling prompt chips instead of a grid of
        # square desktop-style buttons.
        scroll = ScrollView(
            size_hint_y=None,
            height=dp(42),
            do_scroll_x=True,
            do_scroll_y=False,
            bar_width=0,
            scroll_type=["content"],
        )
        row = BoxLayout(
            orientation="horizontal",
            size_hint=(None, None),
            height=dp(38),
            spacing=dp(8),
        )
        row.bind(minimum_width=row.setter("width"))
        prompts = self._smart_suggestions() if hasattr(self, "_smart_suggestions") else SUGGESTION_PROMPTS
        for prompt in prompts:
            btn = Button(
                text=prompt,
                size_hint=(None, None),
                size=(dp(126), dp(36)),
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                color=C_TEXT,
                font_size="11sp",
            )
            def draw_chip(widget, *_args):
                widget.canvas.before.clear()
                with widget.canvas.before:
                    Color(*C_LINE)
                    RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(18)])
                    Color(*C_PANEL_HI)
                    RoundedRectangle(
                        pos=(widget.x + dp(1), widget.y + dp(1)),
                        size=(widget.width - dp(2), widget.height - dp(2)),
                        radius=[dp(17)],
                    )
            btn.bind(pos=draw_chip, size=draw_chip)
            btn.bind(on_release=lambda _b, p=prompt: self._use_suggestion(p))
            row.add_widget(btn)
        scroll.add_widget(row)
        self.chat_screen.ids.messages.add_widget(scroll)

    def _use_suggestion(self, prompt):
        if self.request_in_progress:
            return
        self.chat_screen.ids.message_input.text = prompt
        self.send_message()

    def add_bubble(self, text, role):
        bubble = ChatBubble(text=format_chat_text(text), role=role, raw_text=text or "")
        self.chat_screen.ids.messages.add_widget(bubble)
        return bubble

    def show_bubble_actions(self, bubble):
        """Long-press quick actions on a message."""
        raw = (bubble.raw_text or bubble.text or "").strip()
        if not raw:
            return
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        content.add_widget(Label(text="Szybkie akcje", color=C_TEXT, size_hint_y=None, height=dp(28)))
        actions = BoxLayout(orientation="vertical", spacing=6)
        def _copy(*_):
            try:
                Clipboard.copy(raw)
                self.chat_screen.status_text = "Skopiowano"
            except Exception:
                pass
            popup.dismiss()
        def _pin(*_):
            fact = raw[:180]
            existing = (self.settings.get("pinned_facts") or "").strip()
            merged = (existing + "\n" + fact).strip() if existing else fact
            self.settings["pinned_facts"] = merged[:2000]
            self.persist()
            self.chat_screen.status_text = "Dodano pinezkę"
            popup.dismiss()
        def _note(*_):
            self._save_quick_note(raw[:300])
            self.chat_screen.status_text = "Zapisano jako notatkę"
            popup.dismiss()
        for label, fn in (("Kopiuj", _copy), ("Pineżka", _pin), ("Notatka", _note)):
            btn = Button(text=label, size_hint_y=None, height=dp(40),
                         background_normal="", background_color=C_PANEL_HI, color=C_TEXT)
            btn.bind(on_release=fn)
            actions.add_widget(btn)
        content.add_widget(actions)
        popup = self._noir_popup("Akcje", content, size_hint=(0.8, 0.42))
        popup.open()

    def _set_cancel_enabled(self, enabled):
        btn = self.chat_screen.ids.cancel_btn
        btn.disabled = not enabled
        btn.opacity = 1.0 if enabled else 0.45

    def cancel_generation(self):
        if not self.request_in_progress:
            return
        self._cancel_event.set()
        response = self._stream_response
        if response is not None:
            try:
                response.close()
            except Exception:
                pass
        partial = (self._stream_text or "").strip()
        if partial and self._stream_bubble is not None:
            # Keep whatever streamed so far — do not pretend the call succeeded fully.
            self.active.setdefault("messages", []).append(
                {"role": "assistant", "content": partial}
            )
            self.active["updated_at"] = int(time.time())
            self.persist()
        elif self._stream_bubble is not None:
            # Nothing arrived yet — drop the placeholder "…" bubble.
            try:
                self.chat_screen.ids.messages.remove_widget(self._stream_bubble)
            except Exception:
                pass
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
        self._request_started_at = 0.0
        self.chat_screen.status_text = "Anulowano"

    def _begin_stream_bubble(self):
        self._stream_text = ""
        self._stream_bubble = self.add_bubble("…", "assistant")
        self.chat_screen.ids.scroll.scroll_y = 0

    def _append_stream_delta(self, chunk):
        if not chunk:
            return
        self._stream_text += chunk
        bubble = self._stream_bubble
        if bubble is None:
            return
        bubble.text = format_chat_text(self._stream_text)
        self.chat_screen.ids.scroll.scroll_y = 0

    def _replace_stream_bubble(self, text):
        self._stream_text = text
        bubble = self._stream_bubble
        if bubble is None:
            self._stream_bubble = self.add_bubble(text, "assistant")
        else:
            bubble.text = format_chat_text(text)

    @staticmethod
    def _spinner_bool(value, default=True):
        if value == _ON:
            return True
        if value == _OFF:
            return False
        return bool(default)

    @staticmethod
    def _bool_spinner(flag):
        return _ON if flag else _OFF

    def _normalize_settings(self):
        """Coerce persisted settings so Spinner.text always gets a str from values."""
        s = self.settings if isinstance(self.settings, dict) else {}
        if not isinstance(self.settings, dict):
            self.settings = DEFAULT_SETTINGS.copy()
            s = self.settings

        def _pick(key, allowed, default):
            value = s.get(key, default)
            if not isinstance(value, str) or value not in allowed:
                s[key] = default
            else:
                s[key] = value

        for key in ("assistant_name", "personality", "custom_instructions", "api_key",
                    "memory_note", "pinned_facts", "active_conversation_id"):
            value = s.get(key, DEFAULT_SETTINGS.get(key, ""))
            s[key] = str(value) if value is not None else DEFAULT_SETTINGS.get(key, "")

        url = str(s.get("api_url") or "").strip().rstrip("/")
        if not url or url in _LEGACY_EMULATOR_URLS:
            url = _PRODUCTION_API_URL
        s["api_url"] = url

        _pick("language", _LANGUAGE_HINTS, DEFAULT_SETTINGS["language"])
        _pick("response_length", _LENGTH_HINTS, DEFAULT_SETTINGS["response_length"])
        _pick("creativity", _CREATIVITY_HINTS, DEFAULT_SETTINGS["creativity"])
        _pick("answer_quality", _QUALITY_API, DEFAULT_SETTINGS["answer_quality"])
        _pick("font_size", _FONT_SIZES, DEFAULT_SETTINGS["font_size"])
        _pick("speech_form", _SPEECH_FORM_HINTS, DEFAULT_SETTINGS["speech_form"])
        _pick("speech_pace", _SPEECH_PACE_HINTS, DEFAULT_SETTINGS["speech_pace"])
        _pick("emoji_style", _EMOJI_HINTS, DEFAULT_SETTINGS["emoji_style"])
        _pick(
            "context_messages",
            ("8", "12", "16", "20"),
            DEFAULT_SETTINGS["context_messages"],
        )
        theme = canonicalize_theme(s.get("theme", DEFAULT_THEME))
        s["theme"] = theme if theme in THEME_PRESETS else DEFAULT_THEME
        if s.get("accent") not in ACCENTS:
            s["accent"] = DEFAULT_ACCENT
        for key in ("streaming_enabled", "show_provenance", "show_suggestions", "quota_guard"):
            value = s.get(key, DEFAULT_SETTINGS[key])
            if isinstance(value, str):
                s[key] = self._spinner_bool(value, DEFAULT_SETTINGS[key])
            else:
                s[key] = bool(value)
        self.settings = s

    def _migrate_appearance(self):
        """Restore Noir defaults + map legacy Crimson Night → Karmazyn."""
        theme = canonicalize_theme(self.settings.get("theme", DEFAULT_THEME))
        if theme not in THEME_PRESETS:
            theme = DEFAULT_THEME
        self.settings["theme"] = theme
        if self.settings.get("accent") not in ACCENTS:
            self.settings["accent"] = DEFAULT_ACCENT
        if int(self.settings.get("ui_rev") or 0) < 4:
            # Fresh Noir personalize tabs + Jasny/Piasek/Karmazyn catalog.
            if theme not in THEME_PRESETS:
                self.settings["theme"] = DEFAULT_THEME
            self.settings["ui_rev"] = 4

    def apply_theme(self, theme_name, accent_id=None, persist=True):
        """Apply a named color theme + accent live (KV binds to App ListProperties)."""
        theme_name = canonicalize_theme(theme_name)
        if theme_name not in THEME_PRESETS:
            theme_name = DEFAULT_THEME
        if accent_id is None:
            accent_id = self.settings.get("accent", DEFAULT_ACCENT)
        if accent_id not in ACCENTS:
            accent_id = DEFAULT_ACCENT
        colors = sync_module_colors(theme_name, accent_id)
        spray = _SPRAY_STYLE.get(self.settings.get("spray_style", "Brak"), 0.0)
        if spray > 0:
            accent = colors["c_accent"]
            bg = colors["c_bg"]
            colors = dict(colors)
            colors["c_bg_top"] = list(mix(bg, accent, spray))
        for key, value in colors.items():
            if key.startswith("c_") and hasattr(self, key):
                setattr(self, key, list(value))
        self.c_on_accent = list(on_accent_color(colors["c_accent"]))
        # Update splash mark if already built.
        try:
            mark = self.splash.ids.mark
            mark.apply_theme_colors(colors["mark"], colors["mark_core"])
        except Exception:
            pass
        if persist:
            self.settings["theme"] = theme_name
            self.settings["accent"] = accent_id

    def _pick_appearance(self, theme=None, accent=None):
        """Theme card / accent dot tapped: apply live and keep it."""
        theme = theme or self.settings.get("theme", DEFAULT_THEME)
        accent = accent or self.settings.get("accent", DEFAULT_ACCENT)
        self.apply_theme(theme, accent, persist=True)
        self.persist()
        self._render_appearance_pickers()

    def _prefs_ids(self):
        """Personalize screen holds Wygląd / Czat / Model controls."""
        return self.personalize_screen.ids

    def _render_appearance_pickers(self):
        ids = self._prefs_ids()
        current = canonicalize_theme(self.settings.get("theme", DEFAULT_THEME))
        if current not in THEME_PRESETS:
            current = DEFAULT_THEME
        accent = self.settings.get("accent", DEFAULT_ACCENT)
        ids.theme_cards.clear_widgets()
        for name in THEME_NAMES:
            ids.theme_cards.add_widget(
                ThemeCard(
                    name,
                    THEME_PRESETS[name],
                    name == current,
                    lambda name=name: self._pick_appearance(theme=name),
                )
            )
        ids.accent_row.clear_widgets()
        ring = self.c_text
        for key, spec in ACCENTS.items():
            ids.accent_row.add_widget(
                ColorDot(
                    spec["rgba"],
                    ring,
                    key == accent,
                    lambda key=key: self._pick_appearance(accent=key),
                )
            )

    def open_personalize(self):
        print("NEXUS_SCREEN_PERSONALIZE", flush=True)
        self._fill_personalize_fields()
        self.show_personalize_section(getattr(self, "_personalize_section", "look"))
        self.sm.current = "personalize"

    def show_personalize_section(self, section):
        self._personalize_section = section
        ids = self._prefs_ids()
        for name in ("look", "chat", "model"):
            box = ids["section_{}".format(name)]
            active = name == section
            box.opacity = 1 if active else 0
            box.disabled = not active
            # Collapse inactive sections so scroll height stays honest.
            if active:
                box.height = box.minimum_height
                box.size_hint_y = None
            else:
                box.height = 0
                box.size_hint_y = None
        for name, btn_id in (("look", "tab_look"), ("chat", "tab_chat"), ("model", "tab_model")):
            btn = ids[btn_id]
            active = name == section
            btn.background_color = list(self.c_accent) if active else (0, 0, 0, 0)
            btn.color = list(self.c_on_accent) if active else list(self.c_muted)

    def _fill_personalize_fields(self):
        self._normalize_settings()
        ids = self._prefs_ids()
        self._render_appearance_pickers()
        ids.chat_font_size.text = str(
            self.settings.get("font_size", DEFAULT_SETTINGS["font_size"])
        )
        ids.bubble_radius.text = str(
            self.settings.get("bubble_radius", DEFAULT_SETTINGS["bubble_radius"])
        )
        ids.ui_density.text = str(
            self.settings.get("ui_density", DEFAULT_SETTINGS["ui_density"])
        )
        ids.spray_style.text = str(
            self.settings.get("spray_style", DEFAULT_SETTINGS["spray_style"])
        )
        ids.speech_form.text = str(
            self.settings.get("speech_form", DEFAULT_SETTINGS["speech_form"])
        )
        ids.speech_pace.text = str(
            self.settings.get("speech_pace", DEFAULT_SETTINGS["speech_pace"])
        )
        ids.emoji_style.text = str(
            self.settings.get("emoji_style", DEFAULT_SETTINGS["emoji_style"])
        )
        ids.language.text = str(self.settings.get("language", DEFAULT_SETTINGS["language"]))
        ids.response_length.text = str(
            self.settings.get("response_length", DEFAULT_SETTINGS["response_length"])
        )
        ids.creativity.text = str(
            self.settings.get("creativity", DEFAULT_SETTINGS["creativity"])
        )
        ids.answer_quality.text = str(
            self.settings.get("answer_quality", DEFAULT_SETTINGS["answer_quality"])
        )
        ids.context_messages.text = str(
            self.settings.get("context_messages", DEFAULT_SETTINGS["context_messages"])
        )
        ids.streaming_enabled.text = self._bool_spinner(
            self.settings.get("streaming_enabled", True)
        )
        ids.show_provenance.text = self._bool_spinner(
            self.settings.get("show_provenance", True)
        )
        ids.show_suggestions.text = self._bool_spinner(
            self.settings.get("show_suggestions", True)
        )
        ids.memory_note.text = self.settings.get(
            "memory_note", DEFAULT_SETTINGS["memory_note"]
        )
        ids.pinned_facts.text = self.settings.get("pinned_facts", "")
        ids.quota_guard.text = self._bool_spinner(self.settings.get("quota_guard", True))

    def show_moments(self):
        """Show local moments journal."""
        try:
            moments = load_json(APP_DIR / "moments.json", [])
            if not isinstance(moments, list) or not moments:
                self.popup("Momenty", "Brak zapisanych momentów.")
                return
            lines = ["Ostatnie momenty (lokalnie):"]
            for m in moments[:12]:
                ts = time.strftime("%H:%M", time.localtime(m.get("ts") or 0))
                lines.append("· {} · {} · {}".format(ts, m.get("kind", "?"), m.get("detail", "")[:60]))
            self.popup("Dziennik momentów", "\n".join(lines))
        except Exception as exc:
            self.popup("Momenty", str(exc))

    def quick_note(self):
        """Daily: save a quick local note."""
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        field = TextInput(
            hint_text="Szybka notatka…",
            multiline=True,
            size_hint_y=None,
            height=dp(100),
            foreground_color=C_TEXT,
            background_color=C_PANEL_HI,
        )
        content.add_widget(field)
        actions = BoxLayout(size_hint_y=None, height=dp(40), spacing=8)
        save = Button(text="Zapisz", background_normal="", background_color=C_ACCENT, color=C_TEXT)
        cancel = Button(text="Anuluj", background_normal="", background_color=C_PANEL_HI, color=C_TEXT)
        actions.add_widget(save)
        actions.add_widget(cancel)
        content.add_widget(actions)
        popup = self._noir_popup("Szybka notatka", content, size_hint=(0.9, 0.4))
        def _save(*_):
            text = (field.text or "").strip()
            if text:
                self._save_quick_note(text)
                self.popup("Notatka", "Zapisano lokalnie.")
            popup.dismiss()
        save.bind(on_release=_save)
        cancel.bind(on_release=popup.dismiss)
        popup.open()

    def _save_quick_note(self, text):
        try:
            notes = load_json(APP_DIR / "quick_notes.json", [])
            if not isinstance(notes, list):
                notes = []
            notes.insert(0, {"ts": int(time.time()), "text": text[:500]})
            notes = notes[:30]
            (APP_DIR / "quick_notes.json").write_text(
                json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            self._record_moment("quick_note", text[:80])
        except Exception:
            pass

    def show_today_notes(self):
        """Show today's quick notes."""
        try:
            notes = load_json(APP_DIR / "quick_notes.json", [])
            if not isinstance(notes, list) or not notes:
                self.popup("Notatki", "Brak notatek.")
                return
            today = time.strftime("%Y-%m-%d")
            lines = ["Dzisiejsze notatki:"]
            for n in notes[:15]:
                ts = time.strftime("%H:%M", time.localtime(n.get("ts") or 0))
                if time.strftime("%Y-%m-%d", time.localtime(n.get("ts") or 0)) == today:
                    lines.append("· {} · {}".format(ts, (n.get("text") or "")[:70]))
            if len(lines) == 1:
                lines.append("(brak na dziś)")
            self.popup("Notatki", "\n".join(lines))
        except Exception as exc:
            self.popup("Notatki", str(exc))

    def clear_draft(self):
        """Clear the composer draft."""
        self._save_draft("")
        try:
            self.chat_screen.ids.message_input.text = ""
        except Exception:
            pass
        self.chat_screen.status_text = "Szkic wyczyszczony"

    def show_shortcuts(self):
        """Premium free: local command shortcuts."""
        text = (
            "Skróty NEXUS (lokalne):\n"
            "· nexus diag / self-test — raport diagnostyczny\n"
            "· limity — status quoty\n"
            "· która godzina — czas bez sieci\n"
            "· paszport — ostatnie ścieżki odpowiedzi\n"
            "· ghost hand … — naprawa (gdy workspace)\n"
            "· napraw … — to samo\n"
            "Wszystko działa bez chmury."
        )
        self.popup("Skróty", text)

    def _smart_suggestions(self):
        """Time-aware suggestions (premium free)."""
        hour = time.localtime().tm_hour
        if 5 <= hour < 11:
            return ("Dzień dobry", "Co mam dziś zrobić?", "Pogoda w Gdańsku", "nexus diag")
        if 11 <= hour < 17:
            return ("Podsumuj dzień", "Szybka notatka", "limity", "paszport")
        if 17 <= hour < 22:
            return ("Co dziś zrobiłem?", "Plan na jutro", "self-test", "ghost hand")
        return ("Dobranoc", "Cicha diagnostyka", "limity", "paszport")

    def export_active_conversation(self):
        """Premium free: export current chat to a local text file."""
        if not self.active or not self.active.get("messages"):
            self.popup("Eksport", "Brak wiadomości do eksportu.")
            return
        lines = ["NEXUS — eksport rozmowy", ""]
        for msg in self.active.get("messages") or []:
            role = "Ty" if msg.get("role") == "user" else "NEXUS"
            lines.append("{}: {}".format(role, (msg.get("content") or "").strip()))
            lines.append("")
        text = "\n".join(lines)
        path = APP_DIR / "nexus_export_{}.txt".format(int(time.time()))
        try:
            path.write_text(text, encoding="utf-8")
            Clipboard.copy(text)
            self.popup("Eksport", "Zapisano i skopiowano:\n{}".format(path.name))
        except Exception as exc:
            self.popup("Eksport", "Nie udało się: {}".format(exc))

    def _record_moment(self, kind, detail):
        """Premium free: local moments journal (no cloud)."""
        if not self.settings.get("moments_enabled", True):
            return
        try:
            moments = load_json(APP_DIR / "moments.json", [])
            if not isinstance(moments, list):
                moments = []
            moments.insert(0, {
                "ts": int(time.time()),
                "kind": kind,
                "detail": str(detail)[:200],
            })
            moments = moments[:50]
            (APP_DIR / "moments.json").write_text(
                json.dumps(moments, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def open_settings(self):
        print("NEXUS_SCREEN_SETTINGS", flush=True)
        self._normalize_settings()
        ids = self.settings_screen.ids
        ids.assistant_name.text = str(self.settings.get("assistant_name", "NEXUS"))
        ids.personality.text = str(
            self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        )
        ids.custom_instructions.text = str(self.settings.get("custom_instructions", ""))
        ids.api_url.text = str(self.settings.get("api_url", DEFAULT_SETTINGS["api_url"]))
        ids.api_key.text = str(self.settings.get("api_key", ""))
        ids.api_key.password = True
        ids.toggle_key_btn.text = "Pokaż"
        ids.local_brain_enabled.text = self._bool_spinner(
            self.settings.get("local_brain_enabled", True)
        )
        ids.quota_guard_level.text = str(
            self.settings.get("quota_guard_level", "Normalny")
        )
        ids.passport_enabled.text = self._bool_spinner(
            self.settings.get("passport_enabled", True)
        )
        ids.auto_diag_on_error.text = self._bool_spinner(
            self.settings.get("auto_diag_on_error", True)
        )
        ids.focus_mode.text = self._bool_spinner(
            self.settings.get("focus_mode", False)
        )
        ids.moments_enabled.text = self._bool_spinner(
            self.settings.get("moments_enabled", True)
        )
        ids.build_info.text = (
            "NEXUS AI v{} · pakiet app.nexusai\n"
            "Local Instant Brain · pinezki · paszport · personalizacja motywów/mowy\n"
            "Preferencje AI zapisują się lokalnie (nie zmieniają sekretów serwera)."
        ).format(__version__)
        self.sm.current = "settings"
        # Persist composer draft when leaving chat for settings.
        self._save_draft(self.chat_screen.ids.message_input.text)

    def toggle_api_key_visibility(self):
        field = self.settings_screen.ids.api_key
        btn = self.settings_screen.ids.toggle_key_btn
        field.password = not field.password
        btn.text = "Pokaż" if field.password else "Ukryj"

    def reset_ai_defaults(self):
        """Restore typical AI knobs without wiping connection URL/key."""
        for key in (
            "personality",
            "custom_instructions",
            "language",
            "response_length",
            "creativity",
            "answer_quality",
            "streaming_enabled",
            "show_provenance",
            "show_suggestions",
            "context_messages",
            "memory_note",
            "quota_guard",
            "pinned_facts",
            "theme",
            "accent",
            "font_size",
            "speech_form",
            "speech_pace",
            "emoji_style",
        ):
            self.settings[key] = DEFAULT_SETTINGS[key]
        self.apply_theme(self.settings["theme"], self.settings["accent"], persist=False)
        self.bubble_font = _FONT_SIZES.get(self.settings["font_size"], "15sp")
        self.persist()
        self.open_personalize()
        self.settings_screen.connection_status = "Przywrócono domyślne preferencje AI."

    def save_settings(self, stay=False):
        sid = self.settings_screen.ids
        # Prefs may be unread if user never opened Personalize — fill from settings then.
        try:
            pid = self._prefs_ids()
            _ = pid.chat_font_size.text
        except Exception:
            self._fill_personalize_fields()
            pid = self._prefs_ids()
        name = sid.assistant_name.text.strip()[:32] or "NEXUS"
        url = sid.api_url.text.strip().rstrip("/")
        try:
            _validate_api_base(url)
        except ValueError as exc:
            self.popup("Niebezpieczny adres backendu", str(exc))
            return
        context = pid.context_messages.text.strip()
        if context not in ("8", "12", "16", "20"):
            context = "16"
        theme = canonicalize_theme(self.settings.get("theme", DEFAULT_THEME))
        if theme not in THEME_PRESETS:
            theme = DEFAULT_THEME
        accent = self.settings.get("accent", DEFAULT_ACCENT)
        if accent not in ACCENTS:
            accent = DEFAULT_ACCENT
        font_size = (
            pid.chat_font_size.text
            if pid.chat_font_size.text in _FONT_SIZES
            else "Normalny"
        )
        bubble_radius = (
            pid.bubble_radius.text
            if pid.bubble_radius.text in _BUBBLE_RADIUS
            else "Normalne"
        )
        ui_density = (
            pid.ui_density.text
            if pid.ui_density.text in _UI_DENSITY
            else "Komfortowa"
        )
        spray_style = (
            pid.spray_style.text
            if pid.spray_style.text in _SPRAY_STYLE
            else "Brak"
        )
        speech_form = (
            pid.speech_form.text if pid.speech_form.text in _SPEECH_FORM_HINTS else "Na Ty"
        )
        speech_pace = (
            pid.speech_pace.text if pid.speech_pace.text in _SPEECH_PACE_HINTS else "Naturalna"
        )
        emoji_style = (
            pid.emoji_style.text if pid.emoji_style.text in _EMOJI_HINTS else "Bez emoji"
        )
        self.settings.update({
            "assistant_name": name,
            "personality": sid.personality.text,
            "custom_instructions": sid.custom_instructions.text.strip()[:2000],
            "api_url": url,
            "api_key": sid.api_key.text.strip()[:256],
            "language": pid.language.text if pid.language.text in _LANGUAGE_HINTS else "Polski",
            "response_length": (
                pid.response_length.text
                if pid.response_length.text in _LENGTH_HINTS
                else "Normalna"
            ),
            "creativity": (
                pid.creativity.text if pid.creativity.text in _CREATIVITY_HINTS else "Zbalansowana"
            ),
            "answer_quality": (
                pid.answer_quality.text
                if pid.answer_quality.text in _QUALITY_API
                else "Dokładny"
            ),
            "context_messages": context,
            "streaming_enabled": self._spinner_bool(pid.streaming_enabled.text, True),
            "show_provenance": self._spinner_bool(pid.show_provenance.text, True),
            "show_suggestions": self._spinner_bool(pid.show_suggestions.text, True),
            "memory_note": pid.memory_note.text.strip()[:500]
            or DEFAULT_SETTINGS["memory_note"],
            "pinned_facts": pid.pinned_facts.text.strip()[:2000],
            "quota_guard": self._spinner_bool(pid.quota_guard.text, True),
            "theme": theme,
            "accent": accent,
            "font_size": font_size,
            "bubble_radius": bubble_radius,
            "ui_density": ui_density,
            "spray_style": spray_style,
            "speech_form": speech_form,
            "speech_pace": speech_pace,
            "emoji_style": emoji_style,
            "local_brain_enabled": self._spinner_bool(sid.local_brain_enabled.text, True),
            "quota_guard_level": (
                sid.quota_guard_level.text
                if sid.quota_guard_level.text in ("Wyłączony", "Delikatny", "Normalny", "Agresywny")
                else "Normalny"
            ),
            "passport_enabled": self._spinner_bool(sid.passport_enabled.text, True),
            "auto_diag_on_error": self._spinner_bool(sid.auto_diag_on_error.text, True),
            "focus_mode": self._spinner_bool(sid.focus_mode.text, False),
            "moments_enabled": self._spinner_bool(sid.moments_enabled.text, True),
        })
        self.apply_theme(theme, accent, persist=False)
        self.bubble_font = _FONT_SIZES[font_size]
        self.persist()
        try:
            PINNED_FACTS_FILE.write_text(
                json.dumps(self.settings.get("pinned_facts") or "", ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass
        self.chat_screen.ids.header_title.text = name
        self.chat_screen.status_text = "Ustawienia zapisane"
        if stay:
            self.settings_screen.connection_status = "Zapisano. Możesz teraz przetestować połączenie."
            threading.Thread(target=self._wake_backend, daemon=True).start()
            return
        self.open_chat()
        self.render_history()

    def test_connection(self):
        """Classic AI-app: verify server before chatting."""
        ids = self.settings_screen.ids
        url = ids.api_url.text.strip().rstrip("/")
        try:
            _validate_api_base(url)
        except ValueError as exc:
            self.settings_screen.connection_status = "Status: {}".format(exc)
            return
        self.settings_screen.connection_status = "Status: sprawdzam…"
        key = ids.api_key.text.strip()

        def _run():
            try:
                headers = _auth_headers_for_url(url, key)
            except ValueError as exc:
                self.settings_screen.connection_status = "Status: {}".format(exc)
                return
            try:
                response = requests.get(
                    url + "/health",
                    headers=headers,
                    timeout=HEALTH_WAKE_TIMEOUT_SECONDS,
                    allow_redirects=False,
                )
                models_line = "Modele AI: nie sprawdzono"
                if response.status_code >= 400:
                    text = "Status: HTTP {} — sprawdź URL / klucz".format(response.status_code)
                    link = "błąd {}".format(response.status_code)
                    models_line = "Modele AI: błąd HTTP {}".format(response.status_code)
                else:
                    payload = {}
                    try:
                        payload = response.json()
                    except Exception:
                        payload = {}
                    cooling = payload.get("providers_cooling", 0)
                    if isinstance(cooling, int):
                        self._last_cooling = cooling
                    local = payload.get("local_instant_brain")
                    models = payload.get("models") or []
                    models_count = payload.get("models_count", len(models) if isinstance(models, list) else 0)
                    models_ready = payload.get("models_ready", payload.get("models_configured"))
                    missing = payload.get("missing_key_envs") or []
                    text = (
                        "Status: OK · engine={} · local_brain={} · ghost_hand={} · cooling={} · modele={}/{}"
                    ).format(
                        payload.get("engine", "?"),
                        "tak" if local else "nie",
                        "tak" if payload.get("ghost_hand") else "nie",
                        cooling,
                        models_count if models_ready else 0,
                        models_count,
                    )
                    if isinstance(models, list) and models:
                        models_line = "Modele AI ({}): {}{}".format(
                            len(models),
                            ", ".join(str(m) for m in models),
                            " · gotowe" if models_ready else " · brak kluczy (Render secrets)",
                        )
                    elif payload.get("config_error"):
                        models_line = "Modele AI: błąd konfiguracji ({})".format(
                            payload.get("config_error")
                        )
                    else:
                        models_line = "Modele AI: brak NEXUS_FREE_MODELS na serwerze"
                    if missing and not models_ready:
                        models_line += " · brakuje: {}".format(", ".join(missing[:4]))
                    link = "online"
                    self._backend_awake = True
            except requests.RequestException as exc:
                text = "Status: brak odpowiedzi ({})".format(type(exc).__name__)
                link = "offline"
                models_line = "Modele AI: serwer nieosiągalny"
            Clock.schedule_once(
                lambda _dt, t=text, l=link, m=models_line: self._apply_test_connection(t, l, m),
                0,
            )

        threading.Thread(target=_run, daemon=True).start()

    def _apply_test_connection(self, status_text, link, models_line=None):
        self.settings_screen.connection_status = status_text
        self.chat_screen.link_text = link
        self.chat_screen.status_text = status_text
        if models_line is not None and hasattr(self.settings_screen, "ids"):
            try:
                self.settings_screen.ids.models_status.text = models_line
            except Exception:
                pass

    def regenerate_last(self):
        """Classic regenerate: drop last assistant turn and resend last user message."""
        if self.request_in_progress:
            self.chat_screen.status_text = "Poczekaj na bieżącą odpowiedź."
            return
        messages = self.active.setdefault("messages", [])
        if not messages:
            self.chat_screen.status_text = "Brak wiadomości do ponowienia."
            return
        while messages and messages[-1].get("role") == "assistant":
            messages.pop()
        if not messages or messages[-1].get("role") != "user":
            self.chat_screen.status_text = "Brak pytania użytkownika do ponowienia."
            self.persist()
            self.render_history()
            return
        last_user = (messages[-1].get("content") or "").strip()
        messages.pop()
        self.persist()
        self.render_history()
        if not last_user:
            return
        self.chat_screen.ids.message_input.text = last_user
        self.send_message()

    def copy_last_answer(self):
        messages = self.active.get("messages") or []
        for item in reversed(messages):
            if item.get("role") == "assistant" and (item.get("content") or "").strip():
                Clipboard.copy(item["content"].strip())
                self.chat_screen.status_text = "Skopiowano ostatnią odpowiedź"
                return
        # Fall back to visible stream bubble text
        if (self._stream_text or "").strip():
            Clipboard.copy(self._stream_text.strip())
            self.chat_screen.status_text = "Skopiowano odpowiedź"
            return
        self.chat_screen.status_text = "Brak odpowiedzi do skopiowania"

    def edit_last_user(self):
        """Put last user message back into the composer; drop that turn."""
        if self.request_in_progress:
            self.chat_screen.status_text = "Poczekaj na bieżącą odpowiedź."
            return
        messages = self.active.setdefault("messages", [])
        while messages and messages[-1].get("role") == "assistant":
            messages.pop()
        if not messages or messages[-1].get("role") != "user":
            self.chat_screen.status_text = "Brak wiadomości do edycji."
            return
        last_user = (messages[-1].get("content") or "").strip()
        messages.pop()
        self.persist()
        self.render_history()
        self.chat_screen.ids.message_input.text = last_user
        self.chat_screen.ids.message_input.focus = True
        self.chat_screen.status_text = "Edytujesz ostatnie pytanie — wyślij ponownie"

    def confirm_delete_all_conversations(self):
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(
            Label(text="Usunąć WSZYSTKIE rozmowy z urządzenia?", color=C_TEXT)
        )
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        yes = Button(text="Usuń wszystko", background_normal="", background_color=C_ACCENT, color=C_TEXT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL_HI, color=C_TEXT)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        popup = self._noir_popup("Potwierdź", content, size_hint=(0.88, 0.32))
        yes.bind(on_release=lambda *_: self._delete_all_conversations(popup))
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _delete_all_conversations(self, popup):
        self.conversations = []
        self.active = self._create_conversation(title="Nowa rozmowa", persist=False)
        self.conversations.insert(0, self.active)
        self.settings["active_conversation_id"] = self.active["id"]
        self.persist()
        popup.dismiss()
        self.open_chat()
        self.render_history()
        self.chat_screen.status_text = "Wyczyszczono historię"

    def _show_help(self):
        text = (
            "Skróty i ułatwienia:\n"
            "· /diag — raport diagnostyczny\n"
            "· /notatka <tekst> — szybka notatka\n"
            "· /notatki — dzisiejsze notatki\n"
            "· /paszport — ostatnie ścieżki\n"
            "· /limity — status quoty\n"
            "· /ghost <opis> — Ghost Hand\n"
            "· /szablon — lista szablonów\n"
            "· /help — ta lista\n"
            "Długie naciśnięcie wiadomości: kopiuj / pineżka / notatka."
        )
        self.add_bubble(message if 'message' in dir() else "help", "user")
        self.add_bubble(text, "assistant")
        self.chat_screen.status_text = "Pomoc"

    def _handle_slash(self, message):
        parts = message.strip().split(None, 1)
        cmd = parts[0].lower().lstrip("/")
        arg = parts[1] if len(parts) > 1 else ""
        if cmd in ("diag", "self-test", "selftest"):
            self.chat_screen.ids.message_input.text = "nexus diag"
            self.send_message()
            return
        if cmd in ("notatka", "note"):
            if arg.strip():
                self._save_quick_note(arg.strip())
                self.add_bubble("Notatka zapisana: {}".format(arg.strip()[:80]), "assistant")
            else:
                self.quick_note()
            return
        if cmd in ("notatki", "notes"):
            self.show_today_notes()
            return
        if cmd in ("paszport", "passport"):
            self.add_bubble(self.last_passport_text(), "assistant")
            return
        if cmd in ("limity", "limits"):
            self.chat_screen.ids.message_input.text = "limity"
            self.send_message()
            return
        if cmd in ("ghost", "napraw"):
            self.chat_screen.ids.message_input.text = "ghost hand " + arg
            self.send_message()
            return
        if cmd in ("szablon", "template", "szablony"):
            self._show_templates()
            return
        self.add_bubble("Nieznana komenda. Wpisz /help", "assistant")

    def _show_templates(self):
        templates = [
            "Podsumuj to krótko",
            "Wyjaśnij jak dla początkującego",
            "Daj 3 konkretne kroki",
            "Przetłumacz na angielski",
            "Sprawdź logikę tego",
        ]
        text = "Szablony (wpisz numer lub tekst):\n" + "\n".join(
            "{}. {}".format(i + 1, t) for i, t in enumerate(templates)
        )
        self.add_bubble(text, "assistant")
        self._templates = templates

    def send_message(self):
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        if not message:
            return
        if self.request_in_progress:
            self.chat_screen.status_text = "Poczekaj na bieżącą odpowiedź NEXUS."
            return
        if len(message) > 4000:
            self.popup("Wiadomość za długa", "Maksymalna długość wiadomości to 4000 znaków.")
            return

        # Unique local commands that no cloud chat UI ships.
        lower = message.lower().strip()
        if lower in ("notatki", "moje notatki", "today notes"):
            self.show_today_notes()
            return
        if lower in ("help", "pomoc", "/help", "/pomoc"):
            self._show_help()
            return
        if lower.isdigit() and hasattr(self, "_templates") and self._templates:
            idx = int(lower) - 1
            if 0 <= idx < len(self._templates):
                self.chat_screen.ids.message_input.text = self._templates[idx]
                self.send_message()
                return
        if lower.startswith("/") and len(lower) > 1:
            self._handle_slash(message)
            return
        if lower.startswith("notatka ") or lower.startswith("zapisz "):
            text = message.split(" ", 1)[1] if " " in message else ""
            if text.strip():
                self._save_quick_note(text.strip())
                self.add_bubble("Notatka zapisana lokalnie.", "assistant")
                return
        if lower in ("paszport", "paszporty", "passport"):
            field.text = ""
            self._save_draft("")
            text = self.last_passport_text()
            self.add_bubble(message, "user")
            self.add_bubble(text, "assistant")
            self.active.setdefault("messages", []).extend(
                [
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": text, "provenance": "via local:passport"},
                ]
            )
            self.persist()
            self.chat_screen.status_text = "Paszport lokalny"
            return
        if lower.startswith("pinezka ") or lower.startswith("pin "):
            fact = message.split(" ", 1)[1].strip()
            field.text = ""
            self._save_draft("")
            if fact:
                existing = (self.settings.get("pinned_facts") or "").strip()
                merged = (existing + "\n" + fact).strip() if existing else fact
                self.settings["pinned_facts"] = merged[:2000]
                self.persist()
                reply = "Dodano pinezkę faktu (zostaje na telefonie):\n• {}".format(fact)
            else:
                reply = "Użycie: pinezka <fakt>"
            self.add_bubble(message, "user")
            self.add_bubble(reply, "assistant")
            self.active.setdefault("messages", []).extend(
                [
                    {"role": "user", "content": message},
                    {"role": "assistant", "content": reply, "provenance": "via local:pins"},
                ]
            )
            self.persist()
            return

        # Unique quota guard: warn before burning free API when cooling is hot.
        if (
            self.settings.get("quota_guard", True)
            and self._last_cooling > 0
            and not getattr(self, "_quota_guard_bypass", False)
        ):
            self._pending_guard_message = message
            self._confirm_quota_guard(self._last_cooling)
            return

        self._quota_guard_bypass = False
        self._dispatch_message(message)

    def _confirm_quota_guard(self, cooling):
        content = BoxLayout(orientation="vertical", padding=12, spacing=10)
        content.add_widget(
            Label(
                text=(
                    "Strażnik quoty: {} model(e) na cooldown.\n"
                    "To pytanie pójdzie w free API. Kontynuować?"
                ).format(cooling),
                color=C_TEXT,
            )
        )
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        yes = Button(text="Wyślij mimo to", background_normal="", background_color=C_ACCENT, color=C_TEXT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL_HI, color=C_TEXT)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        popup = self._noir_popup("Strażnik quoty", content, size_hint=(0.9, 0.34))

        def _go(*_a):
            popup.dismiss()
            self._quota_guard_bypass = True
            pending = getattr(self, "_pending_guard_message", "") or ""
            if pending:
                self.chat_screen.ids.message_input.text = pending
                self.send_message()

        yes.bind(on_release=_go)
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _dispatch_message(self, message):
        print("NEXUS_MESSAGE_DISPATCHED", flush=True)
        field = self.chat_screen.ids.message_input
        field.text = ""
        self._save_draft("")
        started = time.monotonic()
        self.active.setdefault("messages", []).append({"role": "user", "content": message})
        if self.active.get("title") in ("", "Nowa rozmowa"):
            self.active["title"] = message[:48]
        self.active["updated_at"] = int(time.time())
        self.add_bubble(message, "user")
        self.persist()

        # Unique: answer clock/math/diag on-device before any network / free quota.
        if self.settings.get("local_brain_enabled", True):
            local = try_local_answer(
                message,
                assistant_name=self.settings.get("assistant_name", "NEXUS"),
                app_version=__version__,
            )
        else:
            local = None
        if local is not None and (local.get("answer") or "").strip():
            answer = local["answer"].strip()
            # Enrich pure diag commands with on-device report for Ari.
            lower = message.lower().strip()
            if any(k in lower for k in ("diag", "self-test", "selftest", "sprawdź się", "sprawdz sie")):
                answer = answer + "\n\n" + self.collect_diagnostic_report()
                try:
                    Clipboard.copy(answer)
                    self.chat_screen.status_text = "Raport skopiowany do schowka (dla Ari)"
                except Exception:
                    pass
            provenance = "via local:instant · 0 quota"
            display = answer
            if self.settings.get("show_provenance", True):
                display = "{}\n\n· {}".format(answer, provenance)
            self.add_bubble(display, "assistant")
            self.active.setdefault("messages", []).append(
                {"role": "assistant", "content": answer, "provenance": provenance}
            )
            self.active["updated_at"] = int(time.time())
            self.persist()
            if self.settings.get("passport_enabled", True):
                self._record_passport(
                    path="local_instant",
                    provenance=provenance,
                    latency_ms=(time.monotonic() - started) * 1000,
                    message_preview=message,
                )
            self.chat_screen.status_text = "Local Instant Brain"
            self._record_moment("local_reply", message[:80])
            print("NEXUS_LOCAL_REPLY_COMPLETE", flush=True)
            self.chat_screen.ids.scroll.scroll_y = 0
            return

        # Ghost Hand: route repair requests to backend when available.
        lower_msg = message.lower()
        if "ghost hand" in lower_msg or lower_msg.startswith("napraw "):
            self._dispatch_ghost_hand(message)
            return

        self.request_in_progress = True
        self._cancel_event.clear()
        self._stream_response = None
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
        self._request_started_at = time.monotonic()
        self._set_cancel_enabled(True)
        self.chat_screen.status_text = "NEXUS myśli..."
        threading.Thread(target=self._request_reply, args=(message,), daemon=True).start()

    def _auth_headers(self):
        base = (self.settings.get("api_url") or "").rstrip("/")
        return _auth_headers_for_url(
            base, self.settings.get("api_key"), accept="text/event-stream"
        )

    def _context_limit(self):
        try:
            value = int(str(self.settings.get("context_messages", HISTORY_SEND_LIMIT)))
        except (TypeError, ValueError):
            value = HISTORY_SEND_LIMIT
        return max(4, min(value, 20))

    def _compose_instructions(self):
        """Fold typical AI preferences into custom_instructions (backend-compatible)."""
        parts = []
        custom = (self.settings.get("custom_instructions") or "").strip()
        if custom:
            parts.append(custom)
        language = self.settings.get("language", "Polski")
        parts.append(_LANGUAGE_HINTS.get(language, _LANGUAGE_HINTS["Polski"]))
        length = self.settings.get("response_length", "Normalna")
        parts.append(_LENGTH_HINTS.get(length, _LENGTH_HINTS["Normalna"]))
        creativity = self.settings.get("creativity", "Zbalansowana")
        parts.append(_CREATIVITY_HINTS.get(creativity, _CREATIVITY_HINTS["Zbalansowana"]))
        speech_form = self.settings.get("speech_form", "Na Ty")
        parts.append(_SPEECH_FORM_HINTS.get(speech_form, _SPEECH_FORM_HINTS["Na Ty"]))
        speech_pace = self.settings.get("speech_pace", "Naturalna")
        parts.append(_SPEECH_PACE_HINTS.get(speech_pace, _SPEECH_PACE_HINTS["Naturalna"]))
        emoji_style = self.settings.get("emoji_style", "Oszczędnie")
        parts.append(_EMOJI_HINTS.get(emoji_style, _EMOJI_HINTS["Oszczędnie"]))
        memory = (self.settings.get("memory_note") or "").strip()
        if memory:
            parts.append(memory)
        pins = (self.settings.get("pinned_facts") or "").strip()
        if pins:
            parts.append("Fakty przypięte przez użytkownika (traktuj jako prawdę użytkownika):\n" + pins)
        return "\n".join(parts)[:2000]

    def _chat_payload(self, message):
        history = (self.active.get("messages") or [])[-self._context_limit():]
        # Strip client-only provenance before sending to the API.
        # Drop the trailing copy of the current user turn — body.message carries it.
        clean_history = []
        for item in history:
            if not isinstance(item, dict):
                continue
            role = item.get("role")
            content = item.get("content")
            if role not in ("user", "assistant") or not isinstance(content, str):
                continue
            content = content.strip()
            if not content:
                continue
            clean_history.append({"role": role, "content": content[:4000]})
        if (
            clean_history
            and clean_history[-1].get("role") == "user"
            and clean_history[-1].get("content") == (message or "").strip()[:4000]
        ):
            clean_history = clean_history[:-1]
        quality_label = self.settings.get(
            "answer_quality", DEFAULT_SETTINGS["answer_quality"]
        )
        return {
            "message": message,
            "history": clean_history,
            "assistant_name": self.settings.get("assistant_name", "NEXUS"),
            "personality": self.settings.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": self._compose_instructions(),
            "quality": _QUALITY_API.get(quality_label, "precise"),
        }

    def _dispatch_ghost_hand(self, message):
        """Send a repair request to the Ghost Hand endpoint."""
        base = (self.settings.get("api_url") or "").rstrip("/")
        if not base:
            self._show_error("Brak adresu backendu. Ustaw HTTPS w Ustawieniach.")
            return
        self.chat_screen.status_text = "Ghost Hand..."

        def _worker():
            try:
                headers = self._auth_headers()
                # Prefer a server-issued session when available.
                session_id = getattr(self, "_ghost_session_id", None)
                if not session_id:
                    try:
                        sess = requests.post(
                            base + "/ghost/session",
                            headers=headers,
                            timeout=15,
                            allow_redirects=False,
                        )
                        if sess.status_code == 200:
                            session_id = (sess.json().get("session_id") or "")[:32]
                    except Exception:
                        pass
                if not session_id:
                    import uuid
                    session_id = uuid.uuid4().hex[:16]
                self._ghost_session_id = session_id

                payload = {
                    "message": message,
                    "session_id": session_id,
                    "logs": None,
                }
                response = requests.post(
                    base + "/ghost-hand",
                    json=payload,
                    headers=headers,
                    timeout=120,
                    allow_redirects=False,
                )
                if response.status_code >= 400:
                    detail = response.json().get("detail", response.text[:200])
                    Clock.schedule_once(
                        lambda _dt, d=detail: self._show_error("Ghost Hand: {}".format(d)), 0
                    )
                    return
                data = response.json()
                reply = data.get("reply") or data.get("message") or str(data)
                Clock.schedule_once(lambda _dt, r=reply: self._show_reply(r), 0)
            except Exception as exc:
                Clock.schedule_once(
                    lambda _dt, e=str(exc): self._show_error("Ghost Hand: {}".format(e)), 0
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _request_reply(self, message):
        base = (self.settings.get("api_url") or "").rstrip("/")
        if not base:
            error = "Brak adresu backendu. Ustaw HTTPS w Ustawieniach."
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
            return
        try:
            _validate_api_base(base)
        except ValueError as exc:
            Clock.schedule_once(lambda _dt, e=str(exc): self._show_error(e), 0)
            return
        if self._cancel_event.is_set():
            Clock.schedule_once(lambda _dt: self._show_error("Anulowano"), 0)
            return
        payload = self._chat_payload(message)
        headers = self._auth_headers()
        try:
            answer = None
            if self.settings.get("streaming_enabled", True):
                answer = self._request_stream(base, payload, headers)
            if self._cancel_event.is_set():
                Clock.schedule_once(lambda _dt: self._show_error("Anulowano"), 0)
                return
            if not answer:
                # Classic /chat when streaming off or endpoint missing.
                Clock.schedule_once(
                    lambda _dt: setattr(
                        self.chat_screen, "status_text", "Odpowiedź (bez streamu)..."
                    ),
                    0,
                )
                answer = self._request_blocking(base, payload, headers)
            if self._cancel_event.is_set():
                Clock.schedule_once(lambda _dt: self._show_error("Anulowano"), 0)
                return
            if not answer:
                raise ValueError("Serwer zwrócił pustą odpowiedź.")
            Clock.schedule_once(lambda _dt: self._show_reply(answer), 0)
        except requests.exceptions.ConnectionError:
            if "10.0.2.2" in base or "10.0.3.2" in base:
                error = (
                    "Brak połączenia z {}. "
                    "Adres emulatora Android nie działa na prawdziwym telefonie — "
                    "ustaw publiczny HTTPS backendu w Ustawieniach."
                ).format(base)
            elif "127.0.0.1" in base or "localhost" in base:
                error = (
                    "Brak połączenia z {}. "
                    "Lokalny host jest niedostępny z tego urządzenia — "
                    "ustaw osiągalny adres backendu (HTTPS) w Ustawieniach."
                ).format(base)
            else:
                error = (
                    "Brak połączenia z serwerem {}. "
                    "Sprawdź adres backendu, sieć oraz czy usługa jest uruchomiona."
                ).format(base)
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
        except requests.exceptions.Timeout:
            error = "Serwer nie odpowiedział na czas. Spróbuj ponownie."
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
        except (requests.RequestException, ValueError) as exc:
            if self._cancel_event.is_set():
                return
            error = "Nie udało się uzyskać odpowiedzi: {}".format(exc)
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)

    def _request_blocking(self, base, payload, headers):
        if self._cancel_event.is_set():
            return None
        plain_headers = dict(headers)
        plain_headers.pop("Accept", None)
        response = requests.post(
            base + "/chat",
            json=payload,
            headers=plain_headers,
            timeout=CHAT_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
        if self._cancel_event.is_set():
            return None
        response.raise_for_status()
        data = response.json()
        models = data.get("models_used") or []
        mode = data.get("mode") or ""
        if mode == "local_instant":
            self._last_provenance = "via local:instant · 0 quota"
        elif isinstance(models, list) and models:
            self._last_provenance = "via {}".format(", ".join(str(m) for m in models[:3]))
        return (data.get("reply") or "").strip()

    def _request_stream(self, base, payload, headers):
        """Prefer SSE /chat/stream; return None to fall back to classic /chat."""
        try:
            response = requests.post(
                base + "/chat/stream",
                json=payload,
                headers=headers,
                timeout=CHAT_TIMEOUT_SECONDS,
                stream=True,
                allow_redirects=False,
            )
        except requests.RequestException:
            return None
        if response.status_code in (404, 405):
            # This endpoint is unavailable; release the pooled connection before fallback.
            try:
                response.close()
            except Exception:
                pass
            return None
        if response.status_code >= 400:
            # raise_for_status() raises before the streaming finally block below.
            try:
                response.raise_for_status()
            finally:
                try:
                    response.close()
                except Exception:
                    pass

        self._stream_response = response
        Clock.schedule_once(lambda _dt: self._begin_stream_bubble(), 0)

        event_name = "message"
        data_lines = []
        final_reply = ""
        final_received = False
        assembled = []

        def handle_event(name, raw):
            nonlocal final_reply, final_received
            if not raw:
                return
            try:
                payload_obj = json.loads(raw)
            except ValueError:
                return
            if name == "status":
                phase = payload_obj.get("phase") or ""
                msg = payload_obj.get("message") or phase
                if phase == "winner":
                    models = payload_obj.get("models_used") or []
                    if isinstance(models, list) and models:
                        self._last_provenance = "via {}".format(
                            ", ".join(str(m) for m in models[:3])
                        )
                    else:
                        self._last_provenance = str(msg)[:80]
                Clock.schedule_once(
                    lambda _dt, text=str(msg)[:96]: setattr(
                        self.chat_screen, "status_text", text
                    ),
                    0,
                )
            elif name == "delta":
                chunk = payload_obj.get("text") or ""
                if chunk:
                    assembled.append(chunk)
                    Clock.schedule_once(
                        lambda _dt, c=chunk: self._append_stream_delta(c),
                        0,
                    )
            elif name == "final":
                final_received = True
                final_reply = (payload_obj.get("reply") or "").strip()
                models = payload_obj.get("models_used") or []
                mode = payload_obj.get("mode") or ""
                if isinstance(models, list) and models and not self._last_provenance:
                    self._last_provenance = "via {}".format(
                        ", ".join(str(m) for m in models[:3])
                    )
                if mode == "local_instant" and not self._last_provenance:
                    self._last_provenance = "via local:instant · 0 quota"
                if final_reply:
                    shown = final_reply
                    if self._last_provenance and self.settings.get("show_provenance", True):
                        shown = "{}\n\n· {}".format(final_reply, self._last_provenance)
                    Clock.schedule_once(
                        lambda _dt, t=shown: self._replace_stream_bubble(t),
                        0,
                    )
            elif name == "error":
                detail = payload_obj.get("detail") or "Błąd streamingu"
                raise ValueError(detail)

        try:
            # Small chunks so SSE deltas paint as they arrive (default 512 bursts).
            for raw_line in response.iter_lines(decode_unicode=True, chunk_size=1):
                if self._cancel_event.is_set():
                    return None
                if raw_line is None:
                    continue
                line = raw_line.strip("\r")
                if line == "":
                    handle_event(event_name, "\n".join(data_lines))
                    event_name = "message"
                    data_lines = []
                    continue
                if line.startswith("event:"):
                    event_name = line[6:].strip() or "message"
                elif line.startswith("data:"):
                    data_lines.append(line[5:].lstrip())
            if data_lines:
                handle_event(event_name, "\n".join(data_lines))
        finally:
            self._stream_response = None
            try:
                response.close()
            except Exception:
                pass

        # A streamed delta is only a preview. The explicit final event is the
        # server's completion signal; EOF without it must never be saved as success.
        if not final_received:
            raise ValueError(
                "Strumień zakończył się przed otrzymaniem zdarzenia final. "
                "Odpowiedź mogła być niekompletna."
            )
        if not final_reply:
            raise ValueError("Serwer zakończył strumień bez treści odpowiedzi.")
        return final_reply

    def _show_reply(self, answer):
        # Cancel wins the race: do not append a second assistant turn.
        if self._cancel_event.is_set():
            self.request_in_progress = False
            self._set_cancel_enabled(False)
            return
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        display = answer
        if (
            self.settings.get("show_provenance", True)
            and self._last_provenance
            and self._last_provenance not in answer
        ):
            display = "{}\n\n· {}".format(answer, self._last_provenance)
        # If we already streamed into a bubble, don't duplicate it.
        if self._stream_bubble is not None:
            self._replace_stream_bubble(display)
        else:
            self.add_bubble(display, "assistant")
        self.active.setdefault("messages", []).append(
            {
                "role": "assistant",
                "content": answer,
                "provenance": self._last_provenance or "",
            }
        )
        self.active["updated_at"] = int(time.time())
        self.persist()
        latency = 0
        if self._request_started_at:
            latency = (time.monotonic() - self._request_started_at) * 1000
        self._record_passport(
            path="hedged" if "local" not in (self._last_provenance or "") else "local_server",
            provenance=self._last_provenance or "",
            latency_ms=latency,
            message_preview=answer[:80],
        )
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
        self._request_started_at = 0.0
        self.chat_screen.status_text = "Gotowy"
        print("NEXUS_REMOTE_REPLY_COMPLETE chars={} test_token={}".format(
            len(answer), "NEXUS_EMULATOR_REPLY_OK" in answer
        ), flush=True)
        self.chat_screen.ids.scroll.scroll_y = 0

    def _show_error(self, message):
        # Cancel already set status to "Anulowano" — don't overwrite with a late error.
        if self._cancel_event.is_set():
            self.request_in_progress = False
            self._set_cancel_enabled(False)
            self._stream_bubble = None
            self._stream_text = ""
            self._last_provenance = ""
            return
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        if self._stream_bubble is not None and not (self._stream_text or "").strip():
            try:
                self.chat_screen.ids.messages.remove_widget(self._stream_bubble)
            except Exception:
                pass
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
        lower = str(message).lower()
        if "429" in lower or "rate" in lower or "limit" in lower:
            message = (
                "{}\nNapisz „limity” (Local Brain) albo poczekaj ~60s na cooldown."
            ).format(message)
        elif "połączen" in lower or "connection" in lower or "timeout" in lower or "serwer" in lower:
            message = (
                "{}\nNapisz „nexus diag” — raport zostanie skopiowany do schowka dla Ari."
            ).format(message)
        if self.settings.get("auto_diag_on_error", True) and ("połączen" in lower or "timeout" in lower or "serwer" in lower):
            try:
                report = self.collect_diagnostic_report()
                Clipboard.copy(report)
                message += "\n(Raport diagnostyczny skopiowany automatycznie.)"
            except Exception:
                pass
        self.chat_screen.status_text = message

    def confirm_clear_history(self):
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(Label(text="Wyczyścić aktywną rozmowę?", color=C_TEXT))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        yes = Button(text="Wyczyść", background_normal="", background_color=C_ACCENT, color=C_TEXT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL_HI, color=C_TEXT)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        popup = self._noir_popup("Potwierdź", content, size_hint=(0.85, 0.3))
        yes.bind(on_release=lambda *_: self._clear_history(popup))
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _clear_history(self, popup):
        self.active["messages"] = []
        self.active["updated_at"] = int(time.time())
        self.persist()
        self.render_history()
        popup.dismiss()
        self.chat_screen.status_text = "Rozmowa wyczyszczona"

    def popup(self, title, message):
        self._noir_popup(title, Label(text=message, color=C_TEXT, halign="left", valign="middle")).open()

    def _noir_popup(self, title, content, size_hint=(0.88, 0.34)):
        popup = Popup(
            title=title,
            title_color=C_TEXT,
            title_size="16sp",
            separator_color=C_LINE,
            background="",
            background_color=C_PANEL,
            content=content,
            size_hint=size_hint,
            auto_dismiss=True,
        )
        return popup


def _write_crash_log(detail):
    try:
        CRASH_LOG_FILE.write_text(detail or "", encoding="utf-8")
    except Exception:
        pass


def main():
    try:
        NexusApp().run()
    except Exception:
        detail = traceback.format_exc()
        _write_crash_log(detail)
        sys.stderr.write(detail)
        raise


if __name__ == "__main__":
    main()