__version__ = "0.4.4"

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests
from kivy.app import App
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager
from kivy.uix.widget import Widget

# Soft keyboard must push the layout up on Android — never cover the composer.
Window.softinput_mode = "pan"
Window.clearcolor = (0, 0, 0, 1)

PHONE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = PHONE_DIR / "assets"
ORB_ASSET = str(ASSETS_DIR / "nexus_orb.png")
WASH_ASSET = str(ASSETS_DIR / "nexus_void_wash.png")

APP_DIR = Path(os.environ.get("NEXUS_DATA_DIR", str(Path.home() / ".nexus_ai")))
APP_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = APP_DIR / "settings.json"
CONVERSATIONS_FILE = APP_DIR / "conversations.json"

CHAT_TIMEOUT_SECONDS = 120
HISTORY_SEND_LIMIT = 16

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    # Emulator: 10.0.2.2 (allowed by network_security_config). Production: HTTPS Render URL.
    "api_url": "http://10.0.2.2:8000",
    "api_key": "",
    "active_conversation_id": "",
    "reduce_animations": False,
    "show_avatar": True,
    "work_mode": "auto",
}

# Moodboard: fiolet / czerń void — czerń dominuje, fiolet tylko w orbie i akcentach.
C_BG = (0.0, 0.0, 0.0, 1)
C_PANEL = (0.04, 0.03, 0.06, 1)
C_SURFACE = (0.07, 0.05, 0.11, 1)
C_VIOLET_DEEP = (0.14, 0.06, 0.24, 1)
C_ACCENT = (0.72, 0.42, 1.0, 1)
C_ACCENT_SOFT = (0.82, 0.62, 1.0, 1)
C_ASSIST = (0.10, 0.05, 0.18, 0.82)
C_USER = (0.06, 0.045, 0.09, 0.95)
C_TEXT = (0.96, 0.94, 0.98, 1)
C_MUTED = (0.55, 0.52, 0.60, 1)
C_ONLINE = (0.82, 0.62, 1.0, 1)
C_OFFLINE = (0.52, 0.50, 0.58, 0.65)
C_BORDER = (0.72, 0.42, 1.0, 0.16)
C_WARN = (0.72, 0.56, 0.32, 0.8)

