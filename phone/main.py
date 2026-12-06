__version__ = "0.3.2"

import json
import math
import os
import threading
import time
import uuid
from pathlib import Path

import requests
from kivy.app import App
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.event import EventDispatcher
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager
from kivy.uix.widget import Widget

try:
    from local_brain import try_local_answer
except ImportError:  # pragma: no cover - repo layout vs APK flat layout
    from phone.local_brain import try_local_answer

try:
    from phone.appearance import (
        ACCENTS,
        BACKGROUNDS,
        BUBBLE_STYLES,
        DENSITIES,
        FONT_SCALES,
        THEMES,
        appearance_summary,
        default_settings,
        describe_capabilities,
        dump_settings,
        attach_active_conversation,
        kept_message,
        load_settings_file,
        migrate_settings,
        mix,
        on_accent_color,
        parse_capabilities,
        preference_fields,
        resolve_appearance,
    )
except ImportError:  # pragma: no cover - APK / ZIP flat layout
    from appearance import (
        ACCENTS,
        BACKGROUNDS,
        BUBBLE_STYLES,
        DENSITIES,
        FONT_SCALES,
        THEMES,
        appearance_summary,
        default_settings,
        describe_capabilities,
        dump_settings,
        attach_active_conversation,
        kept_message,
        load_settings_file,
        migrate_settings,
        mix,
        on_accent_color,
        parse_capabilities,
        preference_fields,
        resolve_appearance,
    )

APP_DIR = Path(os.environ.get("NEXUS_DATA_DIR", str(Path.home() / ".nexus_ai")))
APP_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = APP_DIR / "settings.json"
CONVERSATIONS_FILE = APP_DIR / "conversations.json"

# Render Free cold start (~60s) + hedged free models + one soft retry budget.
CHAT_TIMEOUT_SECONDS = 210
HISTORY_SEND_LIMIT = 16
HEALTH_WAKE_TIMEOUT_SECONDS = 8
CAPABILITIES_TIMEOUT_SECONDS = 8

DEFAULT_SETTINGS = default_settings()

_QUALITY_VALUES = ("Szybki", "Dokładny")
_QUALITY_API = {"Szybki": "fast", "Dokładny": "precise"}

_GRADIENTS = {}


def _font_file(name):
    here = Path(__file__).resolve().parent
    relative = Path("assets") / "fonts" / name
    for base in (here, here / "phone", here.parent):
        candidate = base / relative
        if candidate.is_file():
            return str(candidate)
    fallback = Path("/usr/share/fonts/truetype/macos") / name
    if fallback.is_file():
        return str(fallback)
    return ""


def _register_fonts():
    regular = _font_file("Inter-Regular.ttf")
    semibold = _font_file("Inter-SemiBold.ttf")
    mono = _font_file("JetBrainsMono-Regular.ttf")
    if regular and semibold:
        LabelBase.register(name="Inter", fn_regular=regular, fn_bold=semibold)
    if mono:
        LabelBase.register(name="Mono", fn_regular=mono)


def _draw_icon(canvas, name, center, size, rgba):
    """Geometric icons. No icon-font glyphs, so nothing falls back to tofu."""
    cx, cy = center
    half = size / 2
    stroke = max(1.6, size * 0.09)
    with canvas:
        Color(*rgba)
        if name == "plus":
            Line(points=[cx - half * 0.62, cy, cx + half * 0.62, cy], width=stroke, cap="round")
            Line(points=[cx, cy - half * 0.62, cx, cy + half * 0.62], width=stroke, cap="round")
        elif name == "back":
            Line(points=[cx + half * 0.25, cy + half * 0.5, cx - half * 0.4, cy, cx + half * 0.25, cy - half * 0.5], width=stroke, cap="round", joint="round")
        elif name == "chevron":
            Line(points=[cx - half * 0.2, cy + half * 0.42, cx + half * 0.32, cy, cx - half * 0.2, cy - half * 0.42], width=stroke, cap="round", joint="round")
        elif name == "send":
            Line(points=[cx, cy - half * 0.55, cx, cy + half * 0.5], width=stroke, cap="round")
            Line(points=[cx - half * 0.48, cy + half * 0.05, cx, cy + half * 0.55, cx + half * 0.48, cy + half * 0.05], width=stroke, cap="round", joint="round")
        elif name == "stop":
            side = size * 0.42
            RoundedRectangle(pos=(cx - side / 2, cy - side / 2), size=(side, side), radius=[size * 0.08])
        elif name == "check":
            Line(points=[cx - half * 0.48, cy - half * 0.02, cx - half * 0.12, cy - half * 0.4, cx + half * 0.52, cy + half * 0.38], width=stroke, cap="round", joint="round")
        elif name == "clock":
            Line(circle=(cx, cy, half * 0.62), width=stroke)
            Line(points=[cx, cy, cx, cy + half * 0.38], width=stroke, cap="round")
            Line(points=[cx, cy, cx + half * 0.28, cy - half * 0.08], width=stroke, cap="round")
        elif name == "gear":
            Line(circle=(cx, cy, half * 0.38), width=stroke)
            Line(circle=(cx, cy, half * 0.16), width=stroke)
            for angle in range(0, 360, 45):
                rad = angle * 3.14159265 / 180.0
                x1 = cx + (half * 0.48) * math.cos(rad)
                y1 = cy + (half * 0.48) * math.sin(rad)
                x2 = cx + (half * 0.72) * math.cos(rad)
                y2 = cy + (half * 0.72) * math.sin(rad)
                Line(points=[x1, y1, x2, y2], width=stroke, cap="round")
        else:
            Line(circle=(cx, cy, half * 0.4), width=stroke)

