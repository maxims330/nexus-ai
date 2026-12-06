__version__ = "0.2.8"

import json
import os
import threading
import time
import uuid
from pathlib import Path

import requests
from kivy.app import App
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.graphics import Color, Ellipse, RoundedRectangle
from kivy.lang import Builder
from kivy.properties import NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager
from kivy.uix.widget import Widget

try:
    from local_brain import try_local_answer
except ImportError:  # pragma: no cover - repo layout vs APK flat layout
    from phone.local_brain import try_local_answer

APP_DIR = Path(os.environ.get("NEXUS_DATA_DIR", str(Path.home() / ".nexus_ai")))
APP_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = APP_DIR / "settings.json"
CONVERSATIONS_FILE = APP_DIR / "conversations.json"
PINNED_FACTS_FILE = APP_DIR / "pinned_facts.json"
DRAFT_FILE = APP_DIR / "draft.txt"
PASSPORTS_FILE = APP_DIR / "reply_passports.json"

# Render Free cold start (~60s) + hedged free models + one soft retry budget.
CHAT_TIMEOUT_SECONDS = 210
HISTORY_SEND_LIMIT = 16
HEALTH_WAKE_TIMEOUT_SECONDS = 8

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    # Emulator: 10.0.2.2 (allowed by network_security_config). Production: HTTPS Render URL.
    "api_url": "http://10.0.2.2:8000",
    "api_key": "",
    "active_conversation_id": "",
    # Typical AI-chat preferences (applied client-side; no backend schema break).
    "language": "Polski",
    "response_length": "Normalna",
    "creativity": "Zbalansowana",
    "streaming_enabled": True,
    "show_provenance": True,
    "show_suggestions": True,
    "context_messages": "16",
    "memory_note": "Pamiętaj kontekst tej rozmowy; nie wymyślaj faktów spoza historii.",
    "quota_guard": True,
    "pinned_facts": "",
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
_LANGUAGE_HINTS = {
    "Polski": "Zawsze odpowiadaj po polsku.",
    "English": "Always reply in English.",
    "Auto": "Odpowiadaj w języku ostatniej wiadomości użytkownika.",
}

SUGGESTION_PROMPTS = (
    "Kim jesteś?",
    "Co jest unikalne?",
    "Czy to zużywa quota?",
    "Paszport",
)

# Deep black + dark crimson (not Netflix-red, not purple AI defaults).
C_BG = (0.02, 0.02, 0.03, 1)
C_PANEL = (0.07, 0.05, 0.06, 1)
C_ASSIST = (0.18, 0.04, 0.06, 1)
C_USER = (0.10, 0.10, 0.12, 1)
C_ACCENT = (0.72, 0.08, 0.14, 1)
C_TEXT = (0.94, 0.92, 0.93, 1)
C_MUTED = (0.62, 0.52, 0.54, 1)