KV = r"""
#:import dp kivy.metrics.dp
#:import C_BG __main__.C_BG
#:import C_PANEL __main__.C_PANEL
#:import C_SURFACE __main__.C_SURFACE
#:import C_VIOLET_DEEP __main__.C_VIOLET_DEEP
#:import C_ASSIST __main__.C_ASSIST
#:import C_USER __main__.C_USER
#:import C_ACCENT __main__.C_ACCENT
#:import C_ACCENT_SOFT __main__.C_ACCENT_SOFT
#:import C_TEXT __main__.C_TEXT
#:import C_MUTED __main__.C_MUTED
#:import C_BORDER __main__.C_BORDER
#:import ORB_ASSET __main__.ORB_ASSET
#:import WASH_ASSET __main__.WASH_ASSET

<NeonPanel@BoxLayout>:
    canvas.before:
        Color:
            rgba: C_PANEL
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]

<NeonField>:
    size_hint_y: 1
    TextInput:
        id: field
        hint_text: "Napisz wiadomość..."
        hint_text_color: C_MUTED
        multiline: False
        foreground_color: C_TEXT
        cursor_color: C_ACCENT_SOFT
        background_color: (0, 0, 0, 0)
        background_normal: ""
        background_active: ""
        padding: dp(4), dp(16)
        on_text_validate: app.send_message()

<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(18)
    text_size: self.width - dp(24), None
    padding: dp(12), dp(10)
    halign: "left"
    valign: "middle"
    color: C_TEXT
    opacity: 0
    markup: True
    canvas.before:
        Color:
            rgba: C_USER if self.role == "user" else (0, 0, 0, 0)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]

<SplashScreen>:
    name: "splash"
    QuietBackdrop:
        id: backdrop
        intensity: 0.9
    BoxLayout:
        orientation: "vertical"
        padding: dp(28)
        spacing: dp(4)
        Widget:
            size_hint_y: 0.18
        NexusOrb:
            id: mark
            size_hint: None, None
            size: dp(168), dp(168)
            pos_hint: {"center_x": 0.5}
            state: "idle"
        Label:
            id: brand
            text: "NEXUS"
            font_size: "36sp"
            bold: True
            color: C_TEXT
            size_hint_y: None
            height: dp(44)
            opacity: 0
        Label:
            id: tagline
            text: "Osobisty asystent AI"
            color: C_MUTED
            font_size: "13sp"
            size_hint_y: None
            height: dp(22)
            opacity: 0
        Label:
            id: init_status
            text: ""
            color: C_MUTED
            font_size: "12sp"
            size_hint_y: None
            height: dp(20)
            opacity: 0
        Label:
            id: version_label
            text: ""
            color: C_MUTED
            font_size: "11sp"
            size_hint_y: None
            height: dp(18)
            opacity: 0
        Widget:
            size_hint_y: 0.34

<ChatScreen>:
    name: "chat"
    status_text: "Gotowy"
    link_status: "Brak łącza"
    model_label: ""
    models_expanded: False
    QuietBackdrop:
        intensity: 0.45
    BoxLayout:
        orientation: "vertical"
        padding: dp(12), dp(10), dp(12), dp(10)
        spacing: dp(6)
        # Top bar — like a chat app header
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            NexusOrb:
                id: avatar
                size_hint_x: None
                width: dp(36) if app.settings.get("show_avatar", True) else 0
                opacity: 1 if app.settings.get("show_avatar", True) else 0
            BoxLayout:
                orientation: "vertical"
                size_hint_x: None
                width: dp(120)
                Label:
                    text: "NEXUS"
                    bold: True
                    color: C_TEXT
                    font_size: "16sp"
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    id: avatar_state
                    text: "gotowy"
                    color: C_MUTED
                    font_size: "11sp"
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            Label:
                id: link_badge
                text: root.link_status
                size_hint_x: None
                width: dp(78)
                font_size: "10sp"
                color: C_ACCENT_SOFT if root.link_status == "Połączono" else C_MUTED
                valign: "middle"
                halign: "left"
                text_size: self.size
            Widget:
            Button:
                text: "Nowa"
                size_hint_x: None
                width: dp(52)
                font_size: "12sp"
                background_normal: ""
                background_color: (0, 0, 0, 0)
                color: C_MUTED
                on_release: app.new_conversation()
            Button:
                text: "Hist."
                size_hint_x: None
                width: dp(48)
                font_size: "12sp"
                background_normal: ""
                background_color: (0, 0, 0, 0)
                color: C_MUTED
                on_release: app.open_history()
            Button:
                text: "Ustawienia"
                size_hint_x: None
                width: dp(78)
                font_size: "12sp"
                background_normal: ""
                background_color: (0, 0, 0, 0)
                color: C_MUTED
                on_release: app.open_settings()
        BoxLayout:
            size_hint_y: None
            height: dp(28)
            spacing: dp(6)
            Button:
                text: "Modele ▾" if not root.models_expanded else "Modele ▴"
                size_hint_x: None
                width: dp(90)
                background_normal: ""
                background_color: C_PANEL
                color: C_MUTED
                font_size: "11sp"
                on_release: app.toggle_models_panel()
            Label:
                id: model_chip
                text: root.model_label
                color: C_MUTED
                font_size: "11sp"
                halign: "left"
                valign: "middle"
                text_size: self.size
            Label:
                text: root.status_text
                color: C_MUTED
                font_size: "11sp"
                halign: "right"
                valign: "middle"
                text_size: self.size
        ScrollView:
            id: models_scroll
            size_hint_y: None
            height: dp(100) if root.models_expanded else 0
            opacity: 1 if root.models_expanded else 0
            do_scroll_x: False
            bar_width: dp(2)
            bar_color: C_ACCENT
            canvas.before:
                Color:
                    rgba: C_PANEL if root.models_expanded else (0, 0, 0, 0)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(12)]
            BoxLayout:
                id: models_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(4)
                padding: dp(8)
        # Conversation — main focus
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(2)
            bar_color: C_ACCENT
            scroll_type: ['bars', 'content']
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(14)
                padding: dp(4), dp(8)
        # Composer — sticky bottom chat bar
        BoxLayout:
            size_hint_y: None
            height: dp(56)
            spacing: dp(8)
            canvas.before:
                Color:
                    rgba: C_SURFACE
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(28)]
            Button:
                id: voice_btn
                text: "+"
                size_hint_x: None
                width: dp(44)
                font_size: "18sp"
                background_normal: ""
                background_color: (0, 0, 0, 0)
                color: C_MUTED
                on_release: app.voice_placeholder()
            NeonField:
                id: message_field
            Button:
                id: cancel_btn
                text: "Stop"
                size_hint_x: None
                width: dp(52)
                font_size: "11sp"
                background_normal: ""
                background_color: (0, 0, 0, 0)
                color: C_MUTED
                disabled: True
                opacity: 0.35
                on_release: app.cancel_generation()
            Button:
                text: "Send"
                size_hint_x: None
                width: dp(58)
                font_size: "12sp"
                background_normal: ""
                background_color: C_ACCENT
                color: C_TEXT
                on_release: app.send_message()

<HistoryScreen>:
    name: "history"
    QuietBackdrop:
        intensity: 0.28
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
                font_size: "18sp"
            Button:
                text: "Nowa"
                size_hint_x: None
                width: dp(72)
                background_normal: ""
                background_color: C_VIOLET_DEEP
                color: C_ACCENT_SOFT
                on_release: app.new_conversation()
            Button:
                text: "Wróć"
                size_hint_x: None
                width: dp(80)
                background_normal: ""
                background_color: C_PANEL
                color: C_TEXT
                on_release: app.open_chat()
        ScrollView:
            do_scroll_x: False
            bar_width: dp(2)
            bar_color: C_ACCENT
            BoxLayout:
                id: conversation_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(6)

<SettingsScreen>:
    name: "settings"
    QuietBackdrop:
        intensity: 0.28
    ScrollView:
        do_scroll_x: False
        bar_width: dp(2)
        bar_color: C_ACCENT
        BoxLayout:
            orientation: "vertical"
            padding: dp(14)
            spacing: dp(8)
            size_hint_y: None
            height: self.minimum_height
            Label:
                text: "Ustawienia"
                size_hint_y: None
                height: dp(34)
                bold: True
                color: C_TEXT
                font_size: "18sp"
            Label:
                id: build_info
                text: ""
                size_hint_y: None
                height: dp(22)
                color: C_MUTED
                font_size: "12sp"
            Label:
                text: "Imię asystenta"
                size_hint_y: None
                height: dp(18)
                color: C_MUTED
            TextInput:
                id: assistant_name
                multiline: False
                size_hint_y: None
                height: dp(40)
                foreground_color: C_TEXT
                cursor_color: C_ACCENT
                background_color: C_PANEL
            Label:
                text: "Osobowość"
                size_hint_y: None
                height: dp(18)
                color: C_MUTED
            Spinner:
                id: personality
                text: "Przyjazny i konkretny"
                values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
                size_hint_y: None
                height: dp(40)
                background_normal: ""
                background_color: C_PANEL
                color: C_TEXT
            Label:
                text: "Tryb pracy NEXUS"
                size_hint_y: None
                height: dp(18)
                color: C_MUTED
            Spinner:
                id: work_mode
                text: "auto"
                values: ("auto", "balanced", "fast", "deep")
                size_hint_y: None
                height: dp(40)
                background_normal: ""
                background_color: C_PANEL
                color: C_TEXT
            Label:
                text: "Własne instrukcje"
                size_hint_y: None
                height: dp(18)
                color: C_MUTED
            TextInput:
                id: custom_instructions
                size_hint_y: None
                height: dp(90)
                foreground_color: C_TEXT
                cursor_color: C_ACCENT
                background_color: C_PANEL
            Label:
                text: "Adres backendu (HTTPS w produkcji)"
                size_hint_y: None
                height: dp(18)
                color: C_MUTED
            TextInput:
                id: api_url
                multiline: False
                size_hint_y: None
                height: dp(40)
                foreground_color: C_TEXT
                cursor_color: C_ACCENT
                background_color: C_PANEL
            Label:
                text: "Opcjonalny klucz dostępu (NEXUS_API_KEY)"
                size_hint_y: None
                height: dp(18)
                color: C_MUTED
            TextInput:
                id: api_key
                multiline: False
                password: True
                size_hint_y: None
                height: dp(40)
                foreground_color: C_TEXT
                cursor_color: C_ACCENT
                background_color: C_PANEL
            Label:
                text: "Wygląd"
                size_hint_y: None
                height: dp(18)
                color: C_MUTED
            BoxLayout:
                size_hint_y: None
                height: dp(40)
                spacing: dp(8)
                Button:
                    id: anim_toggle
                    text: "Animacje: ON"
                    background_normal: ""
                    background_color: C_VIOLET_DEEP
                    color: C_TEXT
                    on_release: app.toggle_reduce_animations()
                Button:
                    id: avatar_toggle
                    text: "Orb: ON"
                    background_normal: ""
                    background_color: C_VIOLET_DEEP
                    color: C_TEXT
                    on_release: app.toggle_avatar()
            Button:
                text: "Diagnostyka systemu"
                size_hint_y: None
                height: dp(42)
                background_normal: ""
                background_color: C_PANEL
                color: C_ACCENT_SOFT
                on_release: app.run_diagnostics()
            Label:
                id: diag_out
                text: ""
                size_hint_y: None
                height: self.texture_size[1] + dp(8)
                text_size: self.width, None
                color: C_MUTED
                font_size: "11sp"
            Label:
                text: "Klucze Groq/Cloudflare tylko na serwerze — nigdy w APK."
                size_hint_y: None
                height: dp(28)
                color: C_MUTED
                font_size: "11sp"
            BoxLayout:
                size_hint_y: None
                height: dp(46)
                spacing: dp(8)
                Button:
                    text: "Zapisz"
                    background_normal: ""
                    background_color: C_ACCENT
                    color: C_TEXT
                    on_release: app.save_settings()
                Button:
                    text: "Czat"
                    background_normal: ""
                    background_color: C_PANEL
                    color: C_TEXT
                    on_release: app.open_chat()
            Button:
                text: "Wyczyść aktywną rozmowę"
                size_hint_y: None
                height: dp(42)
                background_normal: ""
                background_color: C_VIOLET_DEEP
                color: C_TEXT
                on_release: app.confirm_clear_history()
"""


