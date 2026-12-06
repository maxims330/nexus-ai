__version__ = "0.3.1"

import json
import os
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import requests
from kivy.app import App
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager
from kivy.uix.widget import Widget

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

# Dark cyberpunk palette (hex → rgba).
C_BG = (0.020, 0.020, 0.027, 1)          # #050507
C_PANEL = (0.043, 0.043, 0.063, 1)       # #0B0B10
C_VIOLET_DEEP = (0.086, 0.051, 0.141, 1) # #160D24
C_ACCENT = (0.659, 0.333, 0.969, 1)      # #A855F7 neon violet
C_ACCENT_SOFT = (0.753, 0.518, 0.988, 1) # #C084FC
C_CYAN = (0.0, 0.898, 1.0, 1)            # #00E5FF
C_ASSIST = (0.086, 0.051, 0.141, 0.92)
C_USER = (0.055, 0.055, 0.078, 1)
C_TEXT = (0.957, 0.941, 0.980, 1)        # #F4F0FA
C_MUTED = (0.522, 0.502, 0.580, 1)       # #858094
C_ONLINE = (0.0, 0.898, 1.0, 1)
C_OFFLINE = (0.659, 0.333, 0.969, 0.55)
C_BORDER = (0.659, 0.333, 0.969, 0.35)

