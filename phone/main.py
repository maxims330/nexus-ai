__version__ = "0.4.3"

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
    from notes_store import NotesStore
except ImportError:  # pragma: no cover
    from phone.notes_store import NotesStore

try:
    from client_commands import try_client_command
except ImportError:  # pragma: no cover
    from phone.client_commands import try_client_command

try:
    from android_intents import share_text
except ImportError:  # pragma: no cover
    from phone.android_intents import share_text

try:
    from appearance import (
        ACCENTS,
        DEFAULT_ACCENT,
        DEFAULT_THEME,
        NOIR_PRESETS,
        canonicalize_theme,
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
        on_accent_color,
        with_accent,
    )

try:
    from text_format import format_chat_text
except Exception:  # pragma: no cover - regex/import failure must not brick APK
    def format_chat_text(text):
        return text or ""

try:
    from safe_json import atomic_write_json, atomic_write_text, load_json_file
except ImportError:  # pragma: no cover - repo layout vs APK flat layout
    from phone.safe_json import atomic_write_json, atomic_write_text, load_json_file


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
NOTES_FILE = APP_DIR / "notes_todos.json"
# Emulator smoke only: CI creates smoke_flag via `adb run-as` in app-private
# storage, then drops one line into smoke_inbox.txt. Never armed in normal use.
SMOKE_FLAG_FILE = APP_DIR / "smoke_flag"
SMOKE_INBOX_FILE = APP_DIR / "smoke_inbox.txt"

# Render Free cold start (~60s) + hedged free models + one soft retry budget.
CHAT_TIMEOUT_SECONDS = 210
HISTORY_SEND_LIMIT = 16
HEALTH_WAKE_TIMEOUT_SECONDS = 8

_PRODUCTION_API_URL = "https://nexus-ai-backend-042.onrender.com"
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
    "show_provenance": False,
    "show_suggestions": True,
    "context_messages": "16",
    "memory_note": "Pamiętaj kontekst tej rozmowy; nie wymyślaj faktów spoza historii.",
    "quota_guard": True,
    "pinned_facts": "",
    # Personalizacja wyglądu i mowy (tylko lokalnie na telefonie).
    "theme": DEFAULT_THEME,
    "accent": DEFAULT_ACCENT,
    "font_size": "Normalny",
    "speech_form": "Na Ty",
    "speech_pace": "Naturalna",
    # Inter has no emoji glyphs on APK — default off so replies don't render as boxes.
    "emoji_style": "Bez emoji",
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
    "Normalny": "15sp",
    "Duży": "18sp",
}

# Named color themes — applied live via App ListProperty bindings in KV.
# Full catalog lives in appearance.NOIR_PRESETS (Personalizacja → Wygląd).
THEME_PRESETS = dict(NOIR_PRESETS)
THEME_NAMES = tuple(THEME_PRESETS.keys())

SUGGESTION_PROMPTS = (
    "Kim jesteś?",
    "Co umiesz lokalnie?",
    "Pogoda w Warszawie",
)

QUICK_CHIPS = (
    ("Pogoda", "pogoda w Warszawie"),
    ("Kursy walut", "ile to 100 euro"),
    ("Notatka", "zanotuj "),
    ("Minutnik", "minutnik 10 minut"),
    ("Precyzyjnie", None),  # toggles quality=precise for next send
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

# Quiet header actions — same hit targets as before, no filled panels.
<HeaderGhost@Button>:
    background_normal: ""
    background_down: ""
    background_disabled_normal: ""
    background_color: 0, 0, 0, 0
    color: app.c_muted
    font_size: "12sp"
    size_hint_y: None
    height: dp(42)
    canvas.before:
        Color:
            rgba: (app.c_line[0], app.c_line[1], app.c_line[2], 0.55) if self.state == "down" else (0, 0, 0, 0)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]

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
    height: dp(22)
    bold: True
    color: app.c_muted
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

# Soft grouped block for settings — panel + violet accent rail.
<SettingsCard@BoxLayout>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(18), dp(16)
    spacing: dp(10)
    canvas.before:
        Color:
            rgba: app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]
        Color:
            rgba: app.c_accent
        RoundedRectangle:
            pos: self.x + dp(6), self.y + dp(14)
            size: dp(3), max(self.height - dp(28), dp(12))
            radius: [dp(2)]

