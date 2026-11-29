__version__ = "0.3.0"

# NEXUS 0.3.0: graphite cyberpunk interface with restrained mint accents.

import base64
import base64
import json
import mimetypes
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

import requests
from kivy.app import App
from kivy.core.window import Window
from kivy.core.image import Image as CoreImage
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.image import Image
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen

# Ścieżki są ustawiane dopiero w NexusApp.build(), gdy Kivy zna
# prywatny, zapisywalny katalog danych aplikacji na Androidzie.
APP_DIR = None
SETTINGS_FILE = None
HISTORY_FILE = None
MEMORY_FILE = None

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    # Adres HTTPS zostanie ustawiony po wdrożeniu backendu.
    "api_url": "https://nexus-ai-backend-4z66.onrender.com",
    "preferred_model": "auto",
    "response_length": "balanced",
}

KV = r"""
#:import dp kivy.metrics.dp

<NexusButton@Button>:
    accent: False
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: (0.91, 0.96, 0.96, 1)
    bold: True
    font_size: "11sp"
    padding: dp(12), dp(10)
    canvas.before:
        Color:
            rgba: ((0.09, 0.42, 0.39, 1) if self.state == "normal" else (0.12, 0.53, 0.48, 1)) if self.accent else ((0.075, 0.105, 0.125, 1) if self.state == "normal" else (0.11, 0.16, 0.18, 1))
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(11)]
    canvas.after:
        Color:
            rgba: (0.36, 0.86, 0.76, 0.82) if self.accent else (0.31, 0.43, 0.46, 0.48)
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(11))
            width: dp(0.8)

<NexusField@TextInput>:
    background_normal: ""
    background_active: ""
    background_color: (0.045, 0.065, 0.078, 1)
    foreground_color: (0.91, 0.95, 0.95, 1)
    hint_text_color: (0.39, 0.49, 0.52, 1)
    cursor_color: (0.42, 0.88, 0.78, 1)
    padding: dp(13), dp(13)
    font_size: "14sp"

<NexusSpinner@Spinner>:
    background_normal: ""
    background_color: (0.075, 0.12, 0.13, 1)
    color: (0.91, 0.95, 0.95, 1)
    font_size: "13sp"
    option_cls: "SpinnerOption"

<SplashScreen>:
    name: "splash"
    BoxLayout:
        orientation: "vertical"
        padding: dp(32)
        spacing: dp(12)
        canvas.before:
            Color:
                rgba: (1, 1, 1, 0.82)
            Rectangle:
                source: "assets/nexus_background.png"
                pos: self.pos
                size: self.size
        Widget:
        Image:
            source: "assets/nexus_icon.png"
            size_hint: None, None
            size: dp(116), dp(116)
            pos_hint: {"center_x": 0.5}
            allow_stretch: True
            keep_ratio: True
        Label:
            text: "N E X U S"
            font_size: "27sp"
            bold: True
            color: (0.91, 0.96, 0.96, 1)
            size_hint_y: None
            height: dp(42)
        BoxLayout:
            size_hint_y: None
            height: dp(2)
            padding: dp(48), 0
            canvas:
                Color:
                    rgba: (0.37, 0.86, 0.76, 0.9)
                Rectangle:
                    pos: self.x + dp(48), self.y
                    size: self.width - dp(96), dp(1)
        Label:
            text: "TWÓJ OSOBISTY ASYSTENT"
            font_size: "10sp"
            color: (0.48, 0.72, 0.70, 1)
            size_hint_y: None
            height: dp(24)
        Widget:

<ChatEntry>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    spacing: dp(5)
    padding: dp(8), dp(5)
    canvas.before:
        Color:
            rgba: (0.34, 0.83, 0.73, 0.82) if self.role == "assistant" else (0.34, 0.48, 0.51, 0.72)
        Rectangle:
            pos: self.x, self.y + dp(4)
            size: dp(2), self.height - dp(8)
    Label:
        id: speaker
        text: "NEXUS" if root.role == "assistant" else "TY"
        size_hint_y: None
        height: dp(14)
        font_size: "9sp"
        bold: True
        color: (0.43, 0.87, 0.77, 1) if root.role == "assistant" else (0.58, 0.69, 0.72, 1)
        halign: "left"
        text_size: self.size
    Label:
        id: body
        text: root.content
        size_hint_y: None
        height: self.texture_size[1] + dp(3)
        text_size: self.width, None
        halign: "left"
        valign: "top"
        font_size: "14sp"
        color: (0.90, 0.94, 0.95, 1)
        markup: False

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: dp(17), dp(12)
        spacing: dp(9)
        canvas.before:
            Color:
                rgba: (1, 1, 1, 0.60)
            Rectangle:
                source: "assets/nexus_background.png"
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(62)
            spacing: dp(10)
            Image:
                source: "assets/nexus_icon.png"
                size_hint_x: None
                width: dp(46)
                allow_stretch: True
                keep_ratio: True
            BoxLayout:
                orientation: "vertical"
                spacing: dp(1)
                Label:
                    text: "NEXUS"
                    font_size: "22sp"
                    bold: True
                    color: (0.92, 0.96, 0.96, 1)
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "ASYSTENT"
                    font_size: "9sp"
                    color: (0.42, 0.82, 0.74, 1)
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusButton:
                text: "USTAWIENIA"
                size_hint_x: None
                width: dp(104)
                on_release: app.open_settings()
        BoxLayout:
            size_hint_y: None
            height: dp(1)
            canvas:
                Color:
                    rgba: (0.20, 0.43, 0.43, 0.7)
                Rectangle:
                    pos: self.pos
                    size: self.size
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(2)
            scroll_type: ["bars", "content"]
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(13)
                padding: dp(2), dp(12)
        Label:
            id: attachment_status
            text: ""
            size_hint_y: None
            height: dp(18) if self.text else 0
            font_size: "10sp"
            color: (0.45, 0.85, 0.76, 1)
            halign: "left"
            text_size: self.size
        Label:
            id: status
            text: root.status_text
            size_hint_y: None
            height: dp(18) if root.status_text.strip() else dp(2)
            font_size: "10sp"
            color: (0.49, 0.75, 0.71, 1)
            halign: "left"
            text_size: self.size
        BoxLayout:
            id: composer
            size_hint_y: None
            height: dp(60)
            spacing: dp(8)
            padding: dp(7), dp(7)
            canvas.before:
                Color:
                    rgba: (0.045, 0.065, 0.078, 1)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(15)]
            canvas.after:
                Color:
                    rgba: (0.23, 0.48, 0.46, 0.7)
                Line:
                    rounded_rectangle: (self.x, self.y, self.width, self.height, dp(15))
                    width: dp(0.8)
            NexusButton:
                text: "+"
                size_hint_x: None
                width: dp(42)
                on_release: app.pick_image()
            NexusButton:
                text: "+"
                size_hint_x: None
                width: dp(38)
                on_release: app.pick_image()
            ChatInput:
                id: message_input
                hint_text: "Napisz wiadomość..."
                size_hint_y: None
                height: dp(44)
                multiline: True
                do_wrap: True
                input_type: "text"
                scroll_x: 0
                background_normal: ""
                background_active: ""
                background_color: (0, 0, 0, 0)
                foreground_color: (0.94, 0.97, 0.97, 1)
                hint_text_color: (0.42, 0.52, 0.55, 1)
                cursor_color: (0.42, 0.88, 0.78, 1)
                padding: dp(11), dp(10)
            NexusButton:
                text: "MIC"
                size_hint_x: None
                width: dp(46)
                on_release: app.start_voice_input()
            NexusButton:
                text: "MIC"
                size_hint_x: None
                width: dp(42)
                on_release: app.start_voice_input()
            NexusButton:
                text: "WYŚLIJ"
                accent: True
                size_hint_x: None
                width: dp(82)
                on_release: app.send_message()

<SettingsScreen>:
    name: "settings"
    BoxLayout:
        orientation: "horizontal"
        spacing: dp(8)
        padding: dp(8)
        canvas.before:
            Color:
                rgba: (0.025, 0.038, 0.047, 1)
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            orientation: "vertical"
            size_hint_x: None
            width: dp(112)
            spacing: dp(7)
            padding: dp(4), dp(10)
            canvas.before:
                Color:
                    rgba: (0.045, 0.075, 0.082, 0.96)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(14)]
            Label:
                text: "NEXUS"
                size_hint_y: None
                height: dp(38)
                font_size: "17sp"
                bold: True
                color: (0.48, 0.88, 0.79, 1)
            NexusButton:
                text: "PROFIL"
                on_release: app.show_settings_section("profile")
            NexusButton:
                text: "INTELIGENCJA"
                on_release: app.show_settings_section("ai")
            NexusButton:
                text: "GŁOS"
                on_release: app.show_settings_section("voice")
            NexusButton:
                text: "GITHUB"
                on_release: app.show_settings_section("github")
            NexusButton:
                text: "DANE"
                on_release: app.show_settings_section("data")
            Widget:
            NexusButton:
                text: "CZAT"
                accent: True
                on_release: app.open_chat()
        ScrollView:
            do_scroll_x: False
            bar_width: dp(2)
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                padding: dp(9), dp(10)
                spacing: dp(10)
                canvas.before:
                    Color:
                        rgba: (0.035, 0.052, 0.063, 0.98)
                    RoundedRectangle:
                        pos: self.pos
                        size: self.size
                        radius: [dp(14)]
                Label:
                    text: "USTAWIENIA / " + root.active_section.upper()
                    size_hint_y: None
                    height: dp(38)
                    font_size: "17sp"
                    bold: True
                    color: (0.91, 0.96, 0.96, 1)
                    halign: "left"
                    text_size: self.size
                BoxLayout:
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height if root.active_section == "profile" else 0
                    opacity: 1 if root.active_section == "profile" else 0
                    disabled: root.active_section != "profile"
                    spacing: dp(9)
                    Label:
                        text: "PROFIL ASYSTENTA"
                        size_hint_y: None
                        height: dp(24)
                        color: (0.45, 0.86, 0.77, 1)
                        halign: "left"
                        text_size: self.size
                    NexusField:
                        id: assistant_name
                        hint_text: "Nazwa asystenta"
                        multiline: False
                        size_hint_y: None
                        height: dp(48)
                    NexusSpinner:
                        id: personality
                        text: "Przyjazny i konkretny"
                        values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
                        size_hint_y: None
                        height: dp(48)
                    NexusField:
                        id: custom_instructions
                        hint_text: "Dodatkowe instrukcje dla NEXUSA"
                        multiline: True
                        size_hint_y: None
                        height: dp(130)
                    NexusButton:
                        text: "ZAPISZ PROFIL"
                        accent: True
                        size_hint_y: None
                        height: dp(46)
                        on_release: app.save_settings()
                BoxLayout:
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height if root.active_section == "ai" else 0
                    opacity: 1 if root.active_section == "ai" else 0
                    disabled: root.active_section != "ai"
                    spacing: dp(9)
                    Label:
                        text: "MODEL I ODPOWIEDZI"
                        size_hint_y: None
                        height: dp(24)
                        color: (0.45, 0.86, 0.77, 1)
                        halign: "left"
                        text_size: self.size
                    NexusSpinner:
                        id: model_select
                        text: "Automatyczny"
                        values: ("Automatyczny",)
                        size_hint_y: None
                        height: dp(48)
                    NexusButton:
                        text: "ODŚWIEŻ MODELE"
                        size_hint_y: None
                        height: dp(44)
                        on_release: app.refresh_available_models()
                    NexusSpinner:
                        id: response_length
                        text: "Standardowa"
                        values: ("Krótka", "Standardowa", "Rozwinięta")
                        size_hint_y: None
                        height: dp(48)
                    Label:
                        id: models_hint
                        text: "Lista modeli pobierana z serwera."
                        size_hint_y: None
                        height: dp(42)
                        font_size: "10sp"
                        color: (0.55, 0.68, 0.69, 1)
                        halign: "left"
                        text_size: self.size
                    NexusButton:
                        text: "ZAPISZ USTAWIENIA AI"
                        accent: True
                        size_hint_y: None
                        height: dp(46)
                        on_release: app.save_settings()
                BoxLayout:
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height if root.active_section == "voice" else 0
                    opacity: 1 if root.active_section == "voice" else 0
                    disabled: root.active_section != "voice"
                    spacing: dp(10)
                    Label:
                        text: "FUNKCJE GŁOSOWE"
                        size_hint_y: None
                        height: dp(24)
                        color: (0.45, 0.86, 0.77, 1)
                        halign: "left"
                        text_size: self.size
                    Label:
                        text: "Dyktowanie uruchamia rozpoznawanie mowy Androida. Odczyt odpowiedzi korzysta z syntezatora systemowego."
                        size_hint_y: None
                        height: dp(68)
                        color: (0.72, 0.81, 0.82, 1)
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.width, None
                    NexusButton:
                        id: voice_output_button
                        text: "ODCZYT ODPOWIEDZI: WYŁĄCZONY"
                        size_hint_y: None
                        height: dp(48)
                        on_release: app.toggle_voice_output()
                    Label:
                        text: "Dyktowanie uruchomisz przyciskiem MIC obok pola wiadomości."
                        size_hint_y: None
                        height: dp(42)
                        font_size: "10sp"
                        color: (0.55, 0.68, 0.69, 1)
                        halign: "left"
                        text_size: self.size
                BoxLayout:
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height if root.active_section == "github" else 0
                    opacity: 1 if root.active_section == "github" else 0
                    disabled: root.active_section != "github"
                    spacing: dp(10)
                    Label:
                        text: "GITHUB / REPOZYTORIUM"
                        size_hint_y: None
                        height: dp(24)
                        color: (0.45, 0.86, 0.77, 1)
                        halign: "left"
                        text_size: self.size
                    Label:
                        text: "Repozytorium NEXUS AI. Bezpieczne połączenie konta wymaga autoryzacji OAuth po stronie serwera. Nie wklejaj tutaj tokenu ani hasła."
                        size_hint_y: None
                        height: dp(112)
                        font_size: "12sp"
                        color: (0.72, 0.81, 0.82, 1)
                        halign: "left"
                        text_size: self.width, None
                    NexusButton:
                        text: "OTWÓRZ REPOZYTORIUM"
                        accent: True
                        size_hint_y: None
                        height: dp(48)
                        on_release: app.open_github_repo()
                    Label:
                        text: "Status: dostęp przez przeglądarkę. Logowanie aplikacji nie jest jeszcze skonfigurowane."
                        size_hint_y: None
                        height: dp(54)
                        font_size: "10sp"
                        color: (0.55, 0.68, 0.69, 1)
                        halign: "left"
                        text_size: self.size
                BoxLayout:
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height if root.active_section == "data" else 0
                    opacity: 1 if root.active_section == "data" else 0
                    disabled: root.active_section != "data"
                    spacing: dp(10)
                    Label:
                        text: "PAMIĘĆ I HISTORIA"
                        size_hint_y: None
                        height: dp(24)
                        color: (0.45, 0.86, 0.77, 1)
                        halign: "left"
                        text_size: self.size
                    NexusButton:
                        text: "ZARZĄDZAJ PAMIĘCIĄ"
                        size_hint_y: None
                        height: dp(46)
                        on_release: app.open_memory_manager()
                    NexusButton:
                        text: "USUŃ CAŁĄ HISTORIĘ ROZMÓW"
                        size_hint_y: None
                        height: dp(46)
                        on_release: app.confirm_clear_history()
                    Label:
                        text: "Historia jest przechowywana w prywatnych danych aplikacji. Czyszczenie pamięci podręcznej Androida nie usuwa jej. Użyj przycisku powyżej."
                        size_hint_y: None
                        height: dp(90)
                        font_size: "11sp"
                        color: (0.72, 0.81, 0.82, 1)
                        halign: "left"
                        text_size: self.width, None
                Widget:
                    size_hint_y: None
                    height: dp(14)
"""

