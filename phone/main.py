__version__ = "0.4.0"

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
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager
from kivy.uix.widget import Widget

# Soft keyboard must push the layout up on Android — never cover the composer.
Window.softinput_mode = "pan"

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

# NEXUS // NEON PULSE – DARK EDITION palette (hex → rgba).
C_BG = (0.020, 0.020, 0.027, 1)          # #050507
C_PANEL = (0.051, 0.039, 0.075, 1)       # #0D0A13
C_SURFACE = (0.082, 0.063, 0.114, 1)     # #15101D
C_VIOLET_DEEP = (0.141, 0.071, 0.220, 1) # #241238
C_ACCENT = (0.659, 0.333, 0.969, 1)      # #A855F7
C_ACCENT_SOFT = (0.753, 0.518, 0.988, 1) # #C084FC
C_CYAN = (0.0, 0.898, 1.0, 1)            # #00E5FF — rare accent only
C_ASSIST = (0.051, 0.039, 0.075, 0.55)
C_USER = (0.082, 0.063, 0.114, 1)
C_TEXT = (0.957, 0.941, 0.980, 1)        # #F4F0FA
C_MUTED = (0.522, 0.502, 0.580, 1)       # #858094
C_ONLINE = (0.753, 0.518, 0.988, 1)
C_OFFLINE = (0.522, 0.502, 0.580, 0.7)
C_BORDER = (0.659, 0.333, 0.969, 0.28)
C_WARN = (0.720, 0.560, 0.320, 0.85)     # soft amber for ERROR (no red flash)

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
            radius: [dp(12)]
        Color:
            rgba: C_BORDER
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(12))
            width: 1

<NeonField>:
    size_hint_y: None
    height: dp(52)
    canvas.before:
        Color:
            rgba: C_PANEL
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
        Color:
            rgba: C_BORDER
        Line:
            rounded_rectangle: (self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(14))
            width: 1.15
    TextInput:
        id: field
        hint_text: "Napisz do NEXUS..."
        hint_text_color: C_MUTED
        multiline: False
        foreground_color: C_TEXT
        cursor_color: C_ACCENT
        background_color: (0, 0, 0, 0)
        background_normal: ""
        background_active: ""
        padding: dp(14), dp(14)
        on_text_validate: app.send_message()

<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(20)
    text_size: self.width - dp(28), None
    padding: dp(14), dp(10)
    halign: "left"
    valign: "middle"
    color: C_TEXT
    opacity: 0
    markup: True
    canvas.before:
        Color:
            rgba: C_USER if self.role == "user" else C_ASSIST
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
        Color:
            rgba: (C_ACCENT[0], C_ACCENT[1], C_ACCENT[2], 0.22) if self.role == "user" else (0, 0, 0, 0)
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(12))
            width: 1
        Color:
            rgba: (C_ACCENT[0], C_ACCENT[1], C_ACCENT[2], 0.85) if self.role == "assistant" else (0, 0, 0, 0)
        RoundedRectangle:
            pos: (self.x + dp(4), self.y + dp(8))
            size: (dp(3), max(self.height - dp(16), dp(8)))
            radius: [dp(2)]