KV = r"""
#:import dp kivy.metrics.dp
#:import C_BG __main__.C_BG
#:import C_PANEL __main__.C_PANEL
#:import C_ASSIST __main__.C_ASSIST
#:import C_USER __main__.C_USER
#:import C_ACCENT __main__.C_ACCENT
#:import C_TEXT __main__.C_TEXT
#:import C_MUTED __main__.C_MUTED

<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(22)
    text_size: self.width - dp(24), None
    padding: dp(12), dp(10)
    halign: "left"
    valign: "middle"
    color: C_TEXT
    canvas.before:
        Color:
            rgba: C_ASSIST if self.role == "assistant" else C_USER
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]

<SplashScreen>:
    name: "splash"
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(28)
        spacing: dp(18)
        Widget:
            size_hint_y: 0.28
        NexusMark:
            id: mark
            size_hint: None, None
            size: dp(108), dp(108)
            pos_hint: {"center_x": 0.5}
        Label:
            id: brand
            text: "NEXUS"
            font_size: "42sp"
            bold: True
            color: C_TEXT
            size_hint_y: None
            height: dp(52)
            opacity: 0
        Label:
            id: tagline
            text: "Darmowy asystent multi-model"
            color: C_MUTED
            size_hint_y: None
            height: dp(28)
            opacity: 0
        Label:
            id: version_label
            text: ""
            color: C_MUTED
            font_size: "13sp"
            size_hint_y: None
            height: dp(22)
            opacity: 0
        Widget:

<ChatScreen>:
    name: "chat"
    status_text: "Gotowy"
    link_text: "Połączenie: sprawdzanie…"
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(6)
        BoxLayout:
            size_hint_y: None
            height: dp(52)
            spacing: dp(6)
            BoxLayout:
                orientation: "vertical"
                Label:
                    id: header_title
                    text: "NEXUS"
                    bold: True
                    color: C_TEXT
                    halign: "left"
                    text_size: self.size
                    valign: "bottom"
                    font_size: "20sp"
                Label:
                    text: root.link_text
                    color: C_MUTED
                    halign: "left"
                    text_size: self.size
                    valign: "top"
                    font_size: "11sp"
            Button:
                text: "Nowa"
                size_hint_x: None
                width: dp(64)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.new_conversation()
            Button:
                text: "Historia"
                size_hint_x: None
                width: dp(78)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.open_history()
            Button:
                text: "Ustawienia"
                size_hint_x: None
                width: dp(92)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.open_settings()
        Label:
            text: root.status_text
            size_hint_y: None
            height: dp(20)
            color: C_MUTED
            font_size: "12sp"
            halign: "left"
            text_size: self.size
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(3)
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: dp(4)
        BoxLayout:
            size_hint_y: None
            height: dp(36)
            spacing: dp(6)
            Button:
                text: "Ponów"
                background_normal: ""
                background_color: C_PANEL
                font_size: "12sp"
                on_release: app.regenerate_last()
            Button:
                text: "Kopiuj"
                background_normal: ""
                background_color: C_PANEL
                font_size: "12sp"
                on_release: app.copy_last_answer()
            Button:
                text: "Edytuj"
                background_normal: ""
                background_color: C_PANEL
                font_size: "12sp"
                on_release: app.edit_last_user()
            Button:
                text: "Wyczyść"
                background_normal: ""
                background_color: C_PANEL
                font_size: "12sp"
                on_release: app.confirm_clear_history()
        BoxLayout:
            size_hint_y: None
            height: dp(52)
            spacing: dp(8)
            TextInput:
                id: message_input
                hint_text: "Napisz wiadomość…"
                multiline: False
                foreground_color: C_TEXT
                cursor_color: C_ACCENT
                background_color: C_PANEL
                on_text_validate: app.send_message()
            Button:
                id: cancel_btn
                text: "Stop"
                size_hint_x: None
                width: dp(68)
                background_normal: ""
                background_color: C_PANEL
                color: C_MUTED
                disabled: True
                opacity: 0.45
                on_release: app.cancel_generation()
            Button:
                text: "Wyślij"
                size_hint_x: None
                width: dp(88)
                background_normal: ""
                background_color: C_ACCENT
                on_release: app.send_message()

<HistoryScreen>:
    name: "history"
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(8)
        BoxLayout:
            size_hint_y: None
            height: dp(44)
            Label:
                text: "Rozmowy"
                bold: True
                color: C_TEXT
            Button:
                text: "Wróć"
                size_hint_x: None
                width: dp(80)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.open_chat()
        ScrollView:
            BoxLayout:
                id: conversation_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(6)

<SettingsScreen>:
    name: "settings"
    connection_status: "Status połączenia: nie sprawdzono"
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(8)
        BoxLayout:
            size_hint_y: None
            height: dp(44)
            Label:
                text: "Ustawienia"
                bold: True
                color: C_TEXT
                font_size: "20sp"
                halign: "left"
                text_size: self.size
                valign: "middle"
            Button:
                text: "Wróć"
                size_hint_x: None
                width: dp(80)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.open_chat()
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: dp(2), dp(4)
                Label:
                    text: "POŁĄCZENIE"
                    size_hint_y: None
                    height: dp(22)
                    bold: True
                    color: C_ACCENT
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Label:
                    text: "Adres serwera (HTTPS w produkcji)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                TextInput:
                    id: api_url
                    multiline: False
                    size_hint_y: None
                    height: dp(42)
                    foreground_color: C_TEXT
                    background_color: C_PANEL
                    hint_text: "https://twoj-serwis.onrender.com"
                Label:
                    text: "Klucz dostępu (opcjonalnie, NEXUS_API_KEY)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                BoxLayout:
                    size_hint_y: None
                    height: dp(42)
                    spacing: dp(6)
                    TextInput:
                        id: api_key
                        multiline: False
                        password: True
                        foreground_color: C_TEXT
                        background_color: C_PANEL
                        hint_text: "Pozostaw puste, jeśli serwer jest otwarty"
                    Button:
                        id: toggle_key_btn
                        text: "Pokaż"
                        size_hint_x: None
                        width: dp(72)
                        background_normal: ""
                        background_color: C_PANEL
                        on_release: app.toggle_api_key_visibility()
                Label:
                    id: connection_status
                    text: root.connection_status
                    size_hint_y: None
                    height: dp(36)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                    valign: "middle"
                BoxLayout:
                    size_hint_y: None
                    height: dp(44)
                    spacing: dp(8)
                    Button:
                        text: "Testuj połączenie"
                        background_normal: ""
                        background_color: C_PANEL
                        on_release: app.test_connection()
                    Button:
                        text: "Zapisz połączenie"
                        background_normal: ""
                        background_color: C_ACCENT
                        on_release: app.save_settings(stay=True)
                Label:
                    text: "Klucze Groq / Cloudflare zostają wyłącznie na serwerze — nigdy w APK."
                    size_hint_y: None
                    height: dp(36)
                    color: C_MUTED
                    font_size: "11sp"
                    halign: "left"
                    text_size: self.size
                Label:
                    text: "ASYSTENT"
                    size_hint_y: None
                    height: dp(22)
                    bold: True
                    color: C_ACCENT
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Label:
                    text: "Imię"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                TextInput:
                    id: assistant_name
                    multiline: False
                    size_hint_y: None
                    height: dp(42)
                    foreground_color: C_TEXT
                    background_color: C_PANEL
                Label:
                    text: "Styl odpowiedzi"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: personality
                    text: "Przyjazny i konkretny"
                    values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Własne instrukcje (system)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                TextInput:
                    id: custom_instructions
                    size_hint_y: None
                    height: dp(110)
                    foreground_color: C_TEXT
                    background_color: C_PANEL
                    hint_text: "Np. unikaj lania wody, używaj list…"
                Label:
                    text: "ODPOWIEDZI AI"
                    size_hint_y: None
                    height: dp(22)
                    bold: True
                    color: C_ACCENT
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Label:
                    text: "Język"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: language
                    text: "Polski"
                    values: ("Polski", "English", "Auto")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Długość odpowiedzi"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: response_length
                    text: "Normalna"
                    values: ("Krótka", "Normalna", "Szczegółowa")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Kreatywność"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: creativity
                    text: "Zbalansowana"
                    values: ("Precyzyjna", "Zbalansowana", "Kreatywna")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Kontekst historii (ile wiadomości wysłać)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: context_messages
                    text: "16"
                    values: ("8", "12", "16", "20")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Streaming na żywo"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: streaming_enabled
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Pokazuj źródło odpowiedzi (via model / local)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: show_provenance
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Podpowiedzi na starcie czatu"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: show_suggestions
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Label:
                    text: "Pamięć rozmowy (doklejana do instrukcji)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                TextInput:
                    id: memory_note
                    size_hint_y: None
                    height: dp(72)
                    foreground_color: C_TEXT
                    background_color: C_PANEL
                    hint_text: "Jak traktować kontekst historii…"
                Label:
                    text: "Pinezki faktów (tylko na telefonie → doklejane do promptu)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                TextInput:
                    id: pinned_facts
                    size_hint_y: None
                    height: dp(90)
                    foreground_color: C_TEXT
                    background_color: C_PANEL
                    hint_text: "Np. Nazywam się …; uczę się …; preferuję …"
                Label:
                    text: "Strażnik quoty (ostrzeż gdy modele są na cooldown)"
                    size_hint_y: None
                    height: dp(18)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Spinner:
                    id: quota_guard
                    text: "Włączone"
                    values: ("Włączone", "Wyłączone")
                    size_hint_y: None
                    height: dp(42)
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                Button:
                    text: "Przywróć domyślne ustawienia AI"
                    size_hint_y: None
                    height: dp(44)
                    background_normal: ""
                    background_color: C_PANEL
                    on_release: app.reset_ai_defaults()
                Label:
                    text: "ROZMOWY"
                    size_hint_y: None
                    height: dp(22)
                    bold: True
                    color: C_ACCENT
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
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
                Label:
                    text: "O APLIKACJI"
                    size_hint_y: None
                    height: dp(22)
                    bold: True
                    color: C_ACCENT
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                Label:
                    id: build_info
                    text: ""
                    size_hint_y: None
                    height: dp(72)
                    color: C_MUTED
                    font_size: "12sp"
                    halign: "left"
                    text_size: self.size
                    valign: "top"
                BoxLayout:
                    size_hint_y: None
                    height: dp(48)
                    spacing: dp(8)
                    Button:
                        text: "Zapisz wszystko"
                        background_normal: ""
                        background_color: C_ACCENT
                        on_release: app.save_settings()
                    Button:
                        text: "Do czatu"
                        background_normal: ""
                        background_color: C_PANEL
                        on_release: app.open_chat()
"""