KV = r"""
#:import dp kivy.metrics.dp
#:import sp kivy.metrics.sp

<Label>:
    font_name: "Inter"
<TextInput>:
    font_name: "Inter"
<Button>:
    font_name: "Inter"

<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(20) * app.theme.density
    text_size: self.width - dp(28), None
    padding: dp(16) * app.theme.density, dp(11) * app.theme.density
    halign: "left"
    valign: "middle"
    color: app.theme.user_text if self.role == "user" else app.theme.text
    font_size: sp(16) * app.theme.font_scale
    canvas.before:
        Color:
            rgba: app.theme.line
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(app.theme.bubble_radius)]
        Color:
            rgba: app.theme.user if self.role == "user" else app.theme.assist
        RoundedRectangle:
            pos: self.x + dp(1), self.y + dp(1)
            size: self.width - dp(2), self.height - dp(2)
            radius: [dp(app.theme.bubble_radius)]

<BubbleRow>:
    orientation: "vertical"
    size_hint_y: None
    height: inner.height + (prov.height if root.provenance else 0) + (dp(2) if root.provenance else 0)
    spacing: dp(2) if root.provenance else 0
    BoxLayout:
        id: inner
        size_hint_y: None
        height: bubble.height
        Widget:
            size_hint_x: 1 if root.role == "user" else None
            width: 0
        ChatBubble:
            id: bubble
            text: root.text
            role: root.role
            size_hint_x: None
            width: root.bubble_width
        Widget:
            size_hint_x: None if root.role == "user" else 1
            width: 0
    Label:
        id: prov
        text: root.provenance if root.provenance else ""
        font_name: "Mono"
        color: app.theme.muted
        font_size: sp(12) * app.theme.font_scale
        size_hint_y: None
        height: self.texture_size[1] if root.provenance else 0
        halign: "right" if root.role == "user" else "left"
        valign: "middle"
        text_size: self.width, None
        padding: dp(4), 0

<EmptyState>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(12), dp(36) * app.theme.density
    spacing: dp(8)
    AnchorLayout:
        size_hint_y: None
        height: dp(80)
        NexusMark:
            follow_theme: True
            size_hint: None, None
            size: dp(72), dp(72)
    Label:
        text: root.greeting
        color: app.theme.text
        bold: True
        font_size: sp(20) * app.theme.font_scale
        size_hint_y: None
        height: self.texture_size[1] + dp(4)
        halign: "center"
        text_size: self.width, None
    Label:
        text: "Napisz wiadomość. Godzina, data i obliczenia działają od razu — Local Instant Brain, bez sieci i bez quota."
        color: app.theme.muted
        font_size: sp(14) * app.theme.font_scale
        size_hint_y: None
        height: self.texture_size[1] + dp(4)
        halign: "center"
        text_size: self.width, None

<SplashScreen>:
    name: "splash"
    canvas.before:
        Color:
            rgba: 0.0431, 0.0392, 0.0627, 1
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(28)
        spacing: dp(14)
        Widget:
            size_hint_y: 0.30
        AnchorLayout:
            size_hint_y: None
            height: dp(128)
            NexusMark:
                id: mark
                size_hint: None, None
                size: dp(120), dp(120)
        Label:
            id: brand
            text: "NEXUS"
            font_size: "40sp"
            bold: True
            color: 0.961, 0.953, 0.980, 1
            size_hint_y: None
            height: dp(52)
            halign: "center"
            valign: "middle"
            text_size: self.size
            opacity: 0
        Label:
            id: tagline
            text: "Osobisty asystent AI"
            color: 0.659, 0.624, 0.745, 1
            size_hint_y: None
            height: dp(28)
            halign: "center"
            valign: "middle"
            text_size: self.size
            opacity: 0
        Label:
            id: version_label
            text: ""
            color: 0.659, 0.624, 0.745, 1
            font_size: "13sp"
            size_hint_y: None
            height: dp(22)
            halign: "center"
            valign: "middle"
            text_size: self.size
            opacity: 0
        Widget:

<ChatScreen>:
    name: "chat"
    status_text: "Gotowy"
    ThemeBackdrop:
    BoxLayout:
        orientation: "vertical"
        padding: dp(12) * app.theme.density
        spacing: dp(8) * app.theme.density
        BoxLayout:
            size_hint_y: None
            height: dp(56)
            padding: 0, dp(4)
            spacing: dp(8)
            NexusMark:
                follow_theme: True
                size_hint: None, None
                size: dp(32), dp(32)
                pos_hint: {"center_y": 0.5}
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: dp(44)
                pos_hint: {"center_y": 0.5}
                Label:
                    text: "Nexus"
                    bold: True
                    color: app.theme.text
                    font_size: sp(20) * app.theme.font_scale
                    size_hint_y: None
                    height: dp(26)
                    halign: "left"
                    valign: "middle"
                    text_size: self.size
                Label:
                    text: root.status_text
                    color: app.theme.muted
                    font_name: "Mono"
                    font_size: sp(12) * app.theme.font_scale
                    size_hint_y: None
                    height: dp(16)
                    halign: "left"
                    valign: "middle"
                    text_size: self.size
                    shorten: True
                    shorten_from: "right"
            ChromeButton:
                icon_name: "plus"
                size_hint: None, None
                size: dp(40), dp(40)
                radius: dp(20)
                fill_rgba: app.theme.panel
                icon_rgba: app.theme.text
                line_rgba: app.theme.line
                bordered: True
                on_release: app.new_conversation()
            ChromeButton:
                icon_name: "clock"
                size_hint: None, None
                size: dp(40), dp(40)
                radius: dp(20)
                fill_rgba: app.theme.panel
                icon_rgba: app.theme.text
                line_rgba: app.theme.line
                bordered: True
                on_release: app.open_history()
            ChromeButton:
                icon_name: "gear"
                size_hint: None, None
                size: dp(40), dp(40)
                radius: dp(20)
                fill_rgba: app.theme.panel
                icon_rgba: app.theme.text
                line_rgba: app.theme.line
                bordered: True
                on_release: app.open_settings()
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.theme.accent
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8) * app.theme.density
                padding: dp(2), dp(4)
        BoxLayout:
            size_hint_y: None
            height: dp(56)
            padding: dp(6), dp(6)
            spacing: dp(6)
            canvas.before:
                Color:
                    rgba: app.theme.focus
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(28)]
                Color:
                    rgba: app.theme.input
                RoundedRectangle:
                    pos: self.x + dp(1), self.y + dp(1)
                    size: self.width - dp(2), self.height - dp(2)
                    radius: [dp(27)]
            TextInput:
                id: message_input
                hint_text: "Napisz do Nexusa..."
                multiline: False
                foreground_color: app.theme.text
                hint_text_color: app.theme.muted
                cursor_color: app.theme.focus
                background_color: 0, 0, 0, 0
                background_normal: ""
                background_active: ""
                font_size: sp(16) * app.theme.font_scale
                padding: dp(14), dp(12)
                on_text_validate: app.send_message()
            ChromeButton:
                id: action_btn
                icon_name: "send"
                size_hint: None, None
                size: dp(40), dp(40)
                radius: dp(20)
                fill_rgba: app.theme.accent
                icon_rgba: app.theme.accent_text
                glow: True
                on_release: app.composer_action()

<HistoryScreen>:
    name: "history"
    ThemeBackdrop:
    BoxLayout:
        orientation: "vertical"
        padding: dp(12) * app.theme.density
        spacing: dp(8) * app.theme.density
        BoxLayout:
            size_hint_y: None
            height: dp(48) * app.theme.control_scale
            spacing: dp(8)
            Label:
                text: "Rozmowy"
                bold: True
                color: app.theme.text
                font_size: sp(20) * app.theme.font_scale
                halign: "left"
                valign: "middle"
                text_size: self.size
            ChromeButton:
                icon_name: "back"
                size_hint: None, None
                size: dp(40), dp(40)
                radius: dp(20)
                fill_rgba: app.theme.panel
                icon_rgba: app.theme.text
                line_rgba: app.theme.line
                bordered: True
                on_release: app.open_chat()
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.theme.accent
            BoxLayout:
                id: conversation_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)

<SettingsScreen>:
    name: "settings"
    ThemeBackdrop:
    BoxLayout:
        orientation: "vertical"
        padding: dp(12) * app.theme.density
        spacing: dp(8) * app.theme.density
        BoxLayout:
            size_hint_y: None
            height: dp(48) * app.theme.control_scale
            spacing: dp(8)
            Label:
                text: "Ustawienia"
                bold: True
                color: app.theme.text
                font_size: sp(22) * app.theme.font_scale
                halign: "left"
                valign: "middle"
                text_size: self.size
            ChromeButton:
                icon_name: "back"
                size_hint: None, None
                size: dp(40), dp(40)
                radius: dp(20)
                fill_rgba: app.theme.panel
                icon_rgba: app.theme.text
                line_rgba: app.theme.line
                bordered: True
                on_release: app.open_chat()
        Label:
            id: build_info
            text: ""
            size_hint_y: None
            height: dp(22)
            color: app.theme.muted
            font_size: sp(12) * app.theme.font_scale
            halign: "left"
            text_size: self.size
        ScrollView:
            id: settings_scroll
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.theme.accent
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(10) * app.theme.density
                padding: 0, dp(4), 0, dp(12)
                SettingsCard:
                    CardTitle:
                        text: "Asystent"
                    FieldLabel:
                        text: "Imię asystenta"
                    ThemedInput:
                        id: assistant_name
                    FieldLabel:
                        text: "Osobowość"
                    Spinner:
                        id: personality
                        text: "Przyjazny i konkretny"
                        values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
                        size_hint_y: None
                        height: dp(44) * app.theme.control_scale
                        background_normal: ""
                        background_color: app.theme.input
                        color: app.theme.text
                        font_size: sp(14) * app.theme.font_scale
                    FieldLabel:
                        text: "Własne instrukcje"
                    ThemedInput:
                        id: custom_instructions
                        multiline: True
                        height: dp(96) * app.theme.control_scale
                SettingsCard:
                    CardTitle:
                        text: "Połączenie"
                    FieldLabel:
                        text: "Adres backendu (HTTPS w produkcji)"
                    ThemedInput:
                        id: api_url
                    FieldLabel:
                        text: "Opcjonalny klucz dostępu (NEXUS_API_KEY)"
                    ThemedInput:
                        id: api_key
                        password: True
                    FieldLabel:
                        text: "Klucze Groq/Cloudflare tylko na serwerze."
                SettingsCard:
                    CardTitle:
                        text: "Wygląd"
                    Label:
                        id: theme_summary
                        text: ""
                        color: app.theme.text
                        font_size: sp(15) * app.theme.font_scale
                        size_hint_y: None
                        height: self.texture_size[1] + dp(6)
                        halign: "left"
                        text_size: self.width, None
                    FieldLabel:
                        text: "Motyw, akcent, dymki i model. Zmiany widać od razu."
                    ChromeButton:
                        text: "Personalizacja"
                        size_hint_y: None
                        height: dp(48)
                        fill_rgba: app.theme.input
                        color: app.theme.text
                        radius: dp(14)
                        on_release: app.open_personalize()
                SettingsCard:
                    CardTitle:
                        text: "Rozmowa"
                    FieldLabel:
                        text: "Dokładność AI (wiele modeli → synteza)"
                    Spinner:
                        id: answer_quality
                        text: "Dokładny"
                        values: ("Szybki", "Dokładny")
                        size_hint_y: None
                        height: dp(44) * app.theme.control_scale
                        background_normal: ""
                        background_color: app.theme.input
                        color: app.theme.text
                        font_size: sp(14) * app.theme.font_scale
                    ChromeButton:
                        text: "Wyczyść aktywną rozmowę"
                        size_hint_y: None
                        height: dp(48)
                        fill_rgba: app.theme.input
                        color: app.theme.danger
                        radius: dp(14)
                        on_release: app.confirm_clear_history()
                ChromeButton:
                    text: "Zapisz"
                    size_hint_y: None
                    height: dp(48)
                    fill_rgba: app.theme.accent
                    color: app.theme.accent_text
                    radius: dp(24)
                    glow: True
                    on_release: app.save_settings()

<PersonalizeScreen>:
    name: "personalize"
    ThemeBackdrop:
    BoxLayout:
        orientation: "vertical"
        padding: dp(12) * app.theme.density
        spacing: dp(8) * app.theme.density
        BoxLayout:
            size_hint_y: None
            height: dp(48) * app.theme.control_scale
            spacing: dp(8)
            Label:
                text: "Personalizacja"
                bold: True
                color: app.theme.text
                font_size: sp(20) * app.theme.font_scale
                halign: "left"
                valign: "middle"
                text_size: self.size
            ChromeButton:
                icon_name: "back"
                size_hint: None, None
                size: dp(40), dp(40)
                radius: dp(20)
                fill_rgba: app.theme.panel
                icon_rgba: app.theme.text
                line_rgba: app.theme.line
                bordered: True
                on_release: app.show_settings()
        BoxLayout:
            orientation: "vertical"
            size_hint_y: None
            height: self.minimum_height
            padding: dp(10), dp(8)
            spacing: dp(6)
            canvas.before:
                Color:
                    rgba: app.theme.panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(16)]
            Label:
                text: "Podgląd"
                color: app.theme.muted
                font_size: sp(11) * app.theme.font_scale
                size_hint_y: None
                height: dp(16)
                halign: "left"
                text_size: self.size
            BubbleRow:
                text: "Która godzina?"
                role: "user"
            BubbleRow:
                text: "Local Instant Brain odpowiada od razu, bez quota."
                role: "assistant"
                provenance: "via local:instant · 0 quota"
        BoxLayout:
            size_hint_y: None
            height: dp(40)
            padding: dp(3)
            spacing: dp(2)
            canvas.before:
                Color:
                    rgba: app.theme.input
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(14)]
            ChromeButton:
                text: "Wygląd"
                fill_rgba: app.theme.accent if app.section == "look" else [0, 0, 0, 0]
                color: app.theme.accent_text if app.section == "look" else app.theme.muted
                radius: dp(11)
                font_size: sp(14)
                on_release: app.show_section("look")
            ChromeButton:
                text: "Czat"
                fill_rgba: app.theme.accent if app.section == "chat" else [0, 0, 0, 0]
                color: app.theme.accent_text if app.section == "chat" else app.theme.muted
                radius: dp(11)
                font_size: sp(14)
                on_release: app.show_section("chat")
            ChromeButton:
                text: "Model"
                fill_rgba: app.theme.accent if app.section == "model" else [0, 0, 0, 0]
                color: app.theme.accent_text if app.section == "model" else app.theme.muted
                radius: dp(11)
                font_size: sp(14)
                on_release: app.show_section("model")
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.theme.accent
            BoxLayout:
                id: options
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: 0, dp(2), 0, dp(16)

<SettingsCard@BoxLayout>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(14) * app.theme.density, dp(12) * app.theme.density
    spacing: dp(8) * app.theme.density
    canvas.before:
        Color:
            rgba: app.theme.panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(16)]

<CardTitle@Label>:
    size_hint_y: None
    height: dp(26) * app.theme.font_scale
    bold: True
    color: app.theme.text
    font_size: sp(16) * app.theme.font_scale
    halign: "left"
    valign: "middle"
    text_size: self.size

<FieldLabel@Label>:
    size_hint_y: None
    height: dp(18) * app.theme.font_scale
    color: app.theme.muted
    font_size: sp(12) * app.theme.font_scale
    halign: "left"
    valign: "middle"
    text_size: self.size

<ThemedInput@TextInput>:
    multiline: False
    size_hint_y: None
    height: dp(44) * app.theme.control_scale
    foreground_color: app.theme.text
    hint_text_color: app.theme.muted
    cursor_color: app.theme.accent
    background_color: app.theme.input
    font_size: sp(15) * app.theme.font_scale
    padding: dp(12), dp(10)
"""