<SplashScreen>:
    name: "splash"
    CyberBackdrop:
        id: backdrop
        animated: False
        intensity: 0.7
    BoxLayout:
        orientation: "vertical"
        padding: dp(32)
        spacing: dp(8)
        Widget:
            size_hint_y: 0.26
        NexusOrb:
            id: mark
            size_hint: None, None
            size: dp(108), dp(108)
            pos_hint: {"center_x": 0.5}
            state: "idle"
        Label:
            id: brand
            text: "NEXUS"
            font_size: "40sp"
            bold: True
            color: C_TEXT
            size_hint_y: None
            height: dp(48)
            opacity: 0
        Label:
            id: tagline
            text: "NEON PULSE"
            color: C_ACCENT_SOFT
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
    CyberBackdrop:
        animated: False
        intensity: 0.38
    BoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(8)
        BoxLayout:
            size_hint_y: None
            height: dp(44)
            spacing: dp(6)
            Label:
                text: "NEXUS"
                bold: True
                color: C_TEXT
                font_size: "18sp"
                size_hint_x: None
                width: dp(74)
                halign: "left"
                valign: "middle"
                text_size: self.size
            Label:
                id: link_badge
                text: root.link_status
                size_hint_x: None
                width: dp(88)
                font_size: "11sp"
                color: C_ACCENT_SOFT if root.link_status == "Połączono" else C_MUTED
                valign: "middle"
                halign: "left"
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
            height: dp(40) if app.settings.get("show_avatar", True) else 0
            opacity: 1 if app.settings.get("show_avatar", True) else 0
            spacing: dp(8)
            NexusOrb:
                id: avatar
                size_hint_x: None
                width: dp(40)
            BoxLayout:
                orientation: "vertical"
                spacing: dp(1)
                Label:
                    id: avatar_state
                    text: "gotowy"
                    color: C_MUTED
                    font_size: "11sp"
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    id: model_chip
                    text: root.model_label
                    color: C_ACCENT_SOFT
                    font_size: "10sp"
                    halign: "left"
                    valign: "top"
                    text_size: self.size
                    opacity: 0.85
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
            height: dp(116) if root.models_expanded else 0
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
                    radius: [dp(10)]
            BoxLayout:
                id: models_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(4)
                padding: dp(8)
        Label:
            text: root.status_text
            size_hint_y: None
            height: dp(18)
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
            NeonField:
                id: message_field
            Button:
                id: voice_btn
                text: "MIC"
                size_hint_x: None
                width: dp(48)
                font_size: "11sp"
                background_normal: ""
                background_color: C_SURFACE
                color: C_MUTED
                opacity: 0.55
                on_release: app.voice_placeholder()
            Button:
                id: cancel_btn
                text: "Stop"
                size_hint_x: None
                width: dp(60)
                background_normal: ""
                background_color: C_VIOLET_DEEP
                color: C_ACCENT_SOFT
                disabled: True
                opacity: 0.45
                on_release: app.cancel_generation()
            Button:
                text: "Wyślij"
                size_hint_x: None
                width: dp(82)
                background_normal: ""
                background_color: C_ACCENT
                color: C_TEXT
                on_release: app.send_message()

<HistoryScreen>:
    name: "history"
    CyberBackdrop:
        animated: False
        intensity: 0.32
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
    CyberBackdrop:
        animated: False
        intensity: 0.32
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
                text: "Wygląd Neon Pulse"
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
        self.text_size = (max(self.width - dp(28), 1), None)

    def _fit_height(self, *_args):
        self.height = self.texture_size[1] + dp(20)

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


class CyberBackdrop(Widget):
    """Black field with a soft violet bloom and a faint tech grid."""

    animated = BooleanProperty(False)
    intensity = NumericProperty(0.4)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._grid_lines = []
        with self.canvas.before:
            self._bg_c = Color(0.020, 0.020, 0.027, 1)
            self._bg = Rectangle(pos=self.pos, size=self.size)
            self._glow_c = Color(0.141, 0.071, 0.220, 0.45)
            self._glow = Ellipse(pos=self.pos, size=self.size)
            self._grid_c = Color(0.659, 0.333, 0.969, 0.04)
            for _ in range(24):
                line = Line(points=[0, 0, 0, 0], width=1)
                self._grid_lines.append(line)
        self.bind(pos=self._redraw, size=self._redraw, intensity=self._redraw)

    def _redraw(self, *_args):
        x, y = self.pos
        w, h = self.size
        intensity = float(self.intensity)
        self._bg.pos = (x, y)
        self._bg.size = (w, h)
        self._glow_c.a = 0.22 + 0.28 * intensity
        self._grid_c.a = 0.025 + 0.035 * intensity
        gw, gh = w * 1.1, h * 0.55
        self._glow.pos = (x + (w - gw) / 2, y + h * 0.3)
        self._glow.size = (gw, gh)
        step = max(dp(38), min(w, h) / 11.0)
        idx = 0
        vx = x
        while vx <= x + w and idx < len(self._grid_lines):
            self._grid_lines[idx].points = [vx, y, vx, y + h]
            idx += 1
            vx += step
        hy = y
        while hy <= y + h and idx < len(self._grid_lines):
            self._grid_lines[idx].points = [x, hy, x + w, hy]
            idx += 1
            hy += step
        while idx < len(self._grid_lines):
            self._grid_lines[idx].points = [0, 0, 0, 0]
            idx += 1