class ChatBubble(Label):
    role = StringProperty("assistant")


class NexusMark(Widget):
    pulse = NumericProperty(1.0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            self._color = Color(0.72, 0.08, 0.14, 1)
            self._outer = Ellipse(pos=self.pos, size=self.size)
            Color(0.02, 0.02, 0.03, 1)
            self._inner = Ellipse(pos=self.pos, size=self.size)
            self._core = Color(0.85, 0.12, 0.18, 1)
            self._dot = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync, pulse=self._sync)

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

    def build(self):
        self.settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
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
        # KV theme imports use __main__ for the APK entrypoint; rewrite when
        # this file is imported as a module (desktop/tests) so colors resolve.
        Builder.load_string(KV.replace("__main__", __name__))
        self.sm = ScreenManager(transition=FadeTransition(duration=0.25))
        self.splash = SplashScreen()
        self.chat_screen = ChatScreen()
        self.history_screen = HistoryScreen()
        self.settings_screen = SettingsScreen()
        for screen in (self.splash, self.chat_screen, self.history_screen, self.settings_screen):
            self.sm.add_widget(screen)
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
            response = requests.get(
                base + "/health",
                timeout=HEALTH_WAKE_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
            if response.status_code < 500:
                self._backend_awake = True
                cooling = None
                try:
                    cooling = response.json().get("providers_cooling")
                except Exception:
                    cooling = None
                if isinstance(cooling, int) and cooling > 0:
                    self._last_cooling = cooling
                    msg = "Online · {} model(e) na cooldown".format(cooling)
                    link = "Połączenie: online (cooldown {})".format(cooling)
                else:
                    self._last_cooling = 0
                    msg = "Online · serwer gotowy"
                    link = "Połączenie: online"
                Clock.schedule_once(
                    lambda _dt, s=msg, l=link: self._set_connection_ui(s, l),
                    0,
                )
        except requests.RequestException:
            Clock.schedule_once(
                lambda _dt: self._set_connection_ui(
                    "Offline / cold start — Local Brain działa lokalnie",
                    "Połączenie: offline",
                ),
                0,
            )

    def _set_connection_ui(self, status, link):
        self.chat_screen.status_text = status
        self.chat_screen.link_text = link
        if hasattr(self, "settings_screen"):
            self.settings_screen.connection_status = "Status połączenia: {}".format(
                link.replace("Połączenie: ", "")
            )

    def _ensure_active_conversation(self):
        active = self.settings.get("active_conversation_id") or ""
        found = next((c for c in self.conversations if c.get("id") == active), None)
        if found is None:
            found = self._create_conversation(title="Nowa rozmowa", persist=False)
            self.conversations.insert(0, found)
            self.settings["active_conversation_id"] = found["id"]
            self.persist()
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
            self.persist()
        return item

    def persist(self):
        SETTINGS_FILE.write_text(
            json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        # Cap stored conversations and messages.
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

    def open_chat(self):
        self.sm.current = "chat"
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

    def open_history(self):
        container = self.history_screen.ids.conversation_list
        container.clear_widgets()
        if not self.conversations:
            container.add_widget(
                Label(
                    text="Brak zapisanych rozmów.",
                    color=C_MUTED,
                    size_hint_y=None,
                    height="40dp",
                )
            )
        for conv in self.conversations:
            title = conv.get("title") or "Rozmowa"
            count = len(conv.get("messages") or [])
            row = BoxLayout(size_hint_y=None, height="48dp", spacing=6)
            open_btn = Button(
                text="{} · {} wiad.".format(title[:42], count),
                background_normal="",
                background_color=C_PANEL,
                color=C_TEXT,
                halign="left",
            )
            cid = conv.get("id")
            open_btn.bind(
                on_release=lambda _btn, conversation_id=cid: self.switch_conversation(
                    conversation_id
                )
            )
            del_btn = Button(
                text="Usuń",
                size_hint_x=None,
                width="72dp",
                background_normal="",
                background_color=(0.22, 0.07, 0.09, 1),
                color=C_TEXT,
            )
            del_btn.bind(
                on_release=lambda _btn, conversation_id=cid: self.delete_conversation(
                    conversation_id
                )
            )
            row.add_widget(open_btn)
            row.add_widget(del_btn)
            container.add_widget(row)
        self.sm.current = "history"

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
            self.render_history()
        self.persist()
        self.open_history()
        self.chat_screen.status_text = "Usunięto rozmowę"

    def switch_conversation(self, conversation_id):
        found = next((c for c in self.conversations if c.get("id") == conversation_id), None)
        if not found:
            return
        self.active = found
        self.settings["active_conversation_id"] = conversation_id
        self.persist()
        self.open_chat()
        self.render_history()
        self.chat_screen.status_text = "Przełączono rozmowę"

    def new_conversation(self):
        self.active = self._create_conversation(title="Nowa rozmowa")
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
                "Cześć — jestem {}, Twój darmowy asystent AI.\n\n"
                "Pytaj o cokolwiek. Lokalne komendy (czas, math, limity, diag) "
                "działają od razu bez quota. Resztę ogarnia hedged free models.\n\n"
                "· Ponów · Kopiuj · Edytuj · Stop — jak w klasycznym czacie AI.".format(
                    name
                ),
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
                    and self.settings.get("show_provenance", True)
                ):
                    content = "{}\n\n· {}".format(content, provenance)
                self.add_bubble(content, role)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def _add_suggestion_row(self):
        row = BoxLayout(size_hint_y=None, height="40dp", spacing=6)
        for prompt in SUGGESTION_PROMPTS:
            btn = Button(
                text=prompt,
                background_normal="",
                background_color=C_PANEL,
                color=C_TEXT,
                font_size="11sp",
            )
            btn.bind(on_release=lambda _b, p=prompt: self._use_suggestion(p))
            row.add_widget(btn)
        self.chat_screen.ids.messages.add_widget(row)

    def _use_suggestion(self, prompt):
        if self.request_in_progress:
            return
        self.chat_screen.ids.message_input.text = prompt
        self.send_message()

    def add_bubble(self, text, role):
        bubble = ChatBubble(text=text, role=role, size_hint_x=0.94)
        self.chat_screen.ids.messages.add_widget(bubble)
        return bubble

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
        bubble.text = self._stream_text
        self.chat_screen.ids.scroll.scroll_y = 0

    def _replace_stream_bubble(self, text):
        self._stream_text = text
        bubble = self._stream_bubble
        if bubble is None:
            self._stream_bubble = self.add_bubble(text, "assistant")
        else:
            bubble.text = text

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

    def open_settings(self):
        ids = self.settings_screen.ids
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.api_key.text = self.settings.get("api_key", "")
        ids.api_key.password = True
        ids.toggle_key_btn.text = "Pokaż"
        ids.language.text = self.settings.get("language", DEFAULT_SETTINGS["language"])
        ids.response_length.text = self.settings.get(
            "response_length", DEFAULT_SETTINGS["response_length"]
        )
        ids.creativity.text = self.settings.get("creativity", DEFAULT_SETTINGS["creativity"])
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
        ids.build_info.text = (
            "NEXUS AI v{} · pakiet app.nexusai\n"
            "Local Instant Brain · pinezki · paszport odpowiedzi · strażnik quoty\n"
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
            "streaming_enabled",
            "show_provenance",
            "show_suggestions",
            "context_messages",
            "memory_note",
            "quota_guard",
            "pinned_facts",
        ):
            self.settings[key] = DEFAULT_SETTINGS[key]
        self.persist()
        self.open_settings()
        self.settings_screen.connection_status = "Przywrócono domyślne preferencje AI."

    def save_settings(self, stay=False):
        ids = self.settings_screen.ids
        name = ids.assistant_name.text.strip()[:32] or "NEXUS"
        url = ids.api_url.text.strip().rstrip("/")
        if not url.startswith(("http://", "https://")):
            self.popup("Nieprawidłowy adres", "Adres serwera musi zaczynać się od http:// lub https://.")
            return
        if url.startswith("http://") and not any(
            host in url for host in ("10.0.2.2", "10.0.3.2", "127.0.0.1", "localhost")
        ):
            self.popup(
                "Uwaga HTTP",
                "Produkcja wymaga HTTPS. Cleartext jest dozwolony tylko dla emulatora/localhost.",
            )
        context = ids.context_messages.text.strip()
        if context not in ("8", "12", "16", "20"):
            context = "16"
        self.settings.update({
            "assistant_name": name,
            "personality": ids.personality.text,
            "custom_instructions": ids.custom_instructions.text.strip()[:2000],
            "api_url": url,
            "api_key": ids.api_key.text.strip()[:256],
            "language": ids.language.text if ids.language.text in _LANGUAGE_HINTS else "Polski",
            "response_length": (
                ids.response_length.text
                if ids.response_length.text in _LENGTH_HINTS
                else "Normalna"
            ),
            "creativity": (
                ids.creativity.text if ids.creativity.text in _CREATIVITY_HINTS else "Zbalansowana"
            ),
            "context_messages": context,
            "streaming_enabled": self._spinner_bool(ids.streaming_enabled.text, True),
            "show_provenance": self._spinner_bool(ids.show_provenance.text, True),
            "show_suggestions": self._spinner_bool(ids.show_suggestions.text, True),
            "memory_note": ids.memory_note.text.strip()[:500]
            or DEFAULT_SETTINGS["memory_note"],
            "pinned_facts": ids.pinned_facts.text.strip()[:2000],
            "quota_guard": self._spinner_bool(ids.quota_guard.text, True),
        })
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
        if not url.startswith(("http://", "https://")):
            self.settings_screen.connection_status = "Status: nieprawidłowy adres URL"
            return
        self.settings_screen.connection_status = "Status: sprawdzam…"
        key = ids.api_key.text.strip()

        def _run():
            headers = {}
            if key:
                headers["X-Nexus-Api-Key"] = key
            try:
                response = requests.get(
                    url + "/health",
                    headers=headers,
                    timeout=HEALTH_WAKE_TIMEOUT_SECONDS,
                    allow_redirects=False,
                )
                if response.status_code >= 400:
                    text = "Status: HTTP {} — sprawdź URL / klucz".format(response.status_code)
                    link = "Połączenie: błąd {}".format(response.status_code)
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
                    text = (
                        "Status: OK · engine={} · local_brain={} · cooling={}"
                    ).format(
                        payload.get("engine", "?"),
                        "tak" if local else "nie",
                        cooling,
                    )
                    link = "Połączenie: online"
                    self._backend_awake = True
            except requests.RequestException as exc:
                text = "Status: brak odpowiedzi ({})".format(type(exc).__name__)
                link = "Połączenie: offline"
            Clock.schedule_once(
                lambda _dt, t=text, l=link: self._apply_test_connection(t, l),
                0,
            )

        threading.Thread(target=_run, daemon=True).start()

    def _apply_test_connection(self, status_text, link):
        self.settings_screen.connection_status = status_text
        self.chat_screen.link_text = link
        self.chat_screen.status_text = status_text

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
        popup = Popup(title="Potwierdź", content=content, size_hint=(0.88, 0.32))
        yes = Button(text="Usuń wszystko", background_normal="", background_color=C_ACCENT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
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
        popup = Popup(title="Strażnik quoty", content=content, size_hint=(0.9, 0.34))
        yes = Button(text="Wyślij mimo to", background_normal="", background_color=C_ACCENT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)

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
        local = try_local_answer(
            message,
            assistant_name=self.settings.get("assistant_name", "NEXUS"),
            app_version=__version__,
        )
        if local is not None and (local.get("answer") or "").strip():
            answer = local["answer"].strip()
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
            self._record_passport(
                path="local_instant",
                provenance=provenance,
                latency_ms=(time.monotonic() - started) * 1000,
                message_preview=message,
            )
            self.chat_screen.status_text = "Local Instant Brain"
            self.chat_screen.ids.scroll.scroll_y = 0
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
        headers = {"Accept": "text/event-stream"}
        api_key = (self.settings.get("api_key") or "").strip()
        if api_key:
            headers["X-Nexus-Api-Key"] = api_key
        return headers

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
        return {
            "message": message,
            "history": clean_history,
            "assistant_name": self.settings.get("assistant_name", "NEXUS"),
            "personality": self.settings.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": self._compose_instructions(),
        }

    def _request_reply(self, message):
        base = (self.settings.get("api_url") or "").rstrip("/")
        if not base:
            error = "Brak adresu backendu. Ustaw HTTPS w Ustawieniach."
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
            return
        if self._cancel_event.is_set():
            return
        payload = self._chat_payload(message)
        headers = self._auth_headers()
        try:
            answer = None
            if self.settings.get("streaming_enabled", True):
                answer = self._request_stream(base, payload, headers)
            if self._cancel_event.is_set():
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
            return None
        if response.status_code >= 400:
            response.raise_for_status()

        self._stream_response = response
        Clock.schedule_once(lambda _dt: self._begin_stream_bubble(), 0)

        event_name = "message"
        data_lines = []
        final_reply = ""
        assembled = []

        def handle_event(name, raw):
            nonlocal final_reply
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
            for raw_line in response.iter_lines(decode_unicode=True):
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

        return final_reply or "".join(assembled).strip() or None

    def _show_reply(self, answer):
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
        self.chat_screen.ids.scroll.scroll_y = 0

    def _show_error(self, message):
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
        popup = Popup(title="Potwierdź", content=content, size_hint=(0.85, 0.3))
        yes = Button(text="Wyczyść", background_normal="", background_color=C_ACCENT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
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
        Popup(title=title, content=Label(text=message, color=C_TEXT), size_hint=(0.85, 0.3)).open()


if __name__ == "__main__":
    NexusApp().run()