def _gradient_texture(bottom, top):
    key = tuple(round(channel, 4) for channel in list(bottom) + list(top))
    cached = _GRADIENTS.get(key)
    if cached is not None:
        return cached
    height = 64
    rows = []
    for index in range(height):
        blend = index / float(height - 1)
        pixel = bytes(
            int((bottom[channel] + (top[channel] - bottom[channel]) * blend) * 255)
            for channel in range(4)
        )
        rows.append(pixel + pixel)
    texture = Texture.create(size=(2, height), colorfmt="rgba")
    texture.blit_buffer(b"".join(rows), colorfmt="rgba", bufferfmt="ubyte")
    texture.mag_filter = "linear"
    texture.min_filter = "linear"
    _GRADIENTS[key] = texture
    return texture


class ThemeState(EventDispatcher):
    bg = ListProperty([0.035, 0.027, 0.039, 1])
    panel = ListProperty([0.11, 0.07, 0.08, 1])
    assist = ListProperty([0.23, 0.07, 0.09, 1])
    user = ListProperty([0.14, 0.11, 0.12, 1])
    accent = ListProperty([0.77, 0.145, 0.204, 1])
    accent_text = ListProperty([0.98, 0.96, 0.96, 1])
    text = ListProperty([0.965, 0.945, 0.945, 1])
    muted = ListProperty([0.70, 0.60, 0.61, 1])
    input = ListProperty([0.08, 0.05, 0.05, 1])
    danger = ListProperty([0.64, 0.125, 0.17, 1])
    danger_text = ListProperty([0.98, 0.96, 0.96, 1])
    user_text = ListProperty([0.96, 0.95, 0.98, 1])
    line = ListProperty([0.16, 0.14, 0.25, 1])
    focus = ListProperty([0.49, 0.71, 0.79, 1])
    font_scale = NumericProperty(1.0)
    density = NumericProperty(1.0)
    control_scale = NumericProperty(1.0)
    bubble_radius = NumericProperty(16)
    background = StringProperty("none")