class NeonField(BoxLayout):
    """Composer shell with a quiet violet edge."""

    pass


class ChatBubble(Label):
    role = StringProperty("assistant")
    raw_text = StringProperty("")

    def __init__(self, **kwargs):
        raw = kwargs.pop("raw_text", kwargs.get("text", ""))
        kwargs["text"] = format_message_markup(raw)
        super().__init__(**kwargs)
        self.raw_text = raw
        self.bind(texture_size=self._fit_height, width=self._fit_text)

    def _fit_text(self, *_args):
        pad = dp(24) if self.role == "user" else dp(8)
        self.text_size = (max(self.width - pad, 1), None)

    def _fit_height(self, *_args):
        pad_h = dp(20) if self.role == "user" else dp(8)
        self.height = self.texture_size[1] + pad_h

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and touch.is_double_tap:
            try:
                Clipboard.copy(self.raw_text or self.text)
                app = App.get_running_app()
                if app is not None and hasattr(app, "chat_screen"):
                    app.chat_screen.status_text = "Skopiowano"
            except Exception:
                pass
            return True
        return super().on_touch_down(touch)


_CODE_FENCE_RE = re.compile(r"```(?:\w+)?\n?(.*?)```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")


def format_message_markup(text):
    """Lightweight Markdown → Kivy markup. Escapes brackets first."""
    if not text:
        return ""
    safe = (
        str(text)
        .replace("&", "&amp;")
        .replace("[", "&bl;")
        .replace("]", "&br;")
    )

    def code_block(match):
        body = match.group(1).strip("\n")
        return "[color=#C084FC]{}[/color]".format(body)

    safe = _CODE_FENCE_RE.sub(code_block, safe)
    safe = _INLINE_CODE_RE.sub(r"[color=#C084FC]\1[/color]", safe)
    safe = _BOLD_RE.sub(r"[b]\1[/b]", safe)
    return safe.replace("&bl;", "[").replace("&br;", "]")