KV = r"""
#:import dp kivy.metrics.dp
#:import C_BG __main__.C_BG
#:import C_PANEL __main__.C_PANEL
#:import C_VIOLET_DEEP __main__.C_VIOLET_DEEP
#:import C_ASSIST __main__.C_ASSIST
#:import C_USER __main__.C_USER
#:import C_ACCENT __main__.C_ACCENT
#:import C_ACCENT_SOFT __main__.C_ACCENT_SOFT
#:import C_CYAN __main__.C_CYAN
#:import C_TEXT __main__.C_TEXT
#:import C_MUTED __main__.C_MUTED
#:import C_BORDER __main__.C_BORDER

<NeonPanel@BoxLayout>:
    canvas.before:
        Color:
            rgba: C_PANEL
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]
        Color:
            rgba: C_BORDER
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(10))
            width: 1

<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(22)
    text_size: self.width - dp(24), None
    padding: dp(12), dp(10)
    halign: "left"
    valign: "middle"
    color: C_TEXT
    opacity: 0
    canvas.before:
        Color:
            rgba: C_ASSIST if self.role == "assistant" else C_USER
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]
        Color:
            rgba: (C_ACCENT[0], C_ACCENT[1], C_ACCENT[2], 0.45) if self.role == "assistant" else (0, 0, 0, 0)
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(10))
            width: 1.1

<SplashScreen>:
    name: "splash"
    CyberBackdrop:
        id: backdrop
        animated: True
    ScanOverlay:
        id: scan
        size_hint: 1, 1
    BoxLayout:
        orientation: "vertical"
        padding: dp(28)
        spacing: dp(12)
        Widget:
            size_hint_y: 0.18
        Label:
            text: "◈  SYSTEM BOOT"
            color: C_CYAN
            font_size: "11sp"
            size_hint_y: None
            height: dp(18)
            opacity: 0
            id: boot_tag
        NexusMark:
            id: mark
            size_hint: None, None
            size: dp(120), dp(120)
            pos_hint: {"center_x": 0.5}
        Label:
            id: brand
            text: "NEXUS"
            font_size: "48sp"
            bold: True
            color: C_TEXT
            size_hint_y: None
            height: dp(56)
            opacity: 0
        Label:
            id: tagline
            text: "CYBERNETIC PERSONAL AI"
            color: C_ACCENT_SOFT
            font_size: "13sp"
            size_hint_y: None
            height: dp(24)
            opacity: 0
        Label:
            id: init_status
            text: "inicjalizacja rdzenia..."
            color: C_MUTED
            font_size: "12sp"
            size_hint_y: None
            height: dp(22)
            opacity: 0
        Label:
            id: version_label
            text: ""
            color: C_MUTED
            font_size: "12sp"
            size_hint_y: None
            height: dp(20)
            opacity: 0
        Widget:
            size_hint_y: 0.2

<ChatScreen>:
    name: "chat"
    status_text: "Gotowy"
    link_status: "OFFLINE"
    models_expanded: False
    CyberBackdrop:
        animated: False
    BoxLayout:
        orientation: "vertical"
        padding: dp(10)
        spacing: dp(6)
        BoxLayout:
            size_hint_y: None
            height: dp(46)
            spacing: dp(6)
            Label:
                text: "NEXUS"
                bold: True
                color: C_TEXT
                font_size: "20sp"
                size_hint_x: None
                width: dp(78)
                halign: "left"
                valign: "middle"
                text_size: self.size
            Label:
                id: link_badge
                text: root.link_status
                size_hint_x: None
                width: dp(78)
                font_size: "11sp"
                bold: True
                color: C_CYAN if root.link_status == "ONLINE" else C_MUTED
                valign: "middle"
                halign: "center"
                text_size: self.size
            Widget:
            Button:
                text: "Nowa"
                size_hint_x: None
                width: dp(64)
                background_normal: ""
                background_color: C_PANEL
                color: C_TEXT
                on_release: app.new_conversation()
            Button:
                text: "Historia"
                size_hint_x: None
                width: dp(78)
                background_normal: ""
                background_color: C_PANEL
                color: C_TEXT
                on_release: app.open_history()
            Button:
                text: "Ustawienia"
                size_hint_x: None
                width: dp(92)
                background_normal: ""
                background_color: C_PANEL
                color: C_TEXT
                on_release: app.open_settings()
        BoxLayout:
            size_hint_y: None
            height: dp(36) if app.settings.get("show_avatar", True) else 0
            opacity: 1 if app.settings.get("show_avatar", True) else 0
            spacing: dp(8)
            NexusAvatar:
                id: avatar
                size_hint_x: None
                width: dp(36)
            Label:
                id: avatar_state
                text: "bezczynność"
                color: C_MUTED
                font_size: "11sp"
                halign: "left"
                valign: "middle"
                text_size: self.size
            Button:
                text: "Modele ▾" if not root.models_expanded else "Modele ▴"
                size_hint_x: None
                width: dp(96)
                background_normal: ""
                background_color: C_VIOLET_DEEP
                color: C_ACCENT_SOFT
                font_size: "12sp"
                on_release: app.toggle_models_panel()
        ScrollView:
            id: models_scroll
            size_hint_y: None
            height: dp(108) if root.models_expanded else 0
            opacity: 1 if root.models_expanded else 0
            do_scroll_x: False
            bar_width: dp(2)
            BoxLayout:
                id: models_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(4)
                padding: dp(4)
        Label:
            text: root.status_text
            size_hint_y: None
            height: dp(20)
            color: C_MUTED
            font_size: "11sp"
            halign: "left"
            text_size: self.size
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: C_ACCENT
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: dp(2)
        BoxLayout:
            size_hint_y: None
            height: dp(52)
            spacing: dp(6)
            TextInput:
                id: message_input
                hint_text: "Napisz do NEXUS..."
                hint_text_color: C_MUTED
                multiline: False
                foreground_color: C_TEXT
                cursor_color: C_ACCENT
                background_color: C_PANEL
                padding: dp(12), dp(12)
                on_text_validate: app.send_message()
            Button:
                id: cancel_btn
                text: "Stop"
                size_hint_x: None
                width: dp(64)
                background_normal: ""
                background_color: C_VIOLET_DEEP
                color: C_ACCENT_SOFT
                disabled: True
                opacity: 0.45
                on_release: app.cancel_generation()
            Button:
                text: "Wyślij"
                size_hint_x: None
                width: dp(86)
                background_normal: ""
                background_color: C_ACCENT
                color: C_TEXT
                on_release: app.send_message()

<HistoryScreen>:
    name: "history"
    CyberBackdrop:
        animated: False
    BoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(8)
        BoxLayout:
            size_hint_y: None
            height: dp(44)
            Label:
                text: "ARCHIWUM ROZMÓW"
                bold: True
                color: C_TEXT
            Button:
                text: "Wróć"
                size_hint_x: None
                width: dp(80)
                background_normal: ""
                background_color: C_PANEL
                color: C_TEXT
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
    CyberBackdrop:
        animated: False
    ScrollView:
        do_scroll_x: False
        BoxLayout:
            orientation: "vertical"
            padding: dp(14)
            spacing: dp(8)
            size_hint_y: None
            height: self.minimum_height
            Label:
                text: "KONFIGURACJA SYSTEMU"
                size_hint_y: None
                height: dp(34)
                bold: True
                color: C_TEXT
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
                    text: "Avatar: ON"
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


class ChatBubble(Label):
    role = StringProperty("assistant")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(texture_size=self._fit_height, width=self._fit_text)

    def _fit_text(self, *_args):
        self.text_size = (max(self.width - dp(24), 1), None)

    def _fit_height(self, *_args):
        self.height = self.texture_size[1] + dp(22)


class CyberBackdrop(Widget):
    """Deep-black cybernetic grid + vignette for chat/splash screens."""

    animated = BooleanProperty(False)
    phase = NumericProperty(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._grid_lines = []
        self._diag = []
        with self.canvas.before:
            self._bg_c = Color(0.020, 0.020, 0.027, 1)
            self._bg = Rectangle(pos=self.pos, size=self.size)
            self._glow_c = Color(0.086, 0.051, 0.141, 0.55)
            self._glow = Ellipse(pos=self.pos, size=self.size)
            self._grid_c = Color(0.659, 0.333, 0.969, 0.07)
            for _ in range(28):
                line = Line(points=[0, 0, 0, 0], width=1)
                self._grid_lines.append(line)
            self._diag_c = Color(0.0, 0.898, 1.0, 0.04)
            for _ in range(6):
                line = Line(points=[0, 0, 0, 0], width=1)
                self._diag.append(line)
            self._frame_c = Color(0.659, 0.333, 0.969, 0.22)
            self._frame = Line(rectangle=(0, 0, 10, 10), width=1.2)
            self._scan_c = Color(0.659, 0.333, 0.969, 0.10)
            self._scan = Rectangle(pos=self.pos, size=(10, 2))
        self._tick = None
        self.bind(pos=self._redraw, size=self._redraw, phase=self._redraw, animated=self._on_animated)
        Clock.schedule_once(self._on_animated, 0)

    def _on_animated(self, *_args):
        if self._tick is not None:
            Clock.unschedule(self._tick)
            self._tick = None
        if self.animated:
            self._tick = Clock.schedule_interval(self._advance, 1 / 30.0)
        else:
            self.phase = 0

    def _advance(self, dt):
        self.phase = (self.phase + dt * 0.12) % 1.0

    def _redraw(self, *_args):
        x, y = self.pos
        w, h = self.size
        self._bg.pos = (x, y)
        self._bg.size = (w, h)
        # Soft violet bloom behind center / top
        gw, gh = w * 1.2, h * 0.7
        self._glow.pos = (x + (w - gw) / 2, y + h * 0.35)
        self._glow.size = (gw, gh)
        step = max(dp(28), min(w, h) / 14.0)
        idx = 0
        # vertical
        vx = x
        while vx <= x + w and idx < len(self._grid_lines):
            self._grid_lines[idx].points = [vx, y, vx, y + h]
            idx += 1
            vx += step
        # horizontal
        hy = y
        while hy <= y + h and idx < len(self._grid_lines):
            self._grid_lines[idx].points = [x, hy, x + w, hy]
            idx += 1
            hy += step
        while idx < len(self._grid_lines):
            self._grid_lines[idx].points = [0, 0, 0, 0]
            idx += 1
        for i, line in enumerate(self._diag):
            shift = (i * step * 2 + self.phase * w * 0.15) % (w + h)
            line.points = [x + shift - h, y, x + shift, y + h]
        inset = dp(8)
        self._frame.rectangle = (x + inset, y + inset, max(w - 2 * inset, 1), max(h - 2 * inset, 1))
        scan_y = y + (self.phase * h)
        self._scan.pos = (x, scan_y)
        self._scan.size = (w, dp(2))


class ScanOverlay(Widget):
    """Bright boot scan beam for splash only."""

    offset = NumericProperty(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            Color(0.659, 0.333, 0.969, 0.22)
            self._line = Rectangle(pos=self.pos, size=(self.width, dp(3)))
            Color(0.0, 0.898, 1.0, 0.12)
            self._glow = Rectangle(pos=self.pos, size=(self.width, dp(10)))
        self.bind(pos=self._sync, size=self._sync, offset=self._sync)

    def _sync(self, *_args):
        y = self.y + (self.offset % max(self.height, 1))
        self._line.pos = (self.x, y)
        self._line.size = (self.width, dp(3))
        self._glow.pos = (self.x, y - dp(4))
        self._glow.size = (self.width, dp(12))


class NexusMark(Widget):
    pulse = NumericProperty(1.0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            self._glow = Color(0.659, 0.333, 0.969, 0.35)
            self._outer = Ellipse(pos=self.pos, size=self.size)
            Color(0.020, 0.020, 0.027, 1)
            self._inner = Ellipse(pos=self.pos, size=self.size)
            self._core = Color(0.0, 0.898, 1.0, 0.85)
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
        dw = min(ow, oh) * 0.22
        self._dot.pos = (self.center_x - dw / 2, self.center_y - dw / 2)
        self._dot.size = (dw, dw)


class NexusAvatar(Widget):
    """Compact holographic avatar with discrete visual states."""

    state = StringProperty("idle")
    pulse = NumericProperty(1.0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas:
            self._ring_c = Color(0.659, 0.333, 0.969, 0.8)
            self._ring = Ellipse(pos=self.pos, size=self.size)
            Color(0.020, 0.020, 0.027, 1)
            self._core = Ellipse(pos=self.pos, size=self.size)
            self._eye_c = Color(0.0, 0.898, 1.0, 0.9)
            self._eye = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync, pulse=self._sync, state=self._on_state)

    def _on_state(self, *_args):
        mapping = {
            "idle": (0.659, 0.333, 0.969, 0.7),
            "listening": (0.753, 0.518, 0.988, 0.9),
            "analyzing": (0.659, 0.333, 0.969, 1.0),
            "generating": (0.0, 0.898, 1.0, 0.95),
            "error": (0.659, 0.333, 0.969, 0.35),
        }
        self._ring_c.rgba = mapping.get(self.state, mapping["idle"])
        self._eye_c.rgba = (0.0, 0.898, 1.0, 0.95) if self.state != "error" else (0.522, 0.502, 0.580, 0.7)

    def _sync(self, *_args):
        w, h = self.size
        scale = self.pulse
        ow, oh = w * scale, h * scale
        ox = self.x + (w - ow) / 2
        oy = self.y + (h - oh) / 2
        self._ring.pos = (ox, oy)
        self._ring.size = (ow, oh)
        inset = min(ow, oh) * 0.2
        self._core.pos = (ox + inset, oy + inset)
        self._core.size = (ow - 2 * inset, oh - 2 * inset)
        dw = min(ow, oh) * 0.18
        self._eye.pos = (self.center_x - dw / 2, self.center_y - dw / 2)
        self._eye.size = (dw, dw)


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("Gotowy")
    link_status = StringProperty("OFFLINE")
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
        self._ensure_active_conversation()
        Builder.load_string(KV.replace("__main__", __name__))
        duration = 0.08 if self.settings.get("reduce_animations") else 0.28
        self.sm = ScreenManager(transition=FadeTransition(duration=duration))
        self.splash = SplashScreen()
        self.chat_screen = ChatScreen()
        self.history_screen = HistoryScreen()
        self.settings_screen = SettingsScreen()
        for screen in (self.splash, self.chat_screen, self.history_screen, self.settings_screen):
            self.sm.add_widget(screen)
        Clock.schedule_once(self._run_splash, 0.12)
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

    def _set_avatar(self, state, label=None):
        if not self.settings.get("show_avatar", True):
            return
        avatar = self.chat_screen.ids.avatar
        avatar.state = state
        if label is not None:
            self.chat_screen.ids.avatar_state.text = label
        if self._anim_allowed() and state in ("analyzing", "generating", "listening"):
            Animation(pulse=1.12, duration=0.35, t="in_out_sine").start(avatar)
        else:
            avatar.pulse = 1.0

    def _run_splash(self, *_args):
        mark = self.splash.ids.mark
        brand = self.splash.ids.brand
        tagline = self.splash.ids.tagline
        init_status = self.splash.ids.init_status
        version = self.splash.ids.version_label
        scan = self.splash.ids.scan
        boot_tag = self.splash.ids.boot_tag
        version.text = "BUILD {} · SECURE CHANNEL".format(__version__)
        steps = [
            (0.0, "inicjalizacja rdzenia neuralnego..."),
            (0.3, "kalibracja warstwy HUD..."),
            (0.6, "nawiązywanie łącza z backendem..."),
            (0.95, "NEXUS gotowy"),
        ]
        if self._anim_allowed():
            Animation(pulse=1.18, duration=0.55, t="out_quad").start(mark)
            Animation(opacity=1, duration=0.35).start(boot_tag)
            Animation(opacity=1, duration=0.45).start(brand)
            Animation(opacity=1, duration=0.55).start(tagline)
            Animation(opacity=1, duration=0.45).start(init_status)
            Animation(opacity=1, duration=0.55).start(version)
            Animation(offset=max(scan.height, 480), duration=1.25, t="linear").start(scan)
        else:
            boot_tag.opacity = brand.opacity = tagline.opacity = init_status.opacity = version.opacity = 1
            mark.pulse = 1.0
        for delay, text in steps:
            Clock.schedule_once(lambda _dt, t=text: setattr(init_status, "text", t), delay)
        Clock.schedule_once(lambda _dt: self._finish_splash(), 1.4)

    def _finish_splash(self):
        self.open_chat()
        self.render_history()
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
            row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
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
                "System NEXUS online. Jestem {}, gotowy do działania.".format(
                    self.settings.get("assistant_name", "NEXUS")
                ),
                "assistant",
            )
        else:
            for item in messages[-100:]:
                self.add_bubble(item["content"], item["role"], animate=False)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def add_bubble(self, text, role, animate=True):
        # Chat-style alignment: assistant left, user right.
        row = BoxLayout(size_hint_y=None, height=dp(1), spacing=dp(4), padding=(dp(2), 0))
        bubble = ChatBubble(text=text, role=role, size_hint_x=0.82)
        spacer = Widget(size_hint_x=0.18)
        if role == "user":
            row.add_widget(spacer)
            row.add_widget(bubble)
        else:
            row.add_widget(bubble)
            row.add_widget(spacer)

        def sync_row_height(*_args):
            row.height = max(bubble.height, dp(28))

        bubble.bind(height=sync_row_height)
        sync_row_height()
        self.chat_screen.ids.messages.add_widget(row)
        if animate and self._anim_allowed():
            bubble.opacity = 0
            Animation(opacity=1, duration=0.22, t="out_quad").start(bubble)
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
        ids.build_info.text = "NEXUS UI {} · dark cyberpunk".format(__version__)
        ids.anim_toggle.text = "Animacje: OFF" if self.settings.get("reduce_animations") else "Animacje: ON"
        ids.avatar_toggle.text = "Avatar: ON" if self.settings.get("show_avatar", True) else "Avatar: OFF"
        ids.diag_out.text = ""
        self.sm.current = "settings"

    def toggle_reduce_animations(self):
        self.settings["reduce_animations"] = not bool(self.settings.get("reduce_animations"))
        self.persist()
        self.settings_screen.ids.anim_toggle.text = (
            "Animacje: OFF" if self.settings["reduce_animations"] else "Animacje: ON"
        )

    def toggle_avatar(self):
        self.settings["show_avatar"] = not bool(self.settings.get("show_avatar", True))
        self.persist()
        self.settings_screen.ids.avatar_toggle.text = (
            "Avatar: ON" if self.settings["show_avatar"] else "Avatar: OFF"
        )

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
            # Never echo api keys if somehow present.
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
            text="Tryb: {}  ·  dane z /health + /capabilities".format(mode),
            size_hint_y=None,
            height=dp(22),
            color=C_MUTED,
            font_size="11sp",
        )
        container.add_widget(header)
        providers = self._provider_snapshot or {}
        caps = self._capabilities or {}
        if not providers and not caps:
            if self.chat_screen.link_status == "ONLINE":
                msg = "Backend ONLINE — odpowiedź bez provider_health/capabilities."
            else:
                msg = "Brak danych z backendu (OFFLINE lub brak konfiguracji)."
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
                status = "CIRCUIT OPEN" if open_breaker else "READY"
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
            # capabilities-only honesty when provider_health empty
            flags = []
            for key in ("streaming", "local_answer_scoring", "circuit_breaker", "ghost_hand"):
                if key in caps:
                    flags.append("{}={}".format(key, caps.get(key)))
            container.add_widget(Label(
                text=" · ".join(flags) or "capabilities OK",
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
                    # Reachable but not ready — still show as ONLINE host, note in status later.
                    pass
            caps_resp = requests.get(base + "/capabilities", headers=headers, timeout=8)
            if caps_resp.status_code == 200:
                caps = caps_resp.json()
        except requests.RequestException:
            online = False
        self._provider_snapshot = providers if isinstance(providers, dict) else {}
        self._capabilities = caps if isinstance(caps, dict) else {}

        def apply(_dt):
            self.chat_screen.link_status = "ONLINE" if online else "OFFLINE"
            if self.chat_screen.models_expanded:
                self._render_models_panel()
            if online and self._anim_allowed():
                Animation(opacity=1, duration=0.4).start(self.chat_screen.ids.link_badge)

        Clock.schedule_once(apply, 0)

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
        self._set_avatar("listening", "słuchanie")
        self.chat_screen.status_text = "NEXUS analizuje..."
        Clock.schedule_once(lambda _dt: self._set_avatar("analyzing", "analizowanie"), 0.2)
        threading.Thread(target=self._request_reply, args=(message,), daemon=True).start()

    def _set_cancel_enabled(self, enabled):
        btn = self.chat_screen.ids.cancel_btn
        btn.disabled = not enabled
        btn.opacity = 1.0 if enabled else 0.45

    def cancel_generation(self):
        if not self.request_in_progress:
            return
        self._cancel_event.set()
        self.chat_screen.status_text = "Anulowano generowanie"
        self._set_avatar("idle", "bezczynność")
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
        Clock.schedule_once(lambda _dt: self._set_avatar("generating", "generowanie"), 0)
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
        self._set_avatar("idle", "bezczynność")
        self.chat_screen.ids.scroll.scroll_y = 0

    def _show_error(self, message):
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        self.chat_screen.status_text = message
        self._set_avatar("error", "błąd połączenia")
        self.chat_screen.link_status = "OFFLINE"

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