class ChromeButton(Button):
    """Rounded control. The stock Button texture is fully transparent."""

    fill_rgba = ListProperty([0.08, 0.07, 0.12, 1])
    icon_rgba = ListProperty([0.96, 0.95, 0.98, 1])
    line_rgba = ListProperty([0.16, 0.14, 0.25, 1])
    icon_name = StringProperty("")
    radius = NumericProperty(14)
    bordered = BooleanProperty(False)
    glow = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_disabled_normal = ""
        self.background_color = (0, 0, 0, 0)
        self.bind(
            pos=self._redraw,
            size=self._redraw,
            fill_rgba=self._redraw,
            icon_rgba=self._redraw,
            line_rgba=self._redraw,
            icon_name=self._redraw,
            radius=self._redraw,
            bordered=self._redraw,
            glow=self._redraw,
        )

    def _redraw(self, *_args):
        self.canvas.before.clear()
        self.canvas.after.clear()
        width, height = self.size
        if width < 2 or height < 2:
            return
        curve = min(self.radius, width / 2, height / 2)
        with self.canvas.before:
            if self.glow:
                Color(self.fill_rgba[0], self.fill_rgba[1], self.fill_rgba[2], 0.35)
                Ellipse(
                    pos=(self.center_x - width * 0.62, self.center_y - height * 0.62),
                    size=(width * 1.24, height * 1.24),
                )
            if self.bordered:
                Color(*self.line_rgba)
                RoundedRectangle(pos=self.pos, size=self.size, radius=[curve])
                Color(*self.fill_rgba)
                inset = dp(1)
                RoundedRectangle(
                    pos=(self.x + inset, self.y + inset),
                    size=(width - 2 * inset, height - 2 * inset),
                    radius=[max(0, curve - inset)],
                )
            else:
                Color(*self.fill_rgba)
                RoundedRectangle(pos=self.pos, size=self.size, radius=[curve])
        if self.icon_name:
            _draw_icon(
                self.canvas.after,
                self.icon_name,
                self.center,
                min(width, height) * 0.46,
                self.icon_rgba,
            )


class ThemeCard(BoxLayout):
    """Mini preview of a theme: surface, assistant bubble, user bubble, name."""

    def __init__(self, theme_key, selected, callback, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.size_hint_y = None
        self.height = dp(116)
        self.padding = [dp(8), dp(8), dp(8), dp(6)]
        self.spacing = dp(4)
        self._selected = selected
        self._callback = callback
        spec = THEMES[theme_key]
        self._bg = spec["bg"]
        self._assist = spec["assist"]
        self._user = spec["user"]
        self.add_widget(Widget())
        caption = Label(
            text=spec["label"],
            font_name="Inter",
            font_size=sp(12),
            color=App.get_running_app().theme.text,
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
        app = App.get_running_app()
        if app is None or self.width < 4:
            return
        panel = app.theme.panel
        ring = app.theme.focus if self._selected else app.theme.line
        with self.canvas.before:
            Color(*ring)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(16)])
            inset = dp(2 if self._selected else 1)
            Color(*panel)
            RoundedRectangle(
                pos=(self.x + inset, self.y + inset),
                size=(self.width - 2 * inset, self.height - 2 * inset),
                radius=[dp(15)],
            )
            preview_h = dp(68)
            preview_w = self.width - dp(20)
            preview_x = self.x + dp(10)
            preview_y = self.top - dp(10) - preview_h
            Color(*self._bg)
            RoundedRectangle(pos=(preview_x, preview_y), size=(preview_w, preview_h), radius=[dp(10)])
            Color(*self._assist)
            RoundedRectangle(
                pos=(preview_x + dp(8), preview_y + dp(10)),
                size=(preview_w * 0.58, dp(16)),
                radius=[dp(8)],
            )
            Color(*self._user)
            RoundedRectangle(
                pos=(preview_x + preview_w * 0.34, preview_y + dp(34)),
                size=(preview_w * 0.56, dp(16)),
                radius=[dp(8)],
            )

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._callback()
            return True
        return False


class ColorDot(Widget):
    def __init__(self, rgba, selected, callback, **kwargs):
        super().__init__(size_hint=(None, None), size=(dp(32), dp(32)), **kwargs)
        self._rgba = rgba
        self._selected = selected
        self._callback = callback
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *_args):
        self.canvas.clear()
        app = App.get_running_app()
        ring = app.theme.focus if app is not None else (0.5, 0.7, 0.8, 1)
        with self.canvas:
            if self._selected:
                Color(*ring)
                Ellipse(pos=(self.x - dp(3), self.y - dp(3)), size=(self.width + dp(6), self.height + dp(6)))
            Color(*self._rgba)
            Ellipse(pos=self.pos, size=self.size)
        if self._selected:
            _draw_icon(self.canvas, "check", self.center, self.width * 0.62, on_accent_color(self._rgba))

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._callback()
            return True
        return False


class ThemeBackdrop(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._bound = False
        self.bind(pos=self.redraw, size=self.redraw)
        Clock.schedule_once(self._bind, 0)

    def _bind(self, *_args):
        app = App.get_running_app()
        if app is None or self._bound:
            return
        self._bound = True
        app.theme.bind(bg=self.redraw, accent=self.redraw, background=self.redraw)
        self.redraw()

    def redraw(self, *_args):
        app = App.get_running_app()
        if app is None or self.width < 1 or self.height < 1:
            return
        theme = app.theme
        self.canvas.clear()
        with self.canvas:
            if theme.background == "gradient":
                top = mix(tuple(theme.bg), tuple(theme.accent), 0.16)
                texture = _gradient_texture(tuple(theme.bg), top)
                Color(1, 1, 1, 1)
                Rectangle(texture=texture, pos=self.pos, size=self.size)
            else:
                Color(*theme.bg)
                Rectangle(pos=self.pos, size=self.size)
            if theme.background == "glow":
                Color(theme.accent[0], theme.accent[1], theme.accent[2], 0.07)
                Ellipse(
                    pos=(self.right - dp(170), self.top - dp(190)),
                    size=(dp(250), dp(250)),
                )
                Color(theme.accent[0], theme.accent[1], theme.accent[2], 0.10)
                Ellipse(pos=(self.x - dp(80), self.y - dp(40)), size=(dp(210), dp(210)))


class ChatBubble(Label):
    role = StringProperty("assistant")


class BubbleRow(BoxLayout):
    role = StringProperty("assistant")
    text = StringProperty("")
    provenance = StringProperty("")
    bubble_width = NumericProperty(dp(120))

    def on_kv_post(self, *_args):
        self.bind(width=self._fit, text=self._fit)
        app = App.get_running_app()
        if app is not None:
            app.theme.bind(font_scale=self._fit, density=self._fit)
        self._fit()

    def _fit(self, *_args):
        if self.width < 2:
            return
        app = App.get_running_app()
        scale = app.theme.font_scale if app is not None else 1
        density = app.theme.density if app is not None else 1
        # Keep short lines tight. Long lines cap at 86% and wrap inside the bubble.
        # Generous per-character width so short Polish lines stay on one row.
        estimated = dp(16) * scale * 0.78 * max(1, len(self.text or "")) + dp(52) * density
        limit = max(dp(120), self.width * 0.80)
        self.bubble_width = min(limit, max(dp(96), estimated))


class EmptyState(BoxLayout):
    greeting = StringProperty("Cześć, jestem NEXUS.")


class NexusMark(Widget):
    pulse = NumericProperty(1.0)
    follow_theme = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._theme_bound = False
        self.bind(pos=self._sync, size=self._sync, pulse=self._sync, follow_theme=self._sync)
        Clock.schedule_once(self._bind_theme, 0)

    def _bind_theme(self, *_args):
        app = App.get_running_app()
        if app is None or self._theme_bound:
            return
        self._theme_bound = True
        app.theme.bind(bg=self._sync, accent=self._sync, text=self._sync)
        self._sync()

    def _palette(self):
        if self.follow_theme:
            app = App.get_running_app()
            if app is not None:
                return app.theme.accent, app.theme.bg, app.theme.text
        brand = THEMES["noir"]
        return brand["accent"], brand["bg"], brand["text"]

    def _sync(self, *_args):
        width, height = self.size
        if width < 2 or height < 2:
            return
        accent, hole, glyph = self._palette()
        scale = self.pulse
        outer_w, outer_h = width * scale, height * scale
        origin_x = self.x + (width - outer_w) / 2
        origin_y = self.y + (height - outer_h) / 2
        inset = min(outer_w, outer_h) * 0.16
        self.canvas.clear()
        with self.canvas:
            Color(*accent)
            Ellipse(pos=(origin_x, origin_y), size=(outer_w, outer_h))
            Color(*hole)
            Ellipse(
                pos=(origin_x + inset, origin_y + inset),
                size=(outer_w - 2 * inset, outer_h - 2 * inset),
            )
            Color(*glyph)
            glyph_h = min(outer_w, outer_h) * 0.34
            glyph_w = glyph_h * 0.72
            left = self.center_x - glyph_w / 2
            right = self.center_x + glyph_w / 2
            top = self.center_y + glyph_h / 2
            bottom = self.center_y - glyph_h / 2
            stroke = max(1.6, min(outer_w, outer_h) * 0.055)
            Line(
                points=[left, bottom, left, top, right, bottom, right, top],
                width=stroke,
                cap="round",
                joint="miter",
            )


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("Gotowy")


class HistoryScreen(Screen):
    pass


class SettingsScreen(Screen):
    pass


class PersonalizeScreen(Screen):
    pass


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default.copy() if isinstance(default, dict) else list(default)


class NexusApp(App):
    title = "NEXUS AI"
    section = StringProperty("look")

    def build(self):
        self.settings, rewrite = load_settings_file(SETTINGS_FILE)
        if rewrite:
            SETTINGS_FILE.write_text(dump_settings(self.settings), encoding="utf-8")
        self.conversations = load_json(CONVERSATIONS_FILE, [])
        if not isinstance(self.conversations, list):
            self.conversations = []
        self.request_in_progress = False
        self._cancel_event = threading.Event()
        self._stream_response = None
        self._stream_bubble = None
        self._stream_row = None
        self._stream_text = ""
        self._last_provenance = ""
        self._backend_awake = False
        self._wake_note = ""
        self.capabilities = None
        self._cap_gen = 0
        self.theme = ThemeState()
        self.apply_appearance(persist=False)
        _register_fonts()
        self._ensure_active_conversation()
        # KV theme imports use __main__ for the APK entrypoint; rewrite when
        # this file is imported as a module (desktop/tests) so colors resolve.
        Builder.load_string(KV.replace("__main__", __name__))
        self.sm = ScreenManager(transition=FadeTransition(duration=0.25))
        self.splash = SplashScreen()
        self.chat_screen = ChatScreen()
        self.history_screen = HistoryScreen()
        self.settings_screen = SettingsScreen()
        self.personalize_screen = PersonalizeScreen()
        for screen in (
            self.splash,
            self.chat_screen,
            self.history_screen,
            self.settings_screen,
            self.personalize_screen,
        ):
            self.sm.add_widget(screen)
        self._sync_chrome()
        Clock.schedule_once(self._run_splash, 0.15)
        # Wake Render Free in the background while the user reads the splash.
        threading.Thread(target=self._wake_backend, daemon=True).start()
        return self.sm

    def apply_appearance(self, persist=False):
        view = resolve_appearance(self.settings)
        theme = self.theme
        theme.bg = list(view["bg"])
        theme.panel = list(view["panel"])
        theme.assist = list(view["assist"])
        theme.user = list(view["user"])
        theme.accent = list(view["accent"])
        theme.accent_text = list(view["accent_text"])
        theme.text = list(view["text"])
        theme.muted = list(view["muted"])
        theme.input = list(view["input"])
        theme.danger = list(view["danger"])
        theme.danger_text = list(on_accent_color(view["danger"]))
        theme.font_scale = view["font_scale"]
        theme.density = view["density"]
        theme.control_scale = view["control_scale"]
        theme.bubble_radius = view["bubble_radius"]
        theme.background = view["background"]
        theme.user_text = list(view["user_text"])
        theme.line = list(view["line"])
        theme.focus = list(view["focus"])
        Window.clearcolor = tuple(view["bg"])
        if persist:
            self.persist()
        self._sync_chrome()

    def _sync_chrome(self):
        if not getattr(self, "chat_screen", None):
            return
        self._set_cancel_enabled(bool(self.request_in_progress))
        if getattr(self, "settings_screen", None) and "theme_summary" in self.settings_screen.ids:
            self.settings_screen.ids.theme_summary.text = appearance_summary(self.settings)
        if "answer_quality" in ids:
            ids.answer_quality.text = self.settings.get(
                "answer_quality", DEFAULT_SETTINGS.get("answer_quality", "Dokładny")
            )
        if getattr(self, "sm", None) and self.sm.current == "personalize":
            Clock.schedule_once(lambda _dt: self._rebuild_personalize(), 0)
        elif getattr(self, "sm", None) and self.sm.current == "history":
            Clock.schedule_once(lambda _dt: self.open_history(), 0)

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
                    msg = "Backend OK · {} model(e) na cooldown".format(cooling)
                else:
                    msg = "Backend rozgrzany"
                self._wake_note = msg
                Clock.schedule_once(
                    lambda _dt, text=msg: setattr(self.chat_screen, "status_text", text),
                    0,
                )
        except requests.RequestException:
            self._wake_note = "Backend śpi / offline — Local Brain działa offline"
            Clock.schedule_once(
                lambda _dt: setattr(
                    self.chat_screen,
                    "status_text",
                    "Backend śpi / offline — Local Brain działa offline",
                ),
                0,
            )

    def _ensure_active_conversation(self):
        active = self.settings.get("active_conversation_id") or ""
        found = next((c for c in self.conversations if c.get("id") == active), None)
        if found is None:
            found = self._create_conversation(title="Nowa rozmowa", persist=False)
            self.conversations.insert(0, found)
            self.settings["active_conversation_id"] = found["id"]
            self.active = found
            self.persist()
        self.active = next(
            (c for c in self.conversations if c.get("id") == found.get("id")),
            found,
        )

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
        self.conversations = attach_active_conversation(
            self.conversations, getattr(self, "active", None)
        )
        self.settings = migrate_settings(self.settings)
        SETTINGS_FILE.write_text(dump_settings(self.settings), encoding="utf-8")
        # Cap stored conversations and messages. Provenance stays on the message.
        trimmed = []
        for conv in self.conversations[:40]:
            if not isinstance(conv, dict):
                continue
            messages = []
            for item in conv.get("messages", [])[-100:]:
                kept = kept_message(item)
                if kept is not None:
                    messages.append(kept)
            trimmed.append({
                "id": conv.get("id") or uuid.uuid4().hex,
                "title": str(conv.get("title") or "Rozmowa")[:80],
                "created_at": int(conv.get("created_at") or time.time()),
                "updated_at": int(conv.get("updated_at") or time.time()),
                "messages": messages,
            })
        self.conversations = trimmed
        active_id = (getattr(self, "active", None) or {}).get("id")
        if active_id:
            rebound = next((c for c in self.conversations if c.get("id") == active_id), None)
            if rebound is not None:
                self.active = rebound
        CONVERSATIONS_FILE.write_text(
            json.dumps(self.conversations, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _run_splash(self, *_args):
        mark = self.splash.ids.mark
        brand = self.splash.ids.brand
        tagline = self.splash.ids.tagline
        version = self.splash.ids.version_label
        version.text = "v{}".format(__version__)
        Animation(pulse=1.12, duration=0.7, t="out_quad").start(mark)
        Animation(opacity=1, duration=0.45, t="out_quad").start(brand)
        Animation(opacity=1, duration=0.55, t="out_quad").start(tagline)
        Animation(opacity=1, duration=0.65, t="out_quad").start(version)
        Clock.schedule_once(lambda _dt: self._finish_splash(), 1.35)

    def _finish_splash(self):
        self.open_chat()
        self.render_history()

    def open_chat(self):
        self.sm.current = "chat"

    def open_history(self):
        container = self.history_screen.ids.conversation_list
        container.clear_widgets()
        if not self.conversations:
            container.add_widget(self._wrap("Brak zapisanych rozmów.", muted=True))
        for conv in self.conversations:
            title = conv.get("title") or "Rozmowa"
            count = len(conv.get("messages") or [])
            btn = ChromeButton(
                text="{} ({})".format(title, count),
                size_hint_y=None,
                height=dp(48),
                fill_rgba=list(self.theme.panel),
                color=list(self.theme.text),
                line_rgba=list(self.theme.line),
                bordered=True,
                radius=dp(14),
                font_size=sp(15) * self.theme.font_scale,
            )
            cid = conv.get("id")
            btn.bind(on_release=lambda _btn, conversation_id=cid: self.switch_conversation(conversation_id))
            container.add_widget(btn)
        self.sm.current = "history"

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
        self._stream_bubble = None
        self._stream_row = None
        messages = self.active.get("messages") or []
        if not messages:
            name = self.settings.get("assistant_name", "NEXUS")
            container.add_widget(EmptyState(greeting="Cześć, jestem {}.".format(name)))
        else:
            for item in messages[-100:]:
                provenance = item.get("provenance") if item.get("role") == "assistant" else ""
                if not isinstance(provenance, str):
                    provenance = ""
                self.add_bubble(item["content"], item["role"], provenance)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def _clear_empty_state(self):
        box = self.chat_screen.ids.messages
        for child in list(box.children):
            if isinstance(child, EmptyState):
                box.remove_widget(child)

    def add_bubble(self, text, role, provenance=""):
        row = BubbleRow(text=text, role=role, provenance=provenance or "")
        self.chat_screen.ids.messages.add_widget(row)
        return row

    def composer_action(self):
        if self.request_in_progress:
            self.cancel_generation()
        else:
            self.send_message()

    def _set_cancel_enabled(self, enabled):
        if not getattr(self, "chat_screen", None) or "action_btn" not in self.chat_screen.ids:
            return
        btn = self.chat_screen.ids.action_btn
        btn.disabled = False
        if enabled:
            btn.icon_name = "stop"
            btn.fill_rgba = list(self.theme.danger)
            btn.icon_rgba = list(self.theme.danger_text)
            btn.glow = False
        else:
            btn.icon_name = "send"
            btn.fill_rgba = list(self.theme.accent)
            btn.icon_rgba = list(self.theme.accent_text)
            btn.glow = True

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
        self._stream_row = None
        self._stream_text = ""
        self.chat_screen.status_text = "Anulowano"

    def _begin_stream_bubble(self):
        self._stream_text = ""
        self._clear_empty_state()
        self._stream_row = self.add_bubble("…", "assistant")
        self._stream_bubble = self._stream_row.ids.bubble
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

    def _replace_stream_bubble(self, text, provenance=None):
        self._stream_text = text
        if self._stream_bubble is None:
            self._stream_row = self.add_bubble(text, "assistant", provenance or "")
            self._stream_bubble = self._stream_row.ids.bubble
            return
        self._stream_bubble.text = text
        if provenance is not None and self._stream_row is not None:
            self._stream_row.provenance = provenance

    def open_settings(self):
        self._fill_settings_form()
        self.sm.current = "settings"

    def show_settings(self):
        if "theme_summary" in self.settings_screen.ids:
            self.settings_screen.ids.theme_summary.text = appearance_summary(self.settings)
        self.sm.current = "settings"

    def _fill_settings_form(self):
        ids = self.settings_screen.ids
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.api_key.text = self.settings.get("api_key", "")
        ids.build_info.text = "Wersja aplikacji {} · pakiet z buildu APK".format(__version__)
        ids.theme_summary.text = appearance_summary(self.settings)

    def open_personalize(self):
        self.sm.current = "personalize"
        self._rebuild_personalize()
        caps = self.capabilities or {}
        if not caps.get("ok") and not caps.get("pending"):
            self.refresh_capabilities()

    def show_section(self, name):
        self.section = name if name in ("look", "chat", "model") else "look"
        self._rebuild_personalize()
        caps = self.capabilities or {}
        if self.section == "model" and not caps.get("ok") and not caps.get("pending"):
            self.refresh_capabilities()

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
        quality = "Dokładny"
        if "answer_quality" in ids and ids.answer_quality.text in _QUALITY_API:
            quality = ids.answer_quality.text
        self.settings.update({
            "assistant_name": name,
            "personality": ids.personality.text,
            "custom_instructions": ids.custom_instructions.text.strip()[:2000],
            "api_url": url,
            "api_key": ids.api_key.text.strip()[:256],
            "answer_quality": quality,
        })
        self.persist()
        self._sync_chrome()
        self.open_chat()
        if not self.request_in_progress:
            self.render_history()
        self.chat_screen.status_text = "Ustawienia zapisane"

    def _pick_appearance(self, **changes):
        self.settings.update(changes)
        self.apply_appearance(persist=True)

    def _pick_model(self, **changes):
        self.settings.update(changes)
        self.settings = migrate_settings(self.settings)
        SETTINGS_FILE.write_text(dump_settings(self.settings), encoding="utf-8")
        self._rebuild_personalize()

    def refresh_capabilities(self):
        self._cap_gen += 1
        generation = self._cap_gen
        self.capabilities = {
            "ok": False,
            "choice": False,
            "modes": [],
            "models": [],
            "notes": [],
            "summary": "Sprawdzam /capabilities…",
            "pending": True,
        }
        if self.section == "model":
            self._rebuild_personalize()
        threading.Thread(
            target=self._fetch_capabilities, args=(generation,), daemon=True
        ).start()

    def _fetch_capabilities(self, generation):
        base = (self.settings.get("api_url") or "").rstrip("/")
        payload = None
        error = None
        if not base:
            error = "missing"
        else:
            headers = {}
            api_key = (self.settings.get("api_key") or "").strip()
            if api_key:
                headers["X-Nexus-Api-Key"] = api_key
            try:
                response = requests.get(
                    base + "/capabilities",
                    headers=headers,
                    timeout=CAPABILITIES_TIMEOUT_SECONDS,
                    allow_redirects=False,
                )
                if response.status_code == 404:
                    error = "missing"
                elif response.status_code >= 400:
                    error = "fail"
                else:
                    try:
                        payload = response.json()
                    except ValueError:
                        error = "fail"
            except requests.RequestException:
                error = "fail"
        Clock.schedule_once(
            lambda _dt: self._apply_capabilities(generation, payload, error),
            0,
        )

    def _apply_capabilities(self, generation, payload, error):
        if generation != self._cap_gen:
            return
        if error == "missing":
            parsed = parse_capabilities({})
            parsed["ok"] = False
            parsed["summary"] = (
                "Ten adres nie udostępnia /capabilities. "
                "Czat, stream i Local Instant Brain działają dalej."
            )
            self.capabilities = parsed
        elif error:
            self.capabilities = {
                "ok": False,
                "choice": False,
                "modes": [],
                "models": [],
                "notes": [],
                "summary": (
                    "Nie udało się odczytać /capabilities. "
                    "Sprawdź adres backendu. Local Instant Brain działa offline."
                ),
                "pending": False,
            }
        else:
            self.capabilities = parse_capabilities(payload)
        if getattr(self, "sm", None) and self.sm.current == "personalize" and self.section == "model":
            self._rebuild_personalize()

    def _rebuild_personalize(self):
        if not getattr(self, "personalize_screen", None):
            return
        box = self.personalize_screen.ids.options
        box.clear_widgets()
        section = self.section
        if section == "chat":
            self._build_chat_options(box)
        elif section == "model":
            self._build_model_options(box)
        else:
            self._build_look_options(box)

    def _heading(self, text):
        label = Label(
            text=text,
            bold=True,
            color=list(self.theme.text),
            font_size=sp(15) * self.theme.font_scale,
            size_hint_y=None,
            halign="left",
            valign="middle",
        )
        label.bind(width=lambda widget, width: setattr(widget, "text_size", (width, None)))
        label.bind(texture_size=lambda widget, size: setattr(widget, "height", size[1] + dp(8)))
        return label

    def _wrap(self, text, muted=False):
        label = Label(
            text=text,
            color=list(self.theme.muted if muted else self.theme.text),
            font_size=sp(13) * self.theme.font_scale,
            size_hint_y=None,
            halign="left",
            valign="top",
        )
        label.bind(width=lambda widget, width: setattr(widget, "text_size", (width, None)))
        label.bind(texture_size=lambda widget, size: setattr(widget, "height", size[1] + dp(4)))
        return label

    def _choice_chip(self, label, selected, callback):
        button = ChromeButton(
            text=label,
            size_hint_y=None,
            height=dp(36),
            radius=dp(12),
            fill_rgba=list(self.theme.accent if selected else self.theme.input),
            color=list(self.theme.accent_text if selected else self.theme.text),
            font_size=sp(13) * self.theme.font_scale,
        )
        button.bind(on_release=lambda *_args: callback())
        return button

    def _grid(self, widgets, cols=2):
        grid = GridLayout(cols=cols, spacing=dp(8), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        for widget in widgets:
            grid.add_widget(widget)
        return grid

    def _build_look_options(self, box):
        current = self.settings.get("theme_id")
        box.add_widget(self._heading("Motyw"))
        theme_cards = []
        for theme_id in THEMES:
            theme_cards.append(
                ThemeCard(
                    theme_id,
                    theme_id == current,
                    lambda theme_id=theme_id: self._pick_appearance(theme_id=theme_id),
                )
            )
        box.add_widget(self._grid(theme_cards, cols=3))
        box.add_widget(self._heading("Kolor akcentu"))
        accent_id = self.settings.get("accent_id") or "theme"
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(10))
        for key, spec in ACCENTS.items():
            rgba = THEMES[current]["accent"] if spec["rgba"] is None else spec["rgba"]
            row.add_widget(
                ColorDot(
                    rgba,
                    key == accent_id,
                    lambda key=key: self._pick_appearance(accent_id=key),
                )
            )
        box.add_widget(row)
        chosen = ACCENTS.get(accent_id, ACCENTS["theme"])["label"]
        box.add_widget(self._wrap(chosen, muted=True))
        box.add_widget(self._heading("Tło"))
        background = self.settings.get("background")
        track = BoxLayout(size_hint_y=None, height=dp(40), padding=dp(3), spacing=dp(2))
        with track.canvas.before:
            Color(*self.theme.input)
            track._track = RoundedRectangle(pos=track.pos, size=track.size, radius=[dp(14)])
        def _sync_track(*_args):
            track._track.pos = track.pos
            track._track.size = track.size
        track.bind(pos=_sync_track, size=_sync_track)
        for key, spec in BACKGROUNDS.items():
            selected = key == background
            chip = self._choice_chip(
                spec["label"],
                selected,
                lambda key=key: self._pick_appearance(background=key),
            )
            chip.size_hint_y = 1
            chip.height = dp(34)
            track.add_widget(chip)
        box.add_widget(track)

    def _build_chat_options(self, box):
        box.add_widget(self._heading("Kształt dymków"))
        bubble = self.settings.get("bubble_style")
        box.add_widget(self._grid([
            self._choice_chip(
                spec["label"],
                key == bubble,
                lambda key=key: self._pick_appearance(bubble_style=key),
            )
            for key, spec in BUBBLE_STYLES.items()
        ]))
        box.add_widget(self._heading("Rozmiar tekstu"))
        font_scale = self.settings.get("font_scale")
        box.add_widget(self._grid([
            self._choice_chip(
                spec["label"],
                key == font_scale,
                lambda key=key: self._pick_appearance(font_scale=key),
            )
            for key, spec in FONT_SCALES.items()
        ]))
        box.add_widget(self._heading("Gęstość"))
        density = self.settings.get("density")
        box.add_widget(self._grid([
            self._choice_chip(
                spec["label"],
                key == density,
                lambda key=key: self._pick_appearance(density=key),
            )
            for key, spec in DENSITIES.items()
        ], cols=3))

    def _build_model_options(self, box):
        box.add_widget(self._heading("Model i tryb"))
        if self._wake_note:
            box.add_widget(self._wrap(self._wake_note, muted=True))
        parsed = self.capabilities or {
            "ok": False,
            "choice": False,
            "summary": "Otwórz tę kartę, aby odczytać /capabilities.",
            "notes": [],
            "modes": [],
            "models": [],
        }
        for line in describe_capabilities(parsed):
            box.add_widget(self._wrap(line, muted=not parsed.get("ok")))
        if parsed.get("choice"):
            modes = list(parsed.get("modes") or [])
            if not any(item["id"] == "auto" for item in modes):
                modes.insert(0, {"id": "auto", "label": "Automatycznie"})
            box.add_widget(self._heading("Tryb"))
            current_mode = self.settings.get("preferred_mode") or "auto"
            box.add_widget(self._grid([
                self._choice_chip(
                    item["label"],
                    item["id"] == current_mode,
                    lambda item=item: self._pick_model(preferred_mode=item["id"]),
                )
                for item in modes
            ]))
            models = parsed.get("models") or []
            if models:
                box.add_widget(self._heading("Model"))
                current_model = self.settings.get("preferred_model") or ""
                choices = [{"id": "", "label": "Domyślny serwera"}] + models
                box.add_widget(self._grid([
                    self._choice_chip(
                        item["label"],
                        item["id"] == current_model,
                        lambda item=item: self._pick_model(preferred_model=item["id"]),
                    )
                    for item in choices
                ]))
        button = ChromeButton(
            text="Sprawdź serwer",
            size_hint_y=None,
            height=dp(44),
            radius=dp(22),
            fill_rgba=list(self.theme.accent),
            color=list(self.theme.accent_text),
            font_size=sp(15) * self.theme.font_scale,
        )
        button.bind(on_release=lambda *_args: self.refresh_capabilities())
        box.add_widget(button)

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
        self._clear_empty_state()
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
            self.add_bubble(answer, "assistant", provenance)
            self.active.setdefault("messages", []).append(
                {"role": "assistant", "content": answer, "provenance": provenance}
            )
            self.active["updated_at"] = int(time.time())
            self.persist()
            self.chat_screen.status_text = "Local Instant Brain"
            self.chat_screen.ids.scroll.scroll_y = 0
            return

        self.request_in_progress = True
        self._cancel_event.clear()
        self._stream_response = None
        self._stream_bubble = None
        self._stream_row = None
        self._stream_text = ""
        self._last_provenance = ""
        self._set_cancel_enabled(True)
        self.chat_screen.status_text = "NEXUS myśli..."
        threading.Thread(target=self._request_reply, args=(message,), daemon=True).start()

    def _auth_headers(self):
        headers = {"Accept": "text/event-stream"}
        api_key = (self.settings.get("api_key") or "").strip()
        if api_key:
            headers["X-Nexus-Api-Key"] = api_key
        return headers

    def _chat_payload(self, message):
        history = (self.active.get("messages") or [])[-HISTORY_SEND_LIMIT:]
        # Strip client-only provenance before send; drop trailing duplicate user turn.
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
            "answer_quality", DEFAULT_SETTINGS.get("answer_quality", "Dokładny")
        )
        payload = {
            "message": message,
            "history": clean_history,
            "assistant_name": self.settings.get("assistant_name", "NEXUS"),
            "personality": self.settings.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": self.settings.get("custom_instructions", ""),
            "quality": _QUALITY_API.get(quality_label, "precise"),
        }
        payload.update(preference_fields(self.settings, self.capabilities))
        return payload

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
            answer = self._request_stream(base, payload, headers)
            if self._cancel_event.is_set():
                return
            if not answer:
                # Classic /chat fallback when stream endpoint is missing.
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
                    prov = self._last_provenance or ""
                    Clock.schedule_once(
                        lambda _dt, t=final_reply, p=prov: self._replace_stream_bubble(t, p),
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
        provenance = self._last_provenance or ""
        # If we already streamed into a bubble, don't duplicate it.
        if self._stream_bubble is not None:
            self._replace_stream_bubble(answer, provenance)
        else:
            self.add_bubble(answer, "assistant", provenance)
        self.active.setdefault("messages", []).append(
            {
                "role": "assistant",
                "content": answer,
                "provenance": provenance,
            }
        )
        self.active["updated_at"] = int(time.time())
        self.persist()
        self._stream_bubble = None
        self._stream_row = None
        self._stream_text = ""
        self._last_provenance = ""
        self.chat_screen.status_text = "Gotowy"
        self.chat_screen.ids.scroll.scroll_y = 0

    def _show_error(self, message):
        self.request_in_progress = False
        self._set_cancel_enabled(False)
        if self._stream_row is not None and not (self._stream_text or "").strip():
            try:
                self.chat_screen.ids.messages.remove_widget(self._stream_row)
            except Exception:
                pass
        self._stream_bubble = None
        self._stream_row = None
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
        content.add_widget(Label(text="Wyczyścić aktywną rozmowę?", color=list(self.theme.text)))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        popup = Popup(title="Potwierdź", content=content, size_hint=(0.85, 0.32))
        yes = Button(
            text="Wyczyść",
            background_normal="",
            background_color=list(self.theme.danger),
            color=list(self.theme.danger_text),
        )
        no = Button(
            text="Anuluj",
            background_normal="",
            background_color=list(self.theme.panel),
            color=list(self.theme.text),
        )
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
        label = Label(text=message, color=list(self.theme.text), halign="center", valign="middle")
        label.bind(size=lambda widget, size: setattr(widget, "text_size", size))
        Popup(title=title, content=label, size_hint=(0.86, 0.34)).open()


if __name__ == "__main__":
    NexusApp().run()