<ChatBubble>:
    # Full-width conversation text with a quiet role accent — not a card.
    size_hint_y: None
    size_hint_x: 1
    markup: True
    height: max(self.texture_size[1] + dp(14), dp(34))
    text_size: self.width - dp(18), None
    padding: dp(14), dp(8)
    halign: "left"
    valign: "middle"
    color: app.c_text
    font_size: app.bubble_font
    canvas.before:
        Color:
            rgba: app.c_accent if self.role == "user" else app.c_line
        RoundedRectangle:
            pos: self.x, self.y + dp(6)
            size: dp(3), max(self.height - dp(12), dp(10))
            radius: [dp(2)]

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
            pos: self.x, self.y + self.height * 0.28
            size: self.width, self.height * 0.72
        Color:
            rgba: app.c_accent_dim
        Ellipse:
            pos: self.center_x - dp(160), self.center_y - dp(40)
            size: dp(320), dp(320)
        Color:
            rgba: app.c_accent
        Rectangle:
            pos: self.x, self.top - dp(4)
            size: self.width, dp(4)
    BoxLayout:
        orientation: "vertical"
        padding: dp(32)
        spacing: dp(12)
        Widget:
            size_hint_y: 0.18
        NexusMark:
            id: mark
            size_hint: None, None
            size: dp(132), dp(132)
            pos_hint: {"center_x": 0.5}
            opacity: 0
        Label:
            id: brand
            text: "NEXUS"
            font_size: "52sp"
            bold: True
            color: app.c_text
            size_hint_y: None
            height: dp(60)
            opacity: 0
        Label:
            id: tagline
            text: "Lokalny mózg · czat · narzędzia"
            color: app.c_muted
            font_size: "16sp"
            size_hint_y: None
            height: dp(28)
            opacity: 0
        Label:
            id: splash_status
            text: "Startuję NEXUS…"
            color: app.c_accent
            font_size: "13sp"
            bold: True
            size_hint_y: None
            height: dp(24)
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
    link_text: "sprawdzanie…"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(16), dp(12), dp(16), dp(14)
        spacing: dp(6)

        # Brand + four quiet header actions. Widths stay fixed for emulator smoke.
        BoxLayout:
            size_hint_y: None
            height: dp(54)
            spacing: dp(8)
            BoxLayout:
                orientation: "vertical"
                spacing: dp(0)
                Label:
                    id: header_title
                    text: "NEXUS"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    text_size: self.size
                    valign: "bottom"
                    font_size: "24sp"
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
            HeaderGhost:
                text: "+"
                font_size: "22sp"
                color: app.c_text
                size_hint_x: None
                width: dp(42)
                height: dp(42)
                on_release: app.new_conversation()
            HeaderGhost:
                text: "Historia"
                font_size: "11sp"
                size_hint_x: None
                width: dp(66)
                height: dp(42)
                on_release: app.open_history()
            HeaderGhost:
                text: "Notatki"
                font_size: "11sp"
                size_hint_x: None
                width: dp(66)
                height: dp(42)
                on_release: app.open_notes()
            HeaderGhost:
                text: "Menu"
                font_size: "11sp"
                size_hint_x: None
                width: dp(52)
                height: dp(42)
                on_release: app.open_settings()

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
                spacing: dp(16)
                padding: dp(2), dp(16), dp(2), dp(20)

        # Hidden when idle — only appears while thinking / after an action.
        Label:
            id: status_label
            text: root.status_text
            font_name: app.mono_font
            size_hint_y: None
            height: dp(0)
            opacity: 0
            color: app.c_muted
            font_size: "10sp"
            halign: "left"
            text_size: self.size
            shorten: True
            shorten_from: "right"

        # Compact tool strip — one row, no dense clutter.
        ScrollView:
            id: quick_chips
            size_hint_y: None
            height: dp(40)
            opacity: 1
            do_scroll_x: True
            do_scroll_y: False
            bar_width: 0
            scroll_type: ["content"]
            BoxLayout:
                id: quick_chip_row
                orientation: "horizontal"
                size_hint: None, None
                height: dp(36)
                width: self.minimum_width
                spacing: dp(8)
                padding: dp(2), 0

        BoxLayout:
            size_hint_y: None
            height: dp(56)
            spacing: dp(6)
            padding: dp(6), dp(5)
            canvas.before:
                Color:
                    rgba: app.c_line
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(20)]
                Color:
                    rgba: app.c_panel_hi
                RoundedRectangle:
                    pos: self.x + dp(1), self.y + dp(1)
                    size: self.width - dp(2), self.height - dp(2)
                    radius: [dp(19)]
            TextInput:
                id: message_input
                hint_text: "Napisz wiadomość…"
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
            HeaderGhost:
                id: cancel_btn
                text: "Stop"
                size_hint_x: None
                width: 0
                height: dp(42)
                font_size: "11sp"
                color: app.c_muted
                disabled: True
                opacity: 0.0
                on_release: app.cancel_generation()
            AccentButton:
                text: "Wyślij"
                size_hint_x: None
                width: dp(78)
                height: dp(42)
                font_size: "13sp"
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
        padding: dp(16), dp(12)
        spacing: dp(12)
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

<NotesScreen>:
    name: "notes"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(16), dp(12)
        spacing: dp(12)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "Notatki"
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
        Label:
            text: "Zapis lokalny. Napisz w czacie: zanotuj …"
            size_hint_y: None
            height: dp(28)
            color: app.c_muted
            font_size: "12sp"
            halign: "left"
            text_size: self.size
        ScrollView:
            bar_width: dp(2)
            bar_color: app.c_accent_dim
            Label:
                id: notes_body
                text: ""
                color: app.c_text
                font_size: "14sp"
                halign: "left"
                valign: "top"
                size_hint_y: None
                text_size: self.width, None
                height: self.texture_size[1]
                padding: dp(4), dp(8)