class NexusOrb(Widget):
    """Futuristic energy orb — identity mark for NEXUS.

    States: idle | thinking | generating | error | offline
    Effects stay low-intensity; animations can be disabled in settings.
    """

    state = StringProperty("idle")
    pulse = NumericProperty(1.0)
    energy = NumericProperty(0.55)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._pulse_ev = None
        with self.canvas:
            self._halo_c = Color(0.659, 0.333, 0.969, 0.18)
            self._halo = Ellipse(pos=self.pos, size=self.size)
            self._outer_c = Color(0.659, 0.333, 0.969, 0.55)
            self._outer = Ellipse(pos=self.pos, size=self.size)
            self._shell_c = Color(0.020, 0.020, 0.027, 0.92)
            self._shell = Ellipse(pos=self.pos, size=self.size)
            self._mid_c = Color(0.141, 0.071, 0.220, 0.85)
            self._mid = Ellipse(pos=self.pos, size=self.size)
            self._core_c = Color(0.753, 0.518, 0.988, 0.75)
            self._core = Ellipse(pos=self.pos, size=self.size)
            self._spark_c = Color(0.957, 0.941, 0.980, 0.35)
            self._spark = Ellipse(pos=self.pos, size=self.size)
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
        # Outer ring / core colour mapping — no aggressive blink.
        if state == "offline":
            self._halo_c.rgba = (0.522, 0.502, 0.580, 0.08)
            self._outer_c.rgba = (0.522, 0.502, 0.580, 0.28)
            self._mid_c.rgba = (0.082, 0.063, 0.114, 0.7)
            self._core_c.rgba = (0.522, 0.502, 0.580, 0.35)
            self._spark_c.a = 0.12
            self.energy = 0.25
        elif state == "error":
            self._halo_c.rgba = (0.720, 0.560, 0.320, 0.14)
            self._outer_c.rgba = (0.720, 0.560, 0.320, 0.55)
            self._mid_c.rgba = (0.141, 0.071, 0.220, 0.75)
            self._core_c.rgba = (0.720, 0.560, 0.320, 0.55)
            self._spark_c.a = 0.22
            self.energy = 0.4
        elif state == "generating":
            self._halo_c.rgba = (0.753, 0.518, 0.988, 0.28)
            self._outer_c.rgba = (0.753, 0.518, 0.988, 0.75)
            self._mid_c.rgba = (0.141, 0.071, 0.220, 0.9)
            self._core_c.rgba = (0.753, 0.518, 0.988, 0.92)
            self._spark_c.a = 0.45
            self.energy = 0.9
        elif state == "thinking":
            self._halo_c.rgba = (0.659, 0.333, 0.969, 0.24)
            self._outer_c.rgba = (0.659, 0.333, 0.969, 0.7)
            self._mid_c.rgba = (0.141, 0.071, 0.220, 0.88)
            self._core_c.rgba = (0.753, 0.518, 0.988, 0.8)
            self._spark_c.a = 0.38
            self.energy = 0.72
        else:  # idle
            self._halo_c.rgba = (0.659, 0.333, 0.969, 0.16)
            self._outer_c.rgba = (0.659, 0.333, 0.969, 0.55)
            self._mid_c.rgba = (0.141, 0.071, 0.220, 0.82)
            self._core_c.rgba = (0.753, 0.518, 0.988, 0.7)
            self._spark_c.a = 0.28
            self.energy = 0.55
        self._sync()

    def _sync(self, *_args):
        w, h = self.size
        scale = self.pulse
        ow, oh = w * scale, h * scale
        ox = self.x + (w - ow) / 2
        oy = self.y + (h - oh) / 2
        # Soft outer halo
        hw, hh = ow * 1.28, oh * 1.28
        self._halo.pos = (self.center_x - hw / 2, self.center_y - hh / 2)
        self._halo.size = (hw, hh)
        self._outer.pos = (ox, oy)
        self._outer.size = (ow, oh)
        inset = min(ow, oh) * 0.12
        self._shell.pos = (ox + inset, oy + inset)
        self._shell.size = (ow - 2 * inset, oh - 2 * inset)
        mid = min(ow, oh) * 0.28
        self._mid.pos = (self.center_x - mid / 2, self.center_y - mid / 2)
        self._mid.size = (mid, mid)
        core = min(ow, oh) * (0.12 + 0.08 * float(self.energy))
        self._core.pos = (self.center_x - core / 2, self.center_y - core / 2)
        self._core.size = (core, core)
        spark = min(ow, oh) * 0.045
        self._spark.pos = (
            self.center_x - spark / 2 + min(ow, oh) * 0.08,
            self.center_y - spark / 2 + min(ow, oh) * 0.1,
        )
        self._spark.size = (spark, spark)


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
        # Normalize legacy names → Neon Pulse states.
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
        # Soft breathe: idle slow, thinking clearer, generating slightly brighter.
        amp = {"idle": 1.04, "thinking": 1.07, "generating": 1.09}.get(state, 1.04)
        period = {"idle": 3.6, "thinking": 2.7, "generating": 2.1}.get(state, 3.2)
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
        row = BoxLayout(size_hint_y=None, height=dp(1), spacing=dp(4), padding=(dp(2), 0))
        bubble = ChatBubble(text=text, raw_text=text, role=role, size_hint_x=0.86)
        spacer = Widget(size_hint_x=0.14)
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
            Animation(opacity=1, duration=0.2, t="out_quad").start(bubble)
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
        ids.build_info.text = "NEXUS {} · Neon Pulse Dark Edition".format(__version__)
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