class QuietBackdrop(Widget):
    """Void black + soft photographic violet wash from the moodboard."""

    intensity = NumericProperty(0.5)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(0, 0, 0, 1)
            self._bg = Rectangle(pos=self.pos, size=self.size)
            self._wash_c = Color(1, 1, 1, 0.55)
            self._wash = Rectangle(pos=self.pos, size=self.size, source=WASH_ASSET)
        self.bind(pos=self._redraw, size=self._redraw, intensity=self._redraw)

    def _redraw(self, *_args):
        x, y = self.pos
        w, h = self.size
        self._bg.pos = (x, y)
        self._bg.size = (w, h)
        self._wash_c.a = 0.35 + 0.45 * float(self.intensity)
        # Wide atmospheric oval behind the content, like the reference photo.
        ww, wh = w * 1.35, h * 0.72
        self._wash.pos = (x + (w - ww) / 2, y + h * 0.18)
        self._wash.size = (ww, wh)


CyberBackdrop = QuietBackdrop


class NexusOrb(Widget):
    """Photographic soft energy orb (PNG corona) — moodboard match.

    States: idle | thinking | generating | error | offline
    """

    state = StringProperty("idle")
    pulse = NumericProperty(1.0)
    energy = NumericProperty(0.55)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._pulse_ev = None
        # Soft sprite + faint under-glow ellipse for depth.
        self._img = Image(
            source=ORB_ASSET,
            fit_mode="contain",
            opacity=0.95,
        )
        self.add_widget(self._img)
        with self.canvas.before:
            self._glow_c = Color(0.55, 0.25, 0.95, 0.22)
            self._glow = Ellipse(pos=self.pos, size=self.size)
        self.bind(
            pos=self._sync,
            size=self._sync,
            pulse=self._sync,
            energy=self._sync,
            state=self._on_state,
        )
        Clock.schedule_once(self._on_state, 0)

    def _on_state(self, *_args):
        state = self.state
        if state == "offline":
            self._img.color = (0.55, 0.55, 0.6, 0.45)
            self._glow_c.rgba = (0.4, 0.4, 0.45, 0.08)
            self.energy = 0.25
        elif state == "error":
            self._img.color = (1.0, 0.78, 0.45, 0.85)
            self._glow_c.rgba = (0.72, 0.56, 0.32, 0.18)
            self.energy = 0.4
        elif state == "generating":
            self._img.color = (1, 1, 1, 1)
            self._glow_c.rgba = (0.82, 0.55, 1.0, 0.32)
            self.energy = 0.92
        elif state == "thinking":
            self._img.color = (0.95, 0.88, 1.0, 0.95)
            self._glow_c.rgba = (0.7, 0.4, 1.0, 0.26)
            self.energy = 0.7
        else:
            self._img.color = (1, 1, 1, 0.92)
            self._glow_c.rgba = (0.55, 0.25, 0.95, 0.2)
            self.energy = 0.55
        self._sync()

    def _sync(self, *_args):
        scale = self.pulse
        # Orb sprite sits inside a larger soft glow footprint.
        side = min(self.width, self.height) * scale
        glow = side * (1.35 + 0.15 * float(self.energy))
        self._glow.pos = (self.center_x - glow / 2, self.center_y - glow / 2)
        self._glow.size = (glow, glow)
        self._img.size = (side, side)
        self._img.pos = (self.center_x - side / 2, self.center_y - side / 2)


# Backward-compatible alias used by older tests / docs.
NexusAvatar = NexusOrb
NexusMark = NexusOrb


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("Gotowy")
    link_status = StringProperty("Brak łącza")
    model_label = StringProperty("")
    models_expanded = BooleanProperty(False)


class HistoryScreen(Screen):
    pass


class SettingsScreen(Screen):
    pass


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default.copy() if isinstance(default, dict) else list(default)