<SettingsScreen>:
    name: "settings"
    connection_status: "Status: nie sprawdzono"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(16), dp(12)
        spacing: dp(12)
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
                spacing: dp(14)
                padding: dp(0), dp(10), dp(0), dp(18)

                SettingsCard:
                    SectionLabel:
                        text: "POŁĄCZENIE"
                    FieldLabel:
                        text: "Adres serwera"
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
                        text: "Klucz dostępu (opcjonalnie)"
                    BoxLayout:
                        size_hint_y: None
                        height: dp(44)
                        spacing: dp(8)
                        TextInput:
                            id: api_key
                            multiline: False
                            password: True
                            foreground_color: app.c_text
                            background_color: app.c_panel_hi
                            padding: dp(12), dp(12)
                            font_size: "14sp"
                            hint_text: "Puste = serwer otwarty"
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
                        height: dp(28)
                        color: app.c_muted
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.size
                        valign: "middle"
                        shorten: True
                        shorten_from: "right"
                    Label:
                        id: models_status
                        text: "Modele AI: nie sprawdzono"
                        size_hint_y: None
                        height: dp(44)
                        color: app.c_muted
                        font_size: "11sp"
                        halign: "left"
                        text_size: self.size
                        valign: "top"
                        shorten: True
                        shorten_from: "right"
                    BoxLayout:
                        size_hint_y: None
                        height: dp(44)
                        spacing: dp(8)
                        GhostButton:
                            text: "Testuj"
                            height: dp(44)
                            on_release: app.test_connection()
                        GhostButton:
                            text: "Zapisz połączenie"
                            height: dp(44)
                            on_release: app.save_settings(stay=True)
                    Label:
                        text: "Klucze modeli zostają na serwerze — nigdy w APK."
                        size_hint_y: None
                        height: dp(28)
                        color: app.c_muted
                        font_size: "11sp"
                        halign: "left"
                        text_size: self.size

                SettingsCard:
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
                        padding: dp(12), dp(10)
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
                        text: "Własne instrukcje"
                    TextInput:
                        id: custom_instructions
                        size_hint_y: None
                        height: dp(96)
                        foreground_color: app.c_text
                        background_color: app.c_panel_hi
                        padding: dp(12), dp(10)
                        hint_text: "Np. unikaj lania wody, używaj list…"

                SettingsCard:
                    SectionLabel:
                        text: "PERSONALIZACJA"
                    Label:
                        text: "Motyw, czcionka, mowa i model — tu zmieniasz wygląd czatu."
                        size_hint_y: None
                        height: dp(36)
                        color: app.c_muted
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.size
                    AccentButton:
                        text: "Otwórz personalizację"
                        height: dp(46)
                        on_release: app.open_personalize()

                SettingsCard:
                    SectionLabel:
                        text: "ROZMOWY"
                    GhostButton:
                        text: "Wyczyść aktywną rozmowę"
                        color: app.c_muted
                        height: dp(44)
                        on_release: app.confirm_clear_history()
                    GhostButton:
                        text: "Usuń wszystkie rozmowy"
                        color: app.c_muted
                        height: dp(44)
                        on_release: app.confirm_delete_all_conversations()

                SettingsCard:
                    SectionLabel:
                        text: "O APLIKACJI"
                    Label:
                        id: build_info
                        text: ""
                        size_hint_y: None
                        height: dp(64)
                        color: app.c_muted
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.size
                        valign: "top"

                BoxLayout:
                    size_hint_y: None
                    height: dp(48)
                    spacing: dp(10)
                    AccentButton:
                        text: "Zapisz"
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
        padding: dp(16), dp(12)
        spacing: dp(10)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            Label:
                text: "Personalizacja"
                bold: True
                color: app.c_text
                font_size: "22sp"
                halign: "left"
                valign: "middle"
                text_size: self.size
            GhostButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(80)
                on_release: app.open_settings()
        BoxLayout:
            orientation: "vertical"
            size_hint_y: None
            height: dp(96)
            padding: dp(14), dp(10)
            spacing: dp(4)
            canvas.before:
                Color:
                    rgba: app.c_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(18)]
            Label:
                text: "Podgląd"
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
                height: dp(28)
            ChatBubble:
                text: "Local Instant Brain — od razu, bez quota."
                role: "assistant"
                size_hint_y: None
                height: dp(28)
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
                    ScrollView:
                        size_hint_y: None
                        height: dp(48)
                        do_scroll_y: False
                        bar_width: 0
                        BoxLayout:
                            id: accent_row
                            size_hint_x: None
                            width: self.minimum_width
                            height: dp(44)
                            spacing: dp(10)
                            padding: dp(4), dp(6)
                    FieldLabel:
                        text: "Rozmiar tekstu czatu"
                    Spinner:
                        id: chat_font_size
                        text: "Normalny"
                        values: ("Normalny", "Duży")
                        size_hint_y: None
                        height: dp(42)
                        background_normal: ""
                        background_color: app.c_panel_hi
                        color: app.c_text
                    Label:
                        text: "Motyw i akcent zmieniają się od razu."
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
                        text: "Emoji w odpowiedziach (lepiej: Bez emoji)"
                        height: dp(34)
                        text_size: self.width, None
                        valign: "middle"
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
            self._glow = Color(*theme["mark"])
            self._glow.a = 0.28
            self._halo = Ellipse(pos=self.pos, size=self.size)
            self._color = Color(*theme["mark"])
            self._outer = Ellipse(pos=self.pos, size=self.size)
            Color(0.04, 0.03, 0.07, 1)
            self._inner = Ellipse(pos=self.pos, size=self.size)
            self._ring_color = Color(*theme["mark"])
            self._ring = Line(circle=(0, 0, 1), width=2.4)
            self._letter_color = Color(*theme["mark_core"])
            self._n_left = Line(points=[], width=2.8, cap="round", joint="round")
            self._n_diag = Line(points=[], width=2.8, cap="round", joint="round")
            self._n_right = Line(points=[], width=2.8, cap="round", joint="round")
        self.bind(pos=self._sync, size=self._sync, pulse=self._sync)

    def apply_theme_colors(self, mark, mark_core):
        self._color.rgba = mark
        glow = list(mark)
        if len(glow) >= 4:
            glow[3] = 0.28
        self._glow.rgba = glow
        self._ring_color.rgba = mark
        self._letter_color.rgba = mark_core

    def _sync(self, *_args):
        w, h = self.size
        scale = self.pulse
        ow, oh = w * scale, h * scale
        ox = self.x + (w - ow) / 2
        oy = self.y + (h - oh) / 2
        self._halo.pos = (ox - ow * 0.12, oy - oh * 0.12)
        self._halo.size = (ow * 1.24, oh * 1.24)
        self._outer.pos = (ox, oy)
        self._outer.size = (ow, oh)
        inset = min(ow, oh) * 0.16
        self._inner.pos = (ox + inset, oy + inset)
        self._inner.size = (ow - 2 * inset, oh - 2 * inset)
        radius = min(ow, oh) * 0.42
        self._ring.circle = (self.center_x, self.center_y, radius)
        # Stylized N inside the ring.
        pad = min(ow, oh) * 0.30
        left = self.center_x - pad * 0.55
        right = self.center_x + pad * 0.55
        top = self.center_y + pad * 0.72
        bottom = self.center_y - pad * 0.72
        self._n_left.points = [left, bottom, left, top]
        self._n_diag.points = [left, top, right, bottom]
        self._n_right.points = [right, bottom, right, top]


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("Gotowy")
    link_text = StringProperty("sprawdzanie…")

    def on_status_text(self, *_args):
        idle = (self.status_text or "").strip().lower() in ("gotowy", "")
        try:
            label = self.ids.status_label
        except Exception:
            return
        label.opacity = 0.0 if idle else 1.0
        label.height = 0 if idle else dp(18)


class SettingsScreen(Screen):
    connection_status = StringProperty("Status: nie sprawdzono")


class PersonalizeScreen(Screen):
    pass


class HistoryScreen(Screen):
    pass


class NotesScreen(Screen):
    pass