class ChatInput(TextInput):
    """Chat input with a growing text area; leave Android IME focus to Kivy."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(text=self._schedule_height_update, width=self._schedule_height_update)
        Clock.schedule_once(self._update_height, 0)

    def _schedule_height_update(self, *_args):
        Clock.schedule_once(self._update_height, 0)

    def _update_height(self, _dt=0):
        # Estimate wrapped lines from the available width. The input grows
        # with the text, then becomes internally scrollable at the cap.
        available_width = max(self.width - dp(24), dp(40))
        chars_per_line = max(8, int(available_width / max(self.font_size * 0.55, 1)))
        lines = 0
        for line in (self.text or "").splitlines():
            lines += max(1, (len(line) + chars_per_line - 1) // chars_per_line)
        line_height = max(self.line_height, self.font_size * 1.2)
        self.height = min(dp(132), max(dp(44), lines * line_height + dp(18)))
        if self.parent is not None:
            self.parent.height = max(dp(58), self.height + dp(12))


class ChatEntry(BoxLayout):
    role = StringProperty("assistant")
    content = StringProperty("")


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("")


class SettingsScreen(Screen):
    active_section = StringProperty("profile")


def load_json(path, default):
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, type(default)) else default.copy()
    except (OSError, ValueError):
        return default.copy()


def is_valid_backend_url(value):
    try:
        parsed = urlsplit((value or "").strip())
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


class NexusApp(App):
    title = "NEXUS AI"

    def build(self):
        # Android: pan the window to keep the focused chat input above
        # the soft keyboard. Some Android devices do not resize Kivy windows
        # reliably when the IME opens, which can hide the entire composer.
        Window.softinput_mode = "below_target"
        global APP_DIR, SETTINGS_FILE, HISTORY_FILE, MEMORY_FILE
        APP_DIR = Path(self.user_data_dir)
        icon_path = Path(__file__).resolve().parent / "assets" / "nexus_icon.png"
        if icon_path.is_file():
            self.icon = str(icon_path)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE = APP_DIR / "settings.json"
        HISTORY_FILE = APP_DIR / "history.json"
        MEMORY_FILE = APP_DIR / "memory.json"

        self.settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        # Keep the backend URL in the app's private settings file. If an older
        # installation has no URL (or an empty/invalid value), restore the
        # deployed HTTPS endpoint and persist it immediately.
        saved_api_url = str(self.settings.get("api_url") or "").strip()
        if not is_valid_backend_url(saved_api_url):
            self.settings["api_url"] = DEFAULT_SETTINGS["api_url"]
            SETTINGS_FILE.write_text(
                json.dumps(self.settings, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        else:
            self.settings["api_url"] = saved_api_url.rstrip("/")
        self.history = load_json(HISTORY_FILE, [])
        self.memory = load_json(MEMORY_FILE, [])
        self.memory = [item[:500] for item in self.memory if isinstance(item, str) and item.strip()][:50]
        self.history = [m for m in self.history if isinstance(m, dict)
                        and m.get("role") in ("user", "assistant")
                        and isinstance(m.get("content"), str)]
        self.last_model_report = {"models_used": [], "model_answers": [], "synthesis_model": None, "errors": []}
        self.model_options = [{"id": "auto", "label": "Automatyczny (zalecany)"}]
        self.model_display_to_id = {self.model_options[0]["label"]: "auto"}
        Builder.load_string(KV)
        self.sm = ScreenManager()
        self.splash_screen = SplashScreen()
        self.chat_screen = ChatScreen()
        self.settings_screen = SettingsScreen()
        self.sm.add_widget(self.splash_screen)
        self.sm.add_widget(self.chat_screen)
        self.sm.add_widget(self.settings_screen)
        self.sm.current = "chat"
        Clock.schedule_once(lambda _dt: self.render_history(), 0)
        Clock.schedule_once(lambda _dt: self.refresh_available_models(), 0.8)
        self.selected_image_path = None
        self.settings.setdefault("voice_output", False)
        return self.sm

    def _finish_splash(self, _dt=0):
        if self.sm and self.sm.current == "splash":
            self.sm.current = "chat"

    def _atomic_json_write(self, path, value):
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(str(temporary), str(path))

    def persist(self):
        self._atomic_json_write(SETTINGS_FILE, self.settings)
        self._atomic_json_write(HISTORY_FILE, self.history[-100:])
        self._atomic_json_write(MEMORY_FILE, self.memory)

    def render_history(self):
        container = self.chat_screen.ids.messages
        container.clear_widgets()
        if not self.history:
            self.add_bubble("Cześć! Jestem NEXUS. Napisz, w czym mogę pomóc.", "assistant")
        else:
            for item in self.history[-100:]:
                self.add_bubble(item["content"], item["role"], item.get("image_path"))
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.1)

    def add_bubble(self, text, role, image_path=None):
        entry = ChatEntry(content=str(text), role=role, size_hint_x=1)
        if image_path and Path(image_path).is_file():
            preview = Image(source=image_path, size_hint=(1, None), height=dp(160), allow_stretch=True, keep_ratio=True)
            entry.add_widget(preview, index=1)
        self.chat_screen.ids.messages.add_widget(entry)

    def open_settings(self):
        ids = self.settings_screen.ids
        self.settings_screen.active_section = "profile"
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.model_select.values = tuple(item["label"] for item in self.model_options)
        selected_model = self.settings.get("preferred_model", "auto")
        ids.model_select.text = next(
            (item["label"] for item in self.model_options if item["id"] == selected_model),
            self.model_options[0]["label"],
        )
        length_labels = {"short": "Krótka", "balanced": "Standardowa", "detailed": "Rozwinięta"}
        ids.response_length.text = length_labels.get(
            self.settings.get("response_length", "balanced"), "Standardowa"
        )
        if "voice_output_button" in ids:
            ids.voice_output_button.text = "ODCZYT ODPOWIEDZI: WŁĄCZONY" if self.settings.get("voice_output") else "ODCZYT ODPOWIEDZI: WYŁĄCZONY"
        self.sm.current = "settings"

    def show_settings_section(self, section):
        if section in ("profile", "ai", "voice", "github", "data"):
            self.settings_screen.active_section = section

    def open_github_repo(self):
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/maxims330/nexus-ai"))
            PythonActivity.mActivity.startActivity(intent)
        except Exception:
            import webbrowser
            webbrowser.open("https://github.com/maxims330/nexus-ai")

    def toggle_voice_output(self):
        self.settings["voice_output"] = not bool(self.settings.get("voice_output"))
        self.persist()
        if "voice_output_button" in self.settings_screen.ids:
            self.settings_screen.ids.voice_output_button.text = "ODCZYT ODPOWIEDZI: WŁĄCZONY" if self.settings["voice_output"] else "ODCZYT ODPOWIEDZI: WYŁĄCZONY"

    def start_voice_input(self):
        try:
            from jnius import autoclass
            from android import activity
            Intent = autoclass("android.content.Intent")
            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pl-PL")
            intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Powiedz wiadomość dla NEXUSA")
            activity.bind(on_activity_result=self._on_speech_result)
            PythonActivity.mActivity.startActivityForResult(intent, 7319)
        except Exception as exc:
            self.popup("Dyktowanie niedostępne", "Android nie udostępnił rozpoznawania mowy: " + str(exc)[:160])

    def _on_speech_result(self, request_code, result_code, intent):
        if request_code != 7319 or intent is None:
            return
        try:
            from jnius import autoclass
            RecognizerIntent = autoclass("android.speech.RecognizerIntent")
            results = intent.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
            if results and results.size() > 0:
                field = self.chat_screen.ids.message_input
                phrase = str(results.get(0))
                field.text = (field.text + " " + phrase).strip()
                field.focus = True
        except Exception:
            self.chat_screen.status_text = "Nie udało się odczytać dyktowanej wiadomości."

    def pick_image(self):
        try:
            from plyer import filechooser
            filechooser.open_file(on_selection=self._on_image_selected, filters=["*.png", "*.jpg", "*.jpeg", "*.webp"])
        except Exception as exc:
            self.popup("Wybór zdjęcia niedostępny", "Nie udało się otworzyć galerii: " + str(exc)[:160])

    def _on_image_selected(self, selection):
        if not selection:
            return
        source = str(selection[0])
        try:
            if source.startswith("content://"):
                from jnius import autoclass, jarray, jbyte
                from android import mActivity
                Uri = autoclass("android.net.Uri")
                ByteArrayOutputStream = autoclass("java.io.ByteArrayOutputStream")
                resolver = mActivity.getContentResolver()
                uri = Uri.parse(source)
                stream = resolver.openInputStream(uri)
                output = ByteArrayOutputStream()
                buffer = jarray("b")([0] * 8192)
                while True:
                    count = stream.read(buffer)
                    if count < 0:
                        break
                    output.write(buffer, 0, count)
                    if output.size() > 5 * 1024 * 1024:
                        stream.close()
                        self.popup("Zdjęcie jest za duże", "Wybierz obraz o rozmiarze do 5 MB.")
                        return
                stream.close()
                data = bytes(output.toByteArray())
                mime = str(resolver.getType(uri) or "image/jpeg")
                suffix = mimetypes.guess_extension(mime) or ".jpg"
            else:
                local_path = source[7:] if source.startswith("file://") else source
                data = Path(local_path).read_bytes()
                suffix = Path(local_path).suffix.lower()
            if len(data) > 5 * 1024 * 1024:
                self.popup("Zdjęcie jest za duże", "Wybierz obraz o rozmiarze do 5 MB.")
                return
            suffix = suffix.lower()
            if suffix not in (".png", ".jpg", ".jpeg", ".webp"):
                self.popup("Nieobsługiwany format", "Wybierz plik PNG, JPG lub WEBP.")
                return
            attachment_dir = APP_DIR / "attachments"
            attachment_dir.mkdir(parents=True, exist_ok=True)
            destination = attachment_dir / ("image_" + str(int(Clock.get_time() * 1000)) + suffix)
            destination.write_bytes(data)
            self.selected_image_path = str(destination)
            self.chat_screen.ids.attachment_status.text = "ZAŁĄCZONO ZDJĘCIE: " + destination.name
        except (OSError, ValueError) as exc:
            self.popup("Nie udało się dodać zdjęcia", str(exc)[:160])

    def _image_data_uri(self, path):
        data = Path(path).read_bytes()
        suffix = Path(path).suffix.lower()
        mime = "image/png" if suffix == ".png" else ("image/webp" if suffix == ".webp" else "image/jpeg")
        return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")

    def refresh_available_models(self):
        """Fetch the model list from the configured backend without blocking the UI."""
        threading.Thread(target=self._load_available_models, daemon=True).start()

    def _load_available_models(self):
        base = str(self.settings.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._set_models_hint("Brak adresu serwera. Ustaw go w sekcji połączenia."),
                0,
            )
            return
        try:
            response = requests.get(base + "/models", timeout=15)
            response.raise_for_status()
            payload = response.json()
            discovered = payload.get("models", [])
            options = [{"id": "auto", "label": "Automatyczny (zalecany)"}]
            for item in discovered:
                if not isinstance(item, dict):
                    continue
                model_id = str(item.get("id") or "").strip()
                model_name = str(item.get("model") or item.get("name") or model_id).strip()
                provider = str(item.get("provider") or "").strip()
                if model_id:
                    label = "{}  ·  {}".format(model_name, provider) if provider else model_name
                    options.append({"id": model_id, "label": label})
            Clock.schedule_once(lambda _dt: self._apply_model_options(options), 0)
        except (requests.RequestException, ValueError, TypeError):
            Clock.schedule_once(
                lambda _dt: self._set_models_hint(
                    "Nie udało się pobrać listy. Sprawdź połączenie lub aktualizację backendu."
                ),
                0,
            )

    def _apply_model_options(self, options):
        self.model_options = options
        self.model_display_to_id = {item["label"]: item["id"] for item in options}
        if "model_select" in self.settings_screen.ids:
            spinner = self.settings_screen.ids.model_select
            spinner.values = tuple(item["label"] for item in options)
            selected = self.settings.get("preferred_model", "auto")
            spinner.text = next(
                (item["label"] for item in options if item["id"] == selected),
                options[0]["label"],
            )
            self._set_models_hint(
                "Dostępne modele: {}".format(max(0, len(options) - 1))
                if len(options) > 1 else "Serwer udostępnia jeden model. Tryb automatyczny wybiera go sam."
            )

    def _set_models_hint(self, message):
        if "models_hint" in self.settings_screen.ids:
            self.settings_screen.ids.models_hint.text = message

    def save_settings(self):
        ids = self.settings_screen.ids
        name = ids.assistant_name.text.strip()[:32] or "NEXUS"
        url = ids.api_url.text.strip().rstrip("/")
        if not is_valid_backend_url(url):
            self.popup(
                "Nieprawidłowy adres",
                "Wpisz poprawny adres HTTPS serwera. Adres nie może zawierać loginu, hasła ani parametrów URL.",
            )
            return
        self.settings.update({
            "assistant_name": name,
            "personality": ids.personality.text,
            "custom_instructions": ids.custom_instructions.text.strip()[:2000],
            "api_url": url,
            "preferred_model": self.model_display_to_id.get(ids.model_select.text, "auto"),
            "response_length": {
                "Krótka": "short",
                "Standardowa": "balanced",
                "Rozwinięta": "detailed",
            }.get(ids.response_length.text, "balanced"),
        })
        self.persist()
        self.open_chat()
        self.chat_screen.status_text = "Ustawienia zapisane"

    def open_chat(self):
        self.sm.current = "chat"

    def send_message(self):
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        image_path = self.selected_image_path
        if not message and not image_path:
            return
        if len(message) > 4000:
            self.popup("Wiadomość za długa", "Maksymalna długość wiadomości to 4000 znaków.")
            return
        if image_path and not message:
            message = "Opisz dokładnie to zdjęcie."
        field.text = ""
        self.selected_image_path = None
        self.chat_screen.ids.attachment_status.text = ""
        self.history.append({"role": "user", "content": message, **({"image_path": image_path} if image_path else {})})
        self.add_bubble(message, "user", image_path)
        self.persist()
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        threading.Thread(
            target=self._request_reply,
            args=(message, history_snapshot, memory_snapshot, settings_snapshot, image_path),
            daemon=True,
        ).start()

    def _request_reply(self, message, history_snapshot, memory_snapshot, settings_snapshot, image_path=None):
        base = settings_snapshot.get("api_url", "").rstrip("/")
        if not base:
            Clock.schedule_once(lambda _dt: self._show_error("Najpierw skonfiguruj adres HTTPS serwera NEXUS w ustawieniach."), 0)
            return
        payload = {
            "message": message,
            "history": history_snapshot,
            "memory": memory_snapshot,
            "assistant_name": settings_snapshot.get("assistant_name", "NEXUS"),
            "personality": settings_snapshot.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": settings_snapshot.get("custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": settings_snapshot.get("response_length", "balanced"),
            "images": [self._image_data_uri(image_path)] if image_path else [],
        }
        try:
            response = requests.post(base + "/chat", json=payload, timeout=90)
            response.raise_for_status()
            data = response.json()
            answer = str(data.get("reply", "")).strip()
            if not answer:
                raise ValueError("Serwer zwrócił pustą odpowiedź.")
            report = {
                "models_used": data.get("models_used", []),
                "model_answers": data.get("model_answers", []),
                "synthesis_model": data.get("synthesis_model"),
                "errors": data.get("errors", []),
            }
            Clock.schedule_once(lambda _dt: self._show_reply(answer, report), 0)
        except requests.exceptions.ConnectionError:
            error = "Brak połączenia z serwerem. Sprawdź adres backendu i połączenie sieciowe."
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
        except requests.exceptions.Timeout:
            error = "Serwer nie odpowiedział na czas. Spróbuj ponownie."
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)
        except (requests.RequestException, ValueError) as exc:
            error = f"Nie udało się uzyskać odpowiedzi: {exc}"
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)

    def _show_reply(self, answer, report=None):
        self.last_model_report = report or self.last_model_report
        self.history.append({"role": "assistant", "content": answer})
        self.persist()
        self.add_bubble(answer, "assistant")
        if self.settings.get("voice_output"):
            try:
                from plyer import tts
                tts.speak(answer)
            except Exception:
                pass
        self.chat_screen.status_text = "Gotowy do rozmowy"
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.12)

    def _show_error(self, message):
        self.chat_screen.status_text = message

    def show_model_report(self):
        report = self.last_model_report
        models = report.get("models_used") or []
        lines = ["MODELE UŻYTE W OSTATNIEJ ODPOWIEDZI", ""]
        if models:
            lines.extend("• " + str(name) for name in models)
        else:
            lines.append("Brak danych. Wyślij pytanie, aby zobaczyć raport.")
        judge = report.get("synthesis_model")
        lines.extend(["", "Model syntezy: " + (str(judge) if judge else "brak / synteza niedostępna")])
        errors = report.get("errors") or []
        if errors:
            lines.extend(["", "Problemy modeli:"])
            lines.extend("• {}: {}".format(item.get("model", "model"), item.get("error", "błąd")) for item in errors)
        for item in report.get("model_answers") or []:
            lines.extend(["", "ODPOWIEDŹ: " + str(item.get("model", "model")), str(item.get("answer", ""))[:1800]])
        content = Label(text="\n".join(lines), halign="left", valign="top")
        content.bind(size=lambda widget, size: setattr(widget, "text_size", (size[0] - 20, None)))
        from kivy.uix.scrollview import ScrollView
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(content)
        Popup(title="NEXUS / MODELE", content=scroll, size_hint=(0.92, 0.82)).open()

    def open_memory_manager(self):
        from kivy.uix.button import Button
        from kivy.uix.scrollview import ScrollView

        content = BoxLayout(orientation="vertical", padding=12, spacing=10)
        rows = BoxLayout(orientation="vertical", spacing=7, size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(rows)
        content.add_widget(scroll)

        popup = Popup(title="PAMIĘĆ NEXUSA", content=content, size_hint=(0.94, 0.82))

        def refresh():
            rows.clear_widgets()
            if not self.memory:
                rows.add_widget(Label(
                    text="Pamięć jest pusta. Dodaj informację, którą NEXUS ma pamiętać.",
                    size_hint_y=None, height=72
                ))
            for index, item in enumerate(list(self.memory)):
                line = BoxLayout(size_hint_y=None, height=64, spacing=5)
                label = Label(text=item, halign="left", valign="middle", size_hint_x=0.62)
                label.bind(size=lambda widget, size: setattr(widget, "text_size", (size[0], None)))
                edit = Button(text="EDYTUJ", size_hint_x=0.2)
                delete = Button(text="USUŃ", size_hint_x=0.18)
                edit.bind(on_release=lambda _btn, i=index: edit_memory(i))
                delete.bind(on_release=lambda _btn, i=index: delete_memory(i))
                line.add_widget(label)
                line.add_widget(edit)
                line.add_widget(delete)
                rows.add_widget(line)

        def edit_memory(index=None):
            from kivy.uix.textinput import TextInput
            is_new = index is None
            field = TextInput(
                text="" if is_new else self.memory[index],
                hint_text="Co NEXUS ma zapamiętać?",
                multiline=True,
                size_hint_y=1,
            )
            form = BoxLayout(orientation="vertical", padding=10, spacing=8)
            form.add_widget(field)
            actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
            save = Button(text="ZAPISZ")
            cancel = Button(text="ANULUJ")
            actions.add_widget(save)
            actions.add_widget(cancel)
            form.add_widget(actions)
            editor = Popup(title="NOWA INFORMACJA" if is_new else "EDYTUJ PAMIĘĆ",
                           content=form, size_hint=(0.9, 0.55))

            def save_item(*_):
                value = field.text.strip()[:500]
                if value:
                    if is_new:
                        if len(self.memory) >= 50:
                            self.popup("Limit pamięci", "Możesz zapisać maksymalnie 50 informacji.")
                            return
                        self.memory.append(value)
                    else:
                        self.memory[index] = value
                    self.persist()
                    refresh()
                editor.dismiss()

            save.bind(on_release=save_item)
            cancel.bind(on_release=editor.dismiss)
            editor.open()

        def delete_memory(index):
            del self.memory[index]
            self.persist()
            refresh()

        add = Button(text="DODAJ INFORMACJĘ", size_hint_y=None, height=46)
        close = Button(text="ZAMKNIJ", size_hint_y=None, height=42)
        add.bind(on_release=lambda *_: edit_memory())
        close.bind(on_release=popup.dismiss)
        content.add_widget(add)
        content.add_widget(close)
        refresh()
        popup.open()

    def confirm_clear_history(self):
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(Label(text="Usunąć całą lokalną historię rozmów?"))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        popup = Popup(title="Potwierdź", content=content, size_hint=(0.85, 0.3))
        yes = __import__("kivy.uix.button", fromlist=["Button"]).Button(text="Usuń")
        no = __import__("kivy.uix.button", fromlist=["Button"]).Button(text="Anuluj")
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        yes.bind(on_release=lambda *_: self._clear_history(popup))
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _clear_history(self, popup):
        self.history = []
        self.selected_image_path = None
        attachment_dir = APP_DIR / "attachments"
        if attachment_dir.exists():
            for item in attachment_dir.iterdir():
                if item.is_file():
                    try:
                        item.unlink()
                    except OSError:
                        pass
        self.persist()
        self.render_history()
        popup.dismiss()
        self.chat_screen.status_text = "Historia wyczyszczona"

    def popup(self, title, message):
        Popup(title=title, content=Label(text=message), size_hint=(0.85, 0.3)).open()


if __name__ == "__main__":
    NexusApp().run()