def format_ts(ts):
    try:
        return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return "—"


class NexusApp(App):
    title = "NEXUS AI"

    def build(self):
        self.settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        for key, value in DEFAULT_SETTINGS.items():
            self.settings.setdefault(key, value)
        self.conversations = load_json(CONVERSATIONS_FILE, [])
        if not isinstance(self.conversations, list):
            self.conversations = []
        self.request_in_progress = False
        self._cancel_event = threading.Event()
        self._provider_snapshot = {}
        self._capabilities = {}
        self._orb_pulse_ev = None
        self._ensure_active_conversation()
        Builder.load_string(KV.replace("__main__", __name__))
        duration = 0.08 if self.settings.get("reduce_animations") else 0.26
        self.sm = ScreenManager(transition=FadeTransition(duration=duration))
        self.splash = SplashScreen()
        self.chat_screen = ChatScreen()
        self.history_screen = HistoryScreen()
        self.settings_screen = SettingsScreen()
        for screen in (self.splash, self.chat_screen, self.history_screen, self.settings_screen):
            self.sm.add_widget(screen)
        Clock.schedule_once(self._run_splash, 0.1)
        Clock.schedule_interval(self._poll_link_status, 20)
        return self.sm

    def _anim_allowed(self):
        return not bool(self.settings.get("reduce_animations"))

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

    def _message_input(self):
        return self.chat_screen.ids.message_field.ids.field

    def _set_avatar(self, state, label=None):
        """Drive the orb from real app phases. Never invent GENERATING."""
        if not self.settings.get("show_avatar", True):
            return
        # Normalize legacy names → orb states.
        mapping = {
            "idle": "idle",
            "listening": "thinking",
            "analyzing": "thinking",
            "thinking": "thinking",
            "generating": "generating",
            "error": "error",
            "offline": "offline",
        }
        orb_state = mapping.get(state, "idle")
        # If backend is down and we are idle, show offline orb.
        if orb_state == "idle" and self.chat_screen.link_status != "Połączono":
            orb_state = "offline"
        avatar = self.chat_screen.ids.avatar
        avatar.state = orb_state
        if label is not None:
            self.chat_screen.ids.avatar_state.text = label
        self._restart_orb_pulse(orb_state)

    def _restart_orb_pulse(self, state):
        if self._orb_pulse_ev is not None:
            try:
                self._orb_pulse_ev.cancel()
            except Exception:
                pass
            self._orb_pulse_ev = None
        Animation.cancel_all(self.chat_screen.ids.avatar, "pulse")
        avatar = self.chat_screen.ids.avatar
        if not self._anim_allowed() or state in ("offline", "error"):
            avatar.pulse = 1.0
            return
        # Slow void breathe — subtle scale only.
        amp = {"idle": 1.03, "thinking": 1.05, "generating": 1.07}.get(state, 1.03)
        period = {"idle": 4.4, "thinking": 3.4, "generating": 2.6}.get(state, 4.0)
        half = period / 2.0

        def tick(_dt):
            if not self._anim_allowed():
                avatar.pulse = 1.0
                return False
            target = amp if avatar.pulse < (1.0 + amp) / 2 else 1.0
            Animation(pulse=target, duration=half, t="in_out_sine").start(avatar)
            return True

        avatar.pulse = 1.0
        Animation(pulse=amp, duration=half, t="in_out_sine").start(avatar)
        self._orb_pulse_ev = Clock.schedule_interval(tick, period)

    def _run_splash(self, *_args):
        mark = self.splash.ids.mark
        brand = self.splash.ids.brand
        tagline = self.splash.ids.tagline
        init_status = self.splash.ids.init_status
        version = self.splash.ids.version_label
        version.text = "v{}".format(__version__)
        init_status.text = "Aktywacja..."
        mark.state = "idle"
        if self._anim_allowed():
            mark.pulse = 0.85
            mark.energy = 0.2
            Animation(pulse=1.06, energy=0.7, duration=0.7, t="out_quad").start(mark)
            Animation(opacity=1, duration=0.4).start(brand)
            Animation(opacity=1, duration=0.5).start(tagline)
            Animation(opacity=1, duration=0.45).start(init_status)
            Animation(opacity=1, duration=0.55).start(version)
            Clock.schedule_once(lambda _dt: setattr(init_status, "text", "Gotowy"), 0.65)
            Clock.schedule_once(lambda _dt: setattr(mark, "state", "thinking"), 0.35)
            Clock.schedule_once(lambda _dt: setattr(mark, "state", "idle"), 0.85)
        else:
            brand.opacity = tagline.opacity = init_status.opacity = version.opacity = 1
            mark.pulse = 1.0
            mark.energy = 0.55
            init_status.text = "Gotowy"
        Clock.schedule_once(lambda _dt: self._finish_splash(), 1.05)

    def _finish_splash(self):
        self.open_chat()
        self.render_history()
        self._set_avatar("idle", "gotowy")
        threading.Thread(target=self._refresh_backend_meta, daemon=True).start()

    def open_chat(self):
        self.sm.current = "chat"

    def open_history(self):
        container = self.history_screen.ids.conversation_list
        container.clear_widgets()
        for conv in self.conversations:
            title = conv.get("title") or "Rozmowa"
            count = len(conv.get("messages") or [])
            stamp = format_ts(conv.get("updated_at") or conv.get("created_at"))
            row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(6))
            btn = Button(
                text="{}  ·  {} msg\n{}".format(title[:42], count, stamp),
                background_normal="",
                background_color=C_PANEL,
                color=C_TEXT,
                halign="left",
                valign="middle",
            )
            btn.bind(size=lambda inst, _val: setattr(inst, "text_size", (inst.width - dp(12), None)))
            cid = conv.get("id")
            btn.bind(on_release=lambda _btn, conversation_id=cid: self.switch_conversation(conversation_id))
            delete = Button(
                text="✕",
                size_hint_x=None,
                width=dp(44),
                background_normal="",
                background_color=C_VIOLET_DEEP,
                color=C_ACCENT_SOFT,
            )
            delete.bind(on_release=lambda _btn, conversation_id=cid: self.confirm_delete_conversation(conversation_id))
            row.add_widget(btn)
            row.add_widget(delete)
            container.add_widget(row)
        self.sm.current = "history"

    def confirm_delete_conversation(self, conversation_id):
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(Label(text="Usunąć tę rozmowę?", color=C_TEXT))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        popup = Popup(title="Potwierdź", content=content, size_hint=(0.85, 0.3))
        yes = Button(text="Usuń", background_normal="", background_color=C_ACCENT)
        no = Button(text="Anuluj", background_normal="", background_color=C_PANEL)
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        yes.bind(on_release=lambda *_: self._delete_conversation(conversation_id, popup))
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _delete_conversation(self, conversation_id, popup):
        self.conversations = [c for c in self.conversations if c.get("id") != conversation_id]
        if self.active.get("id") == conversation_id:
            self.active = self._create_conversation(title="Nowa rozmowa")
        self.persist()
        popup.dismiss()
        self.open_history()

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
        messages = self.active.get("messages") or []
        if not messages:
            self.add_bubble(
                "Cześć, jestem {}. W czym mogę pomóc?".format(
                    self.settings.get("assistant_name", "NEXUS")
                ),
                "assistant",
            )
        else:
            for item in messages[-100:]:
                self.add_bubble(item["content"], item["role"], animate=False)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def add_bubble(self, text, role, animate=True):
        # AI-chat layout: assistant = open text column, user = right bubble.
        if role == "user":
            row = BoxLayout(size_hint_y=None, height=dp(1), spacing=dp(4), padding=(dp(2), 0))
            bubble = ChatBubble(text=text, raw_text=text, role=role, size_hint_x=0.78)
            spacer = Widget(size_hint_x=0.22)
            row.add_widget(spacer)
            row.add_widget(bubble)

            def sync_row_height(*_args):
                row.height = max(bubble.height, dp(28))

            bubble.bind(height=sync_row_height)
            sync_row_height()
            block = row
        else:
            block = BoxLayout(
                orientation="vertical",
                size_hint_y=None,
                height=dp(1),
                spacing=dp(2),
                padding=(dp(2), 0),
            )
            name = Label(
                text=self.settings.get("assistant_name", "NEXUS"),
                size_hint_y=None,
                height=dp(18),
                color=C_ACCENT_SOFT,
                font_size="11sp",
                bold=True,
                halign="left",
                valign="middle",
            )
            name.bind(size=lambda inst, _v: setattr(inst, "text_size", inst.size))
            bubble = ChatBubble(text=text, raw_text=text, role=role, size_hint_x=1)
            block.add_widget(name)
            block.add_widget(bubble)

            def sync_block_height(*_args):
                block.height = name.height + bubble.height + dp(4)

            bubble.bind(height=sync_block_height)
            sync_block_height()

        self.chat_screen.ids.messages.add_widget(block)
        if animate and self._anim_allowed():
            bubble.opacity = 0
            Animation(opacity=1, duration=0.18, t="out_quad").start(bubble)
        else:
            bubble.opacity = 1

    def open_settings(self):
        ids = self.settings_screen.ids
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.api_key.text = self.settings.get("api_key", "")
        ids.work_mode.text = self.settings.get("work_mode", "auto")
        ids.build_info.text = "NEXUS {} · void".format(__version__)
        ids.anim_toggle.text = "Animacje: OFF" if self.settings.get("reduce_animations") else "Animacje: ON"
        ids.avatar_toggle.text = "Orb: ON" if self.settings.get("show_avatar", True) else "Orb: OFF"
        ids.diag_out.text = ""
        self.sm.current = "settings"

    def toggle_reduce_animations(self):
        self.settings["reduce_animations"] = not bool(self.settings.get("reduce_animations"))
        self.persist()
        self.settings_screen.ids.anim_toggle.text = (
            "Animacje: OFF" if self.settings["reduce_animations"] else "Animacje: ON"
        )
        # Refresh orb breathing with new preference.
        current = self.chat_screen.ids.avatar.state if self.settings.get("show_avatar", True) else "idle"
        self._restart_orb_pulse(current)

    def toggle_avatar(self):
        self.settings["show_avatar"] = not bool(self.settings.get("show_avatar", True))
        self.persist()
        self.settings_screen.ids.avatar_toggle.text = (
            "Orb: ON" if self.settings["show_avatar"] else "Orb: OFF"
        )

    def voice_placeholder(self):
        self.chat_screen.status_text = "Głos — wkrótce"

    def save_settings(self):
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
        self.settings.update({
            "assistant_name": name,
            "personality": ids.personality.text,
            "custom_instructions": ids.custom_instructions.text.strip()[:2000],
            "api_url": url,
            "api_key": ids.api_key.text.strip()[:256],
            "work_mode": ids.work_mode.text.strip() or "auto",
        })
        self.persist()
        self.open_chat()
        self.chat_screen.status_text = "Ustawienia zapisane"
        threading.Thread(target=self._refresh_backend_meta, daemon=True).start()

    def run_diagnostics(self):
        self.settings_screen.ids.diag_out.text = "Pobieranie diagnostyki..."
        threading.Thread(target=self._diagnostics_worker, daemon=True).start()

    def _diagnostics_worker(self):
        base = (self.settings.get("api_url") or "").rstrip("/")
        headers = {}
        api_key = (self.settings.get("api_key") or "").strip()
        if api_key:
            headers["X-Nexus-Api-Key"] = api_key
        try:
            response = requests.get(base + "/diagnostics", headers=headers, timeout=20)
            if response.status_code == 404:
                health = requests.get(base + "/health", headers=headers, timeout=15)
                health.raise_for_status()
                payload = health.json()
                text = "health: {} · models_configured={} · streaming={}".format(
                    payload.get("status"),
                    payload.get("models_configured"),
                    payload.get("streaming"),
                )
            else:
                response.raise_for_status()
                payload = response.json()
                findings = payload.get("findings") or payload.get("report") or payload
                text = json.dumps(findings, ensure_ascii=False)[:700]
            if api_key:
                text = text.replace(api_key, "***")
        except Exception as exc:
            text = "Diagnostyka niedostępna: {}".format(exc)
        Clock.schedule_once(lambda _dt: setattr(self.settings_screen.ids.diag_out, "text", text), 0)

    def toggle_models_panel(self):
        self.chat_screen.models_expanded = not self.chat_screen.models_expanded
        if self.chat_screen.models_expanded:
            self._render_models_panel()
            threading.Thread(target=self._refresh_backend_meta, daemon=True).start()

    def _render_models_panel(self):
        container = self.chat_screen.ids.models_list
        container.clear_widgets()
        mode = self.settings.get("work_mode", "auto")
        header = Label(
            text="Tryb pracy: {}".format(mode),
            size_hint_y=None,
            height=dp(22),
            color=C_MUTED,
            font_size="11sp",
        )
        container.add_widget(header)
        providers = self._provider_snapshot or {}
        caps = self._capabilities or {}
        if not providers and not caps:
            if self.chat_screen.link_status == "Połączono":
                msg = "Połączono z backendem, brak szczegółów modeli."
            else:
                msg = "Brak połączenia z backendem."
            container.add_widget(Label(
                text=msg,
                size_hint_y=None,
                height=dp(36),
                color=C_MUTED,
                font_size="11sp",
            ))
            return
        if providers:
            for name, info in providers.items():
                open_breaker = bool(info.get("open"))
                status = "niedostępny" if open_breaker else "gotowy"
                color = C_MUTED if open_breaker else C_ACCENT_SOFT
                container.add_widget(Label(
                    text="• {} — {}".format(name, status),
                    size_hint_y=None,
                    height=dp(20),
                    color=color,
                    font_size="11sp",
                    halign="left",
                    text_size=(dp(280), None),
                ))
        else:
            flags = []
            for key in ("streaming", "local_answer_scoring", "circuit_breaker"):
                if key in caps:
                    flags.append("{}={}".format(key, caps.get(key)))
            container.add_widget(Label(
                text=" · ".join(flags) or "Backend odpowiada.",
                size_hint_y=None,
                height=dp(36),
                color=C_MUTED,
                font_size="11sp",
            ))

    def _poll_link_status(self, *_args):
        threading.Thread(target=self._refresh_backend_meta, daemon=True).start()

    def _refresh_backend_meta(self):
        base = (self.settings.get("api_url") or "").rstrip("/")
        headers = {}
        api_key = (self.settings.get("api_key") or "").strip()
        if api_key:
            headers["X-Nexus-Api-Key"] = api_key
        online = False
        providers = {}
        caps = {}
        try:
            health = requests.get(base + "/health", headers=headers, timeout=8)
            if health.status_code < 500:
                online = True
                payload = health.json() if health.headers.get("content-type", "").startswith("application/json") else {}
                providers = payload.get("provider_health") or {}
                if not payload.get("models_configured", True):
                    pass
            caps_resp = requests.get(base + "/capabilities", headers=headers, timeout=8)
            if caps_resp.status_code == 200:
                caps = caps_resp.json()
        except requests.RequestException:
            online = False
        self._provider_snapshot = providers if isinstance(providers, dict) else {}
        self._capabilities = caps if isinstance(caps, dict) else {}

        def apply(_dt):
            was_online = self.chat_screen.link_status == "Połączono"
            self.chat_screen.link_status = "Połączono" if online else "Brak łącza"
            # Active model chip — only from real capability/provider data.
            label = ""
            if online:
                if isinstance(caps, dict) and caps.get("active_model"):
                    label = str(caps.get("active_model"))[:28]
                elif providers:
                    ready = [n for n, info in providers.items() if not info.get("open")]
                    if ready:
                        label = ready[0][:28]
                mode = self.settings.get("work_mode") or "auto"
                if label:
                    label = "{} · {}".format(label, mode)
                else:
                    label = "tryb {}".format(mode)
            self.chat_screen.model_label = label
            if self.chat_screen.models_expanded:
                self._render_models_panel()
            # Reflect connectivity on orb when idle / not generating.
            if not self.request_in_progress:
                if online and not was_online:
                    self._set_avatar("idle", "gotowy")
                elif not online:
                    self._set_avatar("offline", "offline")

        Clock.schedule_once(apply, 0)

    def send_message(self):
        field = self._message_input()
        message = field.text.strip()
        if not message:
            return
        if self.request_in_progress:
            self.chat_screen.status_text = "Poczekaj na bieżącą odpowiedź NEXUS."
            return
        if len(message) > 4000:
            self.popup("Wiadomość za długa", "Maksymalna długość wiadomości to 4000 znaków.")
            return
        field.text = ""
        self.active.setdefault("messages", []).append({"role": "user", "content": message})
        if self.active.get("title") in ("", "Nowa rozmowa"):
            self.active["title"] = message[:48]
        self.active["updated_at"] = int(time.time())
        self.add_bubble(message, "user")
        self.persist()
        self.request_in_progress = True
        self._cancel_event.clear()
        self._set_cancel_enabled(True)
        self._set_avatar("thinking", "myśli")
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
        threading.Thread(target=self._request_reply, args=(message,), daemon=True).start()

    def _set_cancel_enabled(self, enabled):
        btn = self.chat_screen.ids.cancel_btn
        btn.disabled = not enabled
        btn.opacity = 1.0 if enabled else 0.45

    def cancel_generation(self):
        if not self.request_in_progress:
            return
        self._cancel_event.set()
        self.chat_screen.status_text = "Anulowano"
        self._set_avatar("idle", "gotowy")
        self.request_in_progress = False
        self._set_cancel_enabled(False)

    def _auth_headers(self):
        headers = {"Accept": "text/event-stream"}
        api_key = (self.settings.get("api_key") or "").strip()
        if api_key:
            headers["X-Nexus-Api-Key"] = api_key
        return headers

    def _chat_payload(self, message):
        history = (self.active.get("messages") or [])[-HISTORY_SEND_LIMIT:]
        return {
            "message": message,
            "history": history,
            "assistant_name": self.settings.get("assistant_name", "NEXUS"),
            "personality": self.settings.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": self.settings.get("custom_instructions", ""),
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
        Clock.schedule_once(lambda _dt: self._set_avatar("generating", "pisze"), 0)
        try:
            answer = self._request_stream(base, payload, headers)
            if self._cancel_event.is_set():
                return
            if not answer:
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
            error = "Nie udało się uzyskać odpowiedzi: {}".format(exc)
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)

    def _request_blocking(self, base, payload, headers):
        plain_headers = dict(headers)
        plain_headers.pop("Accept", None)
        response = requests.post(
            base + "/chat",
            json=payload,
            headers=plain_headers,
            timeout=CHAT_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json().get("reply", "").strip()

    def _request_stream(self, base, payload, headers):
        """Prefer SSE /chat/stream; return None to fall back to classic /chat."""
        try:
            response = requests.post(
                base + "/chat/stream",
                json=payload,
                headers=headers,
                timeout=CHAT_TIMEOUT_SECONDS,
                stream=True,
            )
        except requests.RequestException:
            return None
        if response.status_code in (404, 405):
            return None
        if response.status_code >= 400:
            response.raise_for_status()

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
                Clock.schedule_once(
                    lambda _dt, text=str(msg)[:80]: setattr(
                        self.chat_screen, "status_text", text
                    ),
                    0,
                )
            elif name == "delta":
                chunk = payload_obj.get("text") or ""
                if chunk:
                    assembled.append(chunk)
            elif name == "final":
                final_reply = (payload_obj.get("reply") or "").strip()
            elif name == "error":
                detail = payload_obj.get("detail") or "Błąd streamingu"
                raise ValueError(detail)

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

        return final_reply or "".join(assembled).strip() or None

    def _show_reply(self, answer):
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        self.active.setdefault("messages", []).append({"role": "assistant", "content": answer})
        self.active["updated_at"] = int(time.time())
        self.persist()
        self.add_bubble(answer, "assistant")
        self.chat_screen.status_text = "Gotowy"
        self._set_avatar("idle", "gotowy")
        self.chat_screen.ids.scroll.scroll_y = 0

    def _show_error(self, message):
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        self.chat_screen.status_text = message
        self._set_avatar("error", "błąd")
        self.chat_screen.link_status = "Brak łącza"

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