def load_json(path, default):
    """Load JSON; ignores load errors (prefer load_json_file when wipe risk matters)."""
    data, _error = load_json_file(path, default)
    return data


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
        # Smoke inbox is inert unless CI armed smoke_flag in app-private storage.
        Clock.schedule_interval(self._poll_smoke_inbox, 0.5)

    def _poll_smoke_inbox(self, _dt):
        """CI-only: if smoke_flag + smoke_inbox exist (app-private), send via real path."""
        try:
            if not SMOKE_FLAG_FILE.is_file():
                return
            if not SMOKE_INBOX_FILE.is_file():
                return
            message = SMOKE_INBOX_FILE.read_text(encoding="utf-8").strip()
            try:
                SMOKE_INBOX_FILE.unlink()
            except Exception:
                pass
        except Exception:
            return
        if not message or self.request_in_progress:
            return
        # Same path as tapping Wyślij: fill composer then send_message().
        print("NEXUS_SMOKE_INBOX", message[:80], flush=True)
        try:
            self.chat_screen.ids.message_input.text = message
        except Exception:
            return
        self.send_message()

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
        self.settings, self._settings_load_error = load_json_file(
            SETTINGS_FILE, DEFAULT_SETTINGS
        )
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
        self.conversations, self._conversations_load_error = load_json_file(
            CONVERSATIONS_FILE, []
        )
        if not isinstance(self.conversations, list):
            self.conversations = []
            self._conversations_load_error = (
                self._conversations_load_error
                or "Nieprawidłowy format historii rozmów."
            )
        else:
            cleaned = [c for c in self.conversations if isinstance(c, dict)]
            if len(cleaned) != len(self.conversations):
                self.conversations = cleaned
                self._conversations_load_error = (
                    self._conversations_load_error
                    or "Historia rozmów zawierała uszkodzone wpisy."
                )
        self.request_in_progress = False
        self._cancel_event = threading.Event()
        self._request_generation = 0
        self._stream_response = None
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
        self._backend_awake = False
        self._last_cooling = 0
        self._request_started_at = 0.0
        self._passports, self._passports_load_error = load_json_file(
            PASSPORTS_FILE, []
        )
        if not isinstance(self._passports, list):
            self._passports = []
            self._passports_load_error = (
                self._passports_load_error or "Nieprawidłowy format paszportów."
            )
        else:
            cleaned_passports = [p for p in self._passports if isinstance(p, dict)]
            if len(cleaned_passports) != len(self._passports):
                self._passports = cleaned_passports
                self._passports_load_error = (
                    self._passports_load_error
                    or "Paszporty zawierały uszkodzone wpisy."
                )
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
        self.notes_store = NotesStore(NOTES_FILE)
        self._precise_next = False
        self._capabilities = None
        # KV binds colors via app.* ListProperties (live theme switching).
        Builder.load_string(KV)
        self.sm = ScreenManager(transition=FadeTransition(duration=0.25))
        self.splash = SplashScreen()
        self.chat_screen = ChatScreen()
        self.history_screen = HistoryScreen()
        self.notes_screen = NotesScreen()
        self.settings_screen = SettingsScreen()
        self.personalize_screen = PersonalizeScreen()
        self._personalize_section = "look"
        for screen in (
            self.splash,
            self.chat_screen,
            self.history_screen,
            self.notes_screen,
            self.settings_screen,
            self.personalize_screen,
        ):
            self.sm.add_widget(screen)
        Clock.schedule_once(lambda _dt: self._build_quick_chips(), 0.2)
        Clock.schedule_once(lambda _dt: self._refresh_capabilities(), 0.5)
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
            pretty = link.replace("Połączenie: ", "").replace("Status: ", "")
            self.settings_screen.connection_status = "Status: {}".format(pretty)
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
        # Never overwrite unreadable stores with empty defaults.
        try:
            if not getattr(self, "_settings_load_error", None):
                atomic_write_json(SETTINGS_FILE, self.settings)
            if getattr(self, "_conversations_load_error", None):
                return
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
                    m
                    for m in conv.get("messages", [])[-100:]
                    if isinstance(m, dict)
                    and m.get("role") in ("user", "assistant")
                    and isinstance(m.get("content"), str)
                ]
                trimmed.append(
                    {
                        "id": conv.get("id") or uuid.uuid4().hex,
                        "title": str(conv.get("title") or "Rozmowa")[:80],
                        "created_at": int(conv.get("created_at") or time.time()),
                        "updated_at": int(conv.get("updated_at") or time.time()),
                        "messages": messages,
                    }
                )
            self.conversations = trimmed
            # Rebuild copies break identity: rebind self.active to the matching dict
            # or later saves write into a detached object and history is lost.
            if active_id:
                rebound = next(
                    (c for c in self.conversations if c.get("id") == active_id), None
                )
                if rebound is not None:
                    self.active = rebound
                    self.settings["active_conversation_id"] = active_id
            atomic_write_json(CONVERSATIONS_FILE, self.conversations)
        except OSError:
            # Disk full / permission — keep in-memory state; do not crash send path.
            return

    def _schedule_status_ready(self, delay=1.6):
        """Collapse the status line after short local feedback."""
        Clock.schedule_once(
            lambda _dt: setattr(self.chat_screen, "status_text", "Gotowy"),
            delay,
        )

    def _run_splash(self, *_args):
        mark = self.splash.ids.mark
        brand = self.splash.ids.brand
        tagline = self.splash.ids.tagline
        splash_status = self.splash.ids.splash_status
        version = self.splash.ids.version_label
        version.text = "v{}".format(__version__)
        mark.opacity = 0
        Animation(opacity=1, pulse=1.22, duration=0.7, t="out_quad").start(mark)
        Animation(opacity=1, duration=0.5, t="out_quad").start(brand)
        Animation(opacity=1, duration=0.6, t="out_quad").start(tagline)
        Animation(opacity=1, duration=0.65, t="out_quad").start(splash_status)
        Animation(opacity=1, duration=0.75, t="out_quad").start(version)
        Clock.schedule_once(lambda _dt: self._finish_splash(), 1.65)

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
                atomic_write_text(DRAFT_FILE, text[:4000])
            elif DRAFT_FILE.is_file():
                DRAFT_FILE.unlink()
        except OSError:
            pass

    def on_pause(self):
        # Persist unsent composer text when the app backgrounds.
        try:
            field = self.chat_screen.ids.message_input
            self._save_draft(field.text or "")
        except Exception:
            pass
        return True

    def on_stop(self):
        try:
            field = self.chat_screen.ids.message_input
            self._save_draft(field.text or "")
        except Exception:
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
        if getattr(self, "_passports_load_error", None):
            return
        previous = list(self._passports)
        self._passports = ([entry] + previous)[:40]
        try:
            atomic_write_json(PASSPORTS_FILE, self._passports)
        except OSError:
            self._passports = previous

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

    def open_notes(self):
        print("NEXUS_SCREEN_NOTES", flush=True)
        body_text = "Nie udało się wczytać notatek."
        try:
            self.notes_store.load()
            body_text = self.notes_store.format_list()
        except Exception as exc:
            detail = getattr(self.notes_store, "load_error", None) or type(exc).__name__
            body_text = (
                "Nie udało się otworzyć notatek. Oryginalny plik został zachowany. "
                "Szczegóły: {}".format(detail)
            )
        try:
            self.notes_screen.ids.notes_body.text = body_text
        except Exception:
            pass
        preview = " ".join((body_text or "").split())[:160]
        print(
            "NEXUS_NOTES_BODY chars={} preview={}".format(len(body_text or ""), preview),
            flush=True,
        )
        self.sm.current = "notes"

    def _build_quick_chips(self):
        # Compact one-row tool strip under the composer status.
        row = self.chat_screen.ids.quick_chip_row
        row.clear_widgets()
        try:
            strip = self.chat_screen.ids.quick_chips
            strip.height = dp(40)
            strip.opacity = 1
            strip.disabled = False
        except Exception:
            pass
        for label, prompt in QUICK_CHIPS:
            btn = Button(
                text=label,
                size_hint=(None, None),
                size=(dp(92), dp(32)),
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                color=C_TEXT,
                font_size="12sp",
            )

            def draw_chip(widget, *_args, panel=C_PANEL_HI, line=C_LINE):
                widget.canvas.before.clear()
                with widget.canvas.before:
                    Color(*panel)
                    RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(16)])
                    Color(*line)
                    Line(
                        rounded_rectangle=(
                            widget.x,
                            widget.y,
                            widget.width,
                            widget.height,
                            dp(16),
                        ),
                        width=1.0,
                    )

            btn.bind(pos=draw_chip, size=draw_chip)
            btn.bind(on_release=lambda _b, lab=label, pr=prompt: self._use_quick_chip(lab, pr))
            row.add_widget(btn)

    def _use_quick_chip(self, label, prompt):
        if self.request_in_progress:
            return
        if label == "Precyzyjnie":
            self._precise_next = True
            self.chat_screen.status_text = "Następne pytanie: tryb precyzyjny"
            return
        if prompt is None:
            return
        field = self.chat_screen.ids.message_input
        if label == "Notatka":
            field.text = prompt
            field.focus = True
            self.chat_screen.status_text = "Dopisz treść notatki i wyślij"
            return
        field.text = prompt
        self.send_message()

    def _refresh_capabilities(self):
        def _run():
            caps = None
            try:
                base = (self.settings.get("api_url") or "").rstrip("/")
                _validate_api_base(base)
                headers = _auth_headers_for_url(base, self.settings.get("api_key"))
                response = requests.get(
                    "{}/capabilities".format(base),
                    headers=headers,
                    timeout=HEALTH_WAKE_TIMEOUT_SECONDS,
                    allow_redirects=False,
                )
                if response.status_code == 200:
                    caps = response.json()
            except Exception:
                caps = None
            self._capabilities = caps if isinstance(caps, dict) else {}

        threading.Thread(target=_run, daemon=True).start()

    def open_history(self):
        print("NEXUS_SCREEN_HISTORY", flush=True)
        container = self.history_screen.ids.conversation_list
        container.clear_widgets()
        if getattr(self, "_conversations_load_error", None):
            empty = Label(
                text=(
                    "Historia jest uszkodzona i nie została nadpisana.\n"
                    "Szczegóły: {}".format(self._conversations_load_error)
                ),
                color=C_MUTED,
                size_hint_y=None,
                height=dp(88),
                halign="left",
                valign="middle",
            )
            empty.bind(size=lambda widget, size: setattr(widget, "text_size", size))
            container.add_widget(empty)
            self.sm.current = "history"
            return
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
                text="{}\n{} wiadomości".format(title[:42], count),
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                color=C_TEXT,
                halign="left",
                valign="middle",
                font_size="13sp",
                shorten=False,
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
                (
                    "**Cześć — jestem {}.**\n"
                    "Pogoda, kursy, notatki, minutnik i czat — lokalnie albo przez serwer.\n"
                    "Napisz pytanie albo wybierz skrót poniżej."
                ).format(name),
                "assistant",
            )
            if self.settings.get("show_suggestions", True):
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
                    and self.settings.get("show_provenance", False)
                ):
                    content = "{}\n\n· {}".format(content, provenance)
                self.add_bubble(content, role)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def _add_suggestion_row(self):
        # Clear starter prompts under the welcome — readable, not tiny ghost chips.
        row = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(132),
            spacing=dp(8),
            padding=(0, dp(6)),
        )
        for prompt in SUGGESTION_PROMPTS[:3]:
            btn = Button(
                text=prompt,
                size_hint_y=None,
                height=dp(38),
                background_normal="",
                background_down="",
                background_color=(0, 0, 0, 0),
                color=C_TEXT,
                font_size="13sp",
                bold=True,
                halign="left",
                valign="middle",
                padding=(dp(14), 0),
            )
            btn.bind(size=lambda widget, _size: setattr(widget, "text_size", widget.size))

            def draw_chip(widget, *_args, accent=C_ACCENT_DIM, line=C_LINE, panel=C_PANEL):
                widget.canvas.before.clear()
                with widget.canvas.before:
                    Color(*panel)
                    RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(14)])
                    Color(*line)
                    Line(
                        rounded_rectangle=(
                            widget.x,
                            widget.y,
                            widget.width,
                            widget.height,
                            dp(14),
                        ),
                        width=1.1,
                    )
                    Color(*accent)
                    RoundedRectangle(
                        pos=(widget.x + dp(4), widget.y + dp(8)),
                        size=(dp(3), max(widget.height - dp(16), dp(8))),
                        radius=[dp(2)],
                    )

            btn.bind(pos=draw_chip, size=draw_chip)
            btn.bind(on_release=lambda _b, p=prompt: self._use_suggestion(p))
            row.add_widget(btn)
        self.chat_screen.ids.messages.add_widget(row)

    def _use_suggestion(self, prompt):
        if self.request_in_progress:
            return
        self.chat_screen.ids.message_input.text = prompt
        self.send_message()

    def add_bubble(self, text, role, *, actions=False):
        bubble = ChatBubble(text=format_chat_text(text), role=role)
        self.chat_screen.ids.messages.add_widget(bubble)
        if actions and role == "assistant":
            self._add_answer_actions(text)
        return bubble

    def _add_answer_actions(self, text):
        row = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(28),
            spacing=dp(4),
            padding=(0, dp(2)),
        )
        copy_btn = Button(
            text="Kopiuj",
            size_hint=(None, None),
            size=(dp(64), dp(26)),
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            color=C_MUTED,
            font_size="11sp",
        )
        share_btn = Button(
            text="Udostępnij",
            size_hint=(None, None),
            size=(dp(88), dp(26)),
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            color=C_MUTED,
            font_size="11sp",
        )
        copy_btn.bind(on_release=lambda _b, body=text: self._copy_text(body))
        share_btn.bind(on_release=lambda _b, body=text: self._share_text(body))
        row.add_widget(copy_btn)
        row.add_widget(share_btn)
        row.add_widget(Widget())
        self.chat_screen.ids.messages.add_widget(row)

    def _copy_text(self, text):
        body = (text or "").strip()
        if not body:
            self.chat_screen.status_text = "Brak tekstu do skopiowania"
            return
        Clipboard.copy(body)
        self.chat_screen.status_text = "Skopiowano odpowiedź"

    def _share_text(self, text):
        result = share_text(text or "", title="NEXUS")
        self.chat_screen.status_text = result.message
        if result.platform == "desktop" and (text or "").strip():
            Clipboard.copy(text.strip())


    def _set_cancel_enabled(self, enabled):
        btn = self.chat_screen.ids.cancel_btn
        btn.disabled = not enabled
        btn.opacity = 1.0 if enabled else 0.0
        btn.width = dp(48) if enabled else 0

    def cancel_generation(self):
        if not self.request_in_progress:
            return
        self._cancel_event.set()
        # Invalidate in-flight workers so a late reply cannot land after cancel/resend.
        self._request_generation = int(getattr(self, "_request_generation", 0) or 0) + 1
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

    def _begin_stream_bubble(self, generation=None):
        if generation is not None and self._request_stale(generation):
            return
        if self._cancel_event.is_set():
            return
        self._stream_text = ""
        self._stream_bubble = self.add_bubble("…", "assistant")
        self.chat_screen.ids.scroll.scroll_y = 0

    def _append_stream_delta(self, chunk, generation=None):
        if generation is not None and self._request_stale(generation):
            return
        if self._cancel_event.is_set():
            return
        if not chunk:
            return
        self._stream_text += chunk
        bubble = self._stream_bubble
        if bubble is None:
            return
        bubble.text = format_chat_text(self._stream_text)
        self.chat_screen.ids.scroll.scroll_y = 0

    def _replace_stream_bubble(self, text, generation=None):
        if generation is not None and self._request_stale(generation):
            return
        if self._cancel_event.is_set() and generation is not None:
            return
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
        if int(self.settings.get("ui_rev") or 0) < 5:
            # Hide "· via model…" footers by default — clutter, not a repair task.
            self.settings["show_provenance"] = False
            self.settings["ui_rev"] = 5
        if int(self.settings.get("ui_rev") or 0) < 6:
            # 0.4.3 richer empty chat + starter prompts on by default.
            self.settings["show_suggestions"] = True
            self.settings["show_provenance"] = False
            self.settings["ui_rev"] = 6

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
            self.settings.get("show_provenance", False)
        )
        ids.show_suggestions.text = self._bool_spinner(
            self.settings.get("show_suggestions", True)
        )
        ids.memory_note.text = self.settings.get(
            "memory_note", DEFAULT_SETTINGS["memory_note"]
        )
        ids.pinned_facts.text = self.settings.get("pinned_facts", "")
        ids.quota_guard.text = self._bool_spinner(self.settings.get("quota_guard", True))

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
        ids.build_info.text = (
            "NEXUS AI v{} · pakiet app.nexusai\n"
            "Local Instant Brain · pinezki · paszport · personalizacja motywów/mowy\n"
            "Preferencje AI zapisują się lokalnie (nie zmieniają sekretów serwera)."
        ).format(__version__)
        warnings = []
        if getattr(self, "_settings_load_error", None):
            warnings.append(
                "Ustawienia: plik uszkodzony — zapis zastąpi go nowymi wartościami."
            )
        if getattr(self, "_conversations_load_error", None):
            warnings.append(
                "Historia: plik uszkodzony — rozmowy nie są zapisywane, aż go odtworzysz."
            )
        if warnings:
            self.settings_screen.connection_status = " · ".join(warnings)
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
            "show_provenance": self._spinner_bool(pid.show_provenance.text, False),
            "show_suggestions": self._spinner_bool(pid.show_suggestions.text, True),
            "memory_note": pid.memory_note.text.strip()[:500]
            or DEFAULT_SETTINGS["memory_note"],
            "pinned_facts": pid.pinned_facts.text.strip()[:2000],
            "quota_guard": self._spinner_bool(pid.quota_guard.text, True),
            "theme": theme,
            "accent": accent,
            "font_size": font_size,
            "speech_form": speech_form,
            "speech_pace": speech_pace,
            "emoji_style": emoji_style,
        })
        self.apply_theme(theme, accent, persist=False)
        self.bubble_font = _FONT_SIZES[font_size]
        settings_blocked = bool(getattr(self, "_settings_load_error", None))
        conversations_blocked = bool(getattr(self, "_conversations_load_error", None))
        if settings_blocked:
            # User explicitly saves → replace the unreadable settings file.
            self._settings_load_error = None
        self.persist()
        try:
            atomic_write_text(
                PINNED_FACTS_FILE,
                json.dumps(self.settings.get("pinned_facts") or "", ensure_ascii=False),
            )
        except OSError:
            pass
        self.chat_screen.ids.header_title.text = name
        if conversations_blocked:
            self.chat_screen.status_text = (
                "Ustawienia OK · historia zablokowana (uszkodzony plik rozmów)"
            )
            warn = (
                "Historia rozmów jest uszkodzona i nie została nadpisana. "
                "Ustawienia zapisano. Usuń conversations.json albo wyczyść rozmowy."
            )
        elif settings_blocked:
            self.chat_screen.status_text = "Ustawienia zapisane (odtworzono uszkodzony plik)"
            warn = None
        else:
            self.chat_screen.status_text = "Ustawienia zapisane"
            warn = None
        self._schedule_status_ready(2.4)
        if stay:
            if warn:
                self.settings_screen.connection_status = warn
            else:
                self.settings_screen.connection_status = (
                    "Zapisano. Możesz teraz przetestować połączenie."
                )
            threading.Thread(target=self._wake_backend, daemon=True).start()
            return
        if warn:
            self.popup("Uwaga", warn)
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
                    # Public /health exposes only a count — never secret env names.
                    missing_count = payload.get("missing_key_env_count") or 0
                    try:
                        missing_count = int(missing_count)
                    except (TypeError, ValueError):
                        missing_count = 0
                    text = (
                        "Status: OK · engine={} · local_brain={} · ghost_hand={} · "
                        "cooling={} · modele={}/{}"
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
                    if missing_count and not models_ready:
                        models_line += " · brakuje {} kluczy env".format(missing_count)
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
        # Explicit wipe is allowed even after a corrupt-load guard — user chose delete.
        self._conversations_load_error = None
        self.conversations = []
        self.active = self._create_conversation(title="Nowa rozmowa", persist=False)
        self.conversations.insert(0, self.active)
        self.settings["active_conversation_id"] = self.active["id"]
        self.persist()
        popup.dismiss()
        self.open_chat()
        self.render_history()
        self.chat_screen.status_text = "Wyczyszczono historię"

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

        # On-device notes / todos / AlarmClock before Local Instant Brain / network.
        client = try_client_command(message, self.notes_store)
        if client is not None and (client.get("answer") or "").strip():
            answer = client["answer"].strip()
            provenance = "via local:client · 0 quota"
            display = answer
            if self.settings.get("show_provenance", False):
                display = "{}\n\n· {}".format(answer, provenance)
            self.add_bubble(display, "assistant", actions=True)
            self.active.setdefault("messages", []).append(
                {"role": "assistant", "content": answer, "provenance": provenance}
            )
            self.active["updated_at"] = int(time.time())
            self.persist()
            self._record_passport(
                path="local_client",
                provenance=provenance,
                latency_ms=(time.monotonic() - started) * 1000,
                message_preview=message,
            )
            self.chat_screen.status_text = "Lokalnie na urządzeniu"
            print("NEXUS_LOCAL_REPLY_COMPLETE", flush=True)
            self._schedule_status_ready()
            self.chat_screen.ids.scroll.scroll_y = 0
            return

        # Unique: answer clock/math/diag on-device before any network / free quota.
        local = try_local_answer(
            message,
            assistant_name=self.settings.get("assistant_name", "NEXUS"),
            app_version=__version__,
        )
        if local is not None and (local.get("answer") or "").strip():
            answer = local["answer"].strip()
            # Diag is a whole-command local hit; enrich with a short /health probe.
            if local.get("local_kind") == "diag":
                answer = self._append_backend_health_to_diag(answer)
            provenance = "via local:instant · 0 quota"
            display = answer
            if self.settings.get("show_provenance", False):
                display = "{}\n\n· {}".format(answer, provenance)
            self.add_bubble(display, "assistant", actions=True)
            self.active.setdefault("messages", []).append(
                {"role": "assistant", "content": answer, "provenance": provenance}
            )
            self.active["updated_at"] = int(time.time())
            self.persist()
            self._record_passport(
                path="local_instant",
                provenance=provenance,
                latency_ms=(time.monotonic() - started) * 1000,
                message_preview=message,
            )
            self.chat_screen.status_text = "Local Instant Brain"
            print("NEXUS_LOCAL_REPLY_COMPLETE", flush=True)
            self._schedule_status_ready()
            self.chat_screen.ids.scroll.scroll_y = 0
            return

        # Ghost Hand: route repair requests when the backend exposes the engine.
        # If capabilities already say it's off, fall through to normal chat.
        lower_msg = message.lower()
        caps = getattr(self, "_capabilities", None) or {}
        ghost_known_off = isinstance(caps, dict) and caps.get("ghost_hand") is False
        if (
            not ghost_known_off
            and ("ghost hand" in lower_msg or lower_msg.startswith("napraw "))
        ):
            self._dispatch_ghost_hand(message)
            return

        self._start_model_request(message)

    def _start_model_request(self, message):
        self.request_in_progress = True
        self._cancel_event.clear()
        self._request_generation = int(getattr(self, "_request_generation", 0) or 0) + 1
        generation = self._request_generation
        self._stream_response = None
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
        self._request_started_at = time.monotonic()
        self._set_cancel_enabled(True)
        self.chat_screen.status_text = "NEXUS myśli..."
        threading.Thread(
            target=self._request_reply,
            args=(message, generation),
            daemon=True,
        ).start()

    def _dispatch_ghost_hand(self, message):
        """Send a repair request to the Ghost Hand endpoint."""
        base = (self.settings.get("api_url") or "").rstrip("/")
        if not base:
            self._show_error("Brak adresu backendu. Ustaw HTTPS w Ustawieniach.")
            return
        try:
            _validate_api_base(base)
        except ValueError as exc:
            self._show_error(str(exc))
            return
        self.request_in_progress = True
        self._cancel_event.clear()
        self._request_generation = int(getattr(self, "_request_generation", 0) or 0) + 1
        generation = self._request_generation
        self._set_cancel_enabled(True)
        self.chat_screen.status_text = "Ghost Hand…"
        session_id = getattr(self, "_ghost_session_id", None)
        if not session_id:
            session_id = uuid.uuid4().hex[:16]
            self._ghost_session_id = session_id

        def _worker():
            try:
                headers = _auth_headers_for_url(base, self.settings.get("api_key"))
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
                if self._cancel_event.is_set() or self._request_stale(generation):
                    Clock.schedule_once(
                        lambda _dt: self._show_error(
                            "Anulowano", generation=generation
                        ),
                        0,
                    )
                    return
                if response.status_code == 503:
                    # Engine off on this backend — continue as a normal chat turn.
                    Clock.schedule_once(
                        lambda _dt: self._ghost_hand_fallback_to_chat(message),
                        0,
                    )
                    return
                if response.status_code >= 400:
                    detail = "błąd HTTP {}".format(response.status_code)
                    try:
                        body = response.json()
                        if isinstance(body, dict) and body.get("detail"):
                            detail = body.get("detail")
                    except ValueError:
                        detail = (response.text or detail)[:200]
                    Clock.schedule_once(
                        lambda _dt, d=detail: self._show_error(
                            "Ghost Hand: {}".format(d), generation=generation
                        ),
                        0,
                    )
                    return
                data = response.json()
                reply = (
                    data.get("reply")
                    or data.get("message")
                    or str(data)
                )
                self._last_provenance = "via ghost-hand"
                Clock.schedule_once(
                    lambda _dt, r=reply: self._show_reply(r, generation=generation),
                    0,
                )
            except Exception as exc:
                Clock.schedule_once(
                    lambda _dt, e=str(exc): self._show_error(
                        "Ghost Hand: {}".format(e), generation=generation
                    ),
                    0,
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _ghost_hand_fallback_to_chat(self, message):
        """Ghost Hand unavailable — continue the same turn with normal models."""
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        self.chat_screen.status_text = "Ghost Hand wyłączony · pytam modele…"
        self._start_model_request(message)

    def _append_backend_health_to_diag(self, local_answer):
        """Append live /health fields to a local diag report (best-effort)."""
        base = (self.settings.get("api_url") or "").rstrip("/")
        lines = [local_answer.rstrip(), "", "Backend /health:"]
        try:
            _validate_api_base(base)
            headers = _auth_headers_for_url(base, self.settings.get("api_key"))
            response = requests.get(
                "{}/health".format(base),
                headers=headers,
                timeout=HEALTH_WAKE_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
            if response.status_code >= 400:
                lines.append(
                    "• niedostępny (HTTP {})".format(response.status_code)
                )
                return "\n".join(lines)
            payload = response.json() if response.content else {}
            models = payload.get("models") or []
            models_ready = payload.get(
                "models_ready", payload.get("models_configured")
            )
            lines.append("• wersja: {}".format(payload.get("version") or "?"))
            lines.append(
                "• models_ready: {}".format(
                    "tak" if models_ready else "nie"
                )
            )
            if isinstance(models, list) and models:
                lines.append(
                    "• modele ({}): {}".format(
                        len(models), ", ".join(str(m) for m in models)
                    )
                )
            else:
                count = payload.get("models_count") or payload.get("models_with_keys")
                lines.append("• modele: {}".format(count if count is not None else "?"))
        except Exception as exc:
            lines.append("• niedostępny ({})".format(exc))
        return "\n".join(lines)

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
        quality = _QUALITY_API.get(quality_label, "precise")
        if self._precise_next:
            quality = "precise"
            self._precise_next = False
        return {
            "message": message,
            "history": clean_history,
            "assistant_name": self.settings.get("assistant_name", "NEXUS"),
            "personality": self.settings.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": self._compose_instructions(),
            "quality": quality,
        }

    def _request_stale(self, generation):
        return int(generation) != int(getattr(self, "_request_generation", 0) or 0)

    def _request_reply(self, message, generation=None):
        if generation is None:
            generation = int(getattr(self, "_request_generation", 0) or 0)
        base = (self.settings.get("api_url") or "").rstrip("/")
        if not base:
            error = "Brak adresu backendu. Ustaw HTTPS w Ustawieniach."
            Clock.schedule_once(
                lambda _dt: self._show_error(error, generation=generation), 0
            )
            return
        try:
            _validate_api_base(base)
        except ValueError as exc:
            Clock.schedule_once(
                lambda _dt, e=str(exc): self._show_error(e, generation=generation), 0
            )
            return
        if self._cancel_event.is_set() or self._request_stale(generation):
            Clock.schedule_once(
                lambda _dt: self._show_error("Anulowano", generation=generation), 0
            )
            return
        payload = self._chat_payload(message)
        headers = self._auth_headers()
        try:
            answer = None
            if self.settings.get("streaming_enabled", True):
                answer = self._request_stream(
                    base, payload, headers, generation=generation
                )
            if self._cancel_event.is_set() or self._request_stale(generation):
                Clock.schedule_once(
                    lambda _dt: self._show_error("Anulowano", generation=generation), 0
                )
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
            if self._cancel_event.is_set() or self._request_stale(generation):
                Clock.schedule_once(
                    lambda _dt: self._show_error("Anulowano", generation=generation), 0
                )
                return
            if not answer:
                raise ValueError("Serwer zwrócił pustą odpowiedź.")
            Clock.schedule_once(
                lambda _dt: self._show_reply(answer, generation=generation), 0
            )
        except requests.exceptions.ConnectionError:
            if self._request_stale(generation):
                return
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
            Clock.schedule_once(
                lambda _dt: self._show_error(error, generation=generation), 0
            )
        except requests.exceptions.Timeout:
            if self._request_stale(generation):
                return
            error = "Serwer nie odpowiedział na czas. Spróbuj ponownie."
            Clock.schedule_once(
                lambda _dt: self._show_error(error, generation=generation), 0
            )
        except (requests.RequestException, ValueError) as exc:
            if self._cancel_event.is_set() or self._request_stale(generation):
                return
            error = "Nie udało się uzyskać odpowiedzi: {}".format(exc)
            Clock.schedule_once(
                lambda _dt: self._show_error(error, generation=generation), 0
            )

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

    def _request_stream(self, base, payload, headers, generation=None):
        """Prefer SSE /chat/stream; return None to fall back to classic /chat."""
        if generation is None:
            generation = int(getattr(self, "_request_generation", 0) or 0)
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
        Clock.schedule_once(
            lambda _dt: self._begin_stream_bubble(generation=generation), 0
        )

        event_name = "message"
        data_lines = []
        final_reply = ""
        final_received = False
        assembled = []

        def handle_event(name, raw):
            nonlocal final_reply, final_received
            if not raw:
                return
            if self._request_stale(generation) or self._cancel_event.is_set():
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
                    lambda _dt, text=str(msg)[:96], gen=generation: (
                        None
                        if self._request_stale(gen)
                        else setattr(self.chat_screen, "status_text", text)
                    ),
                    0,
                )
            elif name == "delta":
                chunk = payload_obj.get("text") or ""
                if chunk:
                    assembled.append(chunk)
                    Clock.schedule_once(
                        lambda _dt, c=chunk, gen=generation: self._append_stream_delta(
                            c, generation=gen
                        ),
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
                if mode == "local_tools" and not self._last_provenance:
                    self._last_provenance = "via local:tools · 0 quota"
                if final_reply:
                    shown = final_reply
                    if self._last_provenance and self.settings.get("show_provenance", False):
                        shown = "{}\n\n· {}".format(final_reply, self._last_provenance)
                    Clock.schedule_once(
                        lambda _dt, t=shown, gen=generation: self._replace_stream_bubble(
                            t, generation=gen
                        ),
                        0,
                    )
            elif name == "error":
                detail = payload_obj.get("detail") or "Błąd streamingu"
                raise ValueError(detail)

        try:
            # Small chunks so SSE deltas paint as they arrive (default 512 bursts).
            for raw_line in response.iter_lines(decode_unicode=True, chunk_size=1):
                if self._cancel_event.is_set() or self._request_stale(generation):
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
        except Exception:
            # Closing the socket from cancel_generation() can raise AttributeError
            # ('NoneType'.read) or RequestException mid-iter_lines — treat as cancel.
            if self._cancel_event.is_set():
                return None
            raise
        finally:
            self._stream_response = None
            try:
                response.close()
            except Exception:
                pass

        if self._cancel_event.is_set():
            return None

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

    def _show_reply(self, answer, generation=None):
        # Cancel / newer request wins: do not append a stale assistant turn.
        if generation is not None and self._request_stale(generation):
            return
        if self._cancel_event.is_set():
            self.request_in_progress = False
            self._set_cancel_enabled(False)
            return
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        display = answer
        if (
            self.settings.get("show_provenance", False)
            and self._last_provenance
            and self._last_provenance not in answer
        ):
            display = "{}\n\n· {}".format(answer, self._last_provenance)
        # If we already streamed into a bubble, don't duplicate it.
        if self._stream_bubble is not None:
            self._replace_stream_bubble(display)
            self._add_answer_actions(answer)
        else:
            self.add_bubble(display, "assistant", actions=True)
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
        prov = self._last_provenance or ""
        if "local:tools" in prov or "local_tools" in prov:
            path = "local_tools"
        elif "local" in prov:
            path = "local_server"
        else:
            path = "hedged"
        self._record_passport(
            path=path,
            provenance=prov,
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

    def _show_error(self, message, generation=None):
        # Stale worker or cancel already owns the UI — ignore late errors.
        if generation is not None and self._request_stale(generation):
            return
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
        label = Label(
            text=message or "",
            color=C_TEXT,
            halign="left",
            valign="top",
        )
        label.bind(
            size=lambda widget, _sz: setattr(
                widget, "text_size", (widget.width, None)
            )
        )
        self._noir_popup(title, label, size_hint=(0.9, 0.42)).open()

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