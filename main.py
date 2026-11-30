
__version__ = "0.2.1"

import json
import os
import threading
from pathlib import Path

import requests
from kivy.app import App
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import ListProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen

# Ścieżki są ustawiane dopiero w NexusApp.build(), gdy Kivy zna
# prywatny, zapisywalny katalog danych aplikacji na Androidzie.
APP_DIR = None
SETTINGS_FILE = None
HISTORY_FILE = None
MEMORY_FILE = None
CONVERSATIONS_FILE = None

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    # Adres HTTPS zostanie ustawiony po wdrożeniu backendu.
    "api_url": "",
    "theme": "OBSIDIAN",
}

KV = r"""
#:import dp kivy.metrics.dp

<NexusButton@Button>:
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: app.theme_text
    bold: True
    canvas.before:
        Color:
            rgba: app.theme_button
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(11)]
        Color:
            rgba: app.theme_border
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(11))
            width: 1.05

<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(26)
    text_size: self.width - dp(28), None
    padding: dp(14), dp(12)
    halign: "left"
    valign: "middle"
    color: (0.94, 0.94, 0.97, 1)
    canvas.before:
        Color:
            rgba: app.bubble_assistant if self.role == "assistant" else app.bubble_user
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(15)]

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: dp(15), dp(12)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: app.theme_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(58)
            spacing: dp(10)
            BoxLayout:
                orientation: "vertical"
                spacing: dp(1)
                Label:
                    text: "[b]N E X U S[/b]"
                    markup: True
                    font_size: "23sp"
                    color: app.theme_accent
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "PERSONAL AI SYSTEM"
                    font_size: "9sp"
                    color: (0.48, 0.49, 0.54, 1)
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusButton:
                text: "+"
                size_hint_x: None
                width: dp(42)
                background_normal: ""
                background_color: app.theme_button_alt
                color: (0.95, 0.95, 0.97, 1)
                font_size: "22sp"
                on_release: app.confirm_new_chat()
            NexusButton:
                text: "MODELE"
                size_hint_x: None
                width: dp(78)
                background_normal: ""
                background_color: app.theme_button_alt
                color: (0.83, 0.84, 0.88, 1)
                font_size: "10sp"
                on_release: app.show_model_report()
            NexusButton:
                text: "⚙"
                size_hint_x: None
                width: dp(46)
                background_normal: ""
                background_color: (0.30, 0.045, 0.075, 1)
                font_size: "20sp"
                on_release: app.open_settings()
        BoxLayout:
            size_hint_y: None
            height: dp(1)
            canvas:
                Color:
                    rgba: (0.35, 0.07, 0.11, 1)
                Rectangle:
                    pos: self.pos
                    size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(72)
            orientation: "vertical"
            padding: dp(14), dp(9)
            spacing: dp(3)
            canvas.before:
                Color:
                    rgba: app.theme_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(13)]
            Label:
                text: "[b]WITAJ W NEXUS[/b]"
                markup: True
                font_size: "15sp"
                color: (0.93, 0.92, 0.94, 1)
                halign: "left"
                text_size: self.size
            Label:
                text: "Twoje centrum rozmów i inteligentnych modeli"
                font_size: "11sp"
                color: (0.57, 0.57, 0.62, 1)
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
                spacing: dp(10)
                padding: dp(2), dp(7)
        BoxLayout:
            size_hint_y: None
            height: dp(28)
            spacing: dp(7)
            Label:
                id: status
                text: root.status_text
                font_size: "10sp"
                color: (0.68, 0.54, 0.57, 1)
                halign: "left"
                text_size: self.size
            Label:
                text: "● ONLINE READY"
                size_hint_x: None
                width: dp(92)
                font_size: "9sp"
                color: (0.78, 0.22, 0.28, 1)
                halign: "right"
                text_size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(58)
            spacing: dp(8)
            padding: dp(7), dp(6)
            canvas.before:
                Color:
                    rgba: (0.065, 0.07, 0.09, 1)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(16)]
            TextInput:
                id: message_input
                hint_text: "Wpisz wiadomość..."
                multiline: False
                background_normal: ""
                background_active: ""
                background_color: app.theme_button_alt
                foreground_color: (0.95, 0.95, 0.97, 1)
                hint_text_color: (0.43, 0.44, 0.49, 1)
                cursor_color: (0.96, 0.20, 0.27, 1)
                padding: dp(10), dp(17)
                on_text_validate: app.send_message()
            NexusButton:
                text: "WYŚLIJ"
                size_hint_x: None
                width: dp(82)
                background_normal: ""
                background_color: app.theme_button
                font_size: "12sp"
                id: send_button
                on_release: app.send_message()

<SettingsScreen>:
    name: "settings"
    BoxLayout:
        orientation: "vertical"
        padding: dp(18), dp(14)
        spacing: dp(11)
        canvas.before:
            Color:
                rgba: app.theme_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(52)
            orientation: "vertical"
            Label:
                text: "[b]SYSTEM SETTINGS[/b]"
                markup: True
                font_size: "21sp"
                color: app.theme_accent
                halign: "left"
                text_size: self.size
            Label:
                text: "Konfiguracja Twojego NEXUSA"
                font_size: "11sp"
                color: (0.52, 0.53, 0.58, 1)
                halign: "left"
                text_size: self.size
        Label:
            text: "PROFIL ASYSTENTA"
            size_hint_y: None
            height: dp(22)
            font_size: "10sp"
            color: app.theme_accent
            halign: "left"
            text_size: self.size
        TextInput:
            id: assistant_name
            hint_text: "Nazwa asystenta"
            multiline: False
            size_hint_y: None
            height: dp(46)
            background_normal: ""
            background_active: ""
            background_color: app.theme_button_alt
            foreground_color: (0.95, 0.95, 0.97, 1)
            cursor_color: (0.96, 0.20, 0.27, 1)
            padding: dp(12), dp(13)
        Spinner:
            id: personality
            text: "Przyjazny i konkretny"
            values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
            size_hint_y: None
            height: dp(46)
            background_normal: ""
            background_color: app.theme_button_alt
            color: app.theme_text
        Label:
            text: "MOTYW INTERFEJSU"
            size_hint_y: None
            height: dp(22)
            font_size: "10sp"
            color: app.theme_accent
            halign: "left"
            text_size: self.size
        Spinner:
            id: theme
            text: "OBSIDIAN"
            values: ("OBSIDIAN", "PHANTOM", "REACTOR", "EMBER", "BLOODLINE")
            size_hint_y: None
            height: dp(44)
            background_normal: ""
            background_color: app.theme_button_alt
            color: app.theme_text
        Label:
            text: "WŁASNE INSTRUKCJE"
            size_hint_y: None
            height: dp(22)
            font_size: "10sp"
            color: app.theme_accent
            halign: "left"
            text_size: self.size
        TextInput:
            id: custom_instructions
            hint_text: "Jak NEXUS ma się zachowywać?"
            multiline: True
            size_hint_y: 0.22
            background_normal: ""
            background_active: ""
            background_color: app.theme_button_alt
            foreground_color: (0.95, 0.95, 0.97, 1)
            cursor_color: (0.96, 0.20, 0.27, 1)
            padding: dp(12), dp(12)
        Label:
            text: "POŁĄCZENIE Z SERWEREM"
            size_hint_y: None
            height: dp(22)
            font_size: "10sp"
            color: app.theme_accent
            halign: "left"
            text_size: self.size
        TextInput:
            id: api_url
            hint_text: "https://adres-twojego-serwera"
            multiline: False
            size_hint_y: None
            height: dp(46)
            background_normal: ""
            background_active: ""
            background_color: app.theme_button_alt
            foreground_color: (0.95, 0.95, 0.97, 1)
            cursor_color: (0.96, 0.20, 0.27, 1)
            padding: dp(12), dp(13)
        Label:
            text: "Klucze API pozostają na serwerze. Aplikacja łączy się przez HTTPS."
            size_hint_y: None
            height: dp(32)
            font_size: "10sp"
            color: (0.52, 0.53, 0.58, 1)
            halign: "left"
            text_size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            NexusButton:
                text: "ZAPISZ"
                background_normal: ""
                background_color: app.theme_button
                on_release: app.save_settings()
            NexusButton:
                text: "WRÓĆ"
                background_normal: ""
                background_color: app.theme_button_alt
                on_release: app.open_chat()
        NexusButton:
            text: "ARCHIWUM ROZMÓW"
            size_hint_y: None
            height: dp(42)
            background_normal: ""
            background_color: app.theme_button_alt
            on_release: app.open_conversations()
        NexusButton:
            text: "PAMIĘĆ NEXUSA"
            size_hint_y: None
            height: dp(42)
            background_normal: ""
            background_color: app.theme_button
            on_release: app.open_memory_manager()
        NexusButton:
            text: "WYCZYŚĆ HISTORIĘ"
            size_hint_y: None
            height: dp(42)
            background_normal: ""
            background_color: app.theme_button_alt
            on_release: app.confirm_clear_history()
"""

class ChatBubble(Label):
    role = StringProperty("assistant")


class ChatScreen(Screen):
    status_text = StringProperty("Gotowy do rozmowy")


class SettingsScreen(Screen):
    pass


def load_json(path, default):
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, type(default)) else default.copy()
    except (OSError, ValueError):
        return default.copy()


class NexusApp(App):
    title = "NEXUS AI"
    theme_bg = ListProperty([0.018, 0.02, 0.028, 1])
    theme_panel = ListProperty([0.055, 0.045, 0.06, 1])
    theme_accent = ListProperty([0.96, 0.19, 0.25, 1])
    theme_button = ListProperty([0.35, 0.045, 0.085, 1])
    theme_button_alt = ListProperty([0.11, 0.11, 0.15, 1])
    theme_text = ListProperty([0.95, 0.95, 0.97, 1])
    theme_muted = ListProperty([0.52, 0.53, 0.58, 1])
    theme_border = ListProperty([0.55, 0.08, 0.14, 1])
    bubble_assistant = ListProperty([0.19, 0.045, 0.065, 1])
    bubble_user = ListProperty([0.105, 0.12, 0.16, 1])

    def apply_theme(self, name=None):
        name = (name or self.settings.get("theme") or "OBSIDIAN").upper()
        palettes = {
            "OBSIDIAN": {"bg": (0.018,0.02,0.028,1), "panel": (0.055,0.045,0.06,1), "accent": (0.96,0.19,0.25,1), "button": (0.35,0.045,0.085,1), "alt": (0.11,0.11,0.15,1), "border": (0.55,0.08,0.14,1)},
            "PHANTOM": {"bg": (0.025,0.018,0.052,1), "panel": (0.065,0.045,0.105,1), "accent": (0.67,0.43,1,1), "button": (0.25,0.105,0.43,1), "alt": (0.12,0.09,0.19,1), "border": (0.42,0.25,0.72,1)},
            "REACTOR": {"bg": (0.012,0.035,0.042,1), "panel": (0.035,0.075,0.085,1), "accent": (0.16,0.91,0.88,1), "button": (0.035,0.34,0.35,1), "alt": (0.07,0.16,0.18,1), "border": (0.12,0.57,0.58,1)},
            "EMBER": {"bg": (0.04,0.025,0.018,1), "panel": (0.09,0.055,0.035,1), "accent": (1,0.61,0.22,1), "button": (0.43,0.19,0.045,1), "alt": (0.17,0.11,0.075,1), "border": (0.68,0.34,0.09,1)},
            "BLOODLINE": {"bg": (0.025,0.012,0.018,1), "panel": (0.075,0.025,0.04,1), "accent": (1,0.12,0.22,1), "button": (0.43,0.025,0.075,1), "alt": (0.16,0.055,0.08,1), "border": (0.72,0.06,0.14,1)},
        }
        palette = palettes.get(name, palettes["OBSIDIAN"])
        self.theme_bg = palette["bg"]
        self.theme_panel = palette["panel"]
        self.theme_accent = palette["accent"]
        self.theme_button = palette["button"]
        self.theme_button_alt = palette["alt"]
        self.theme_border = palette["border"]
        self.bubble_assistant = palette["panel"]
        self.bubble_user = palette["alt"]
        self.settings["theme"] = name if name in palettes else "OBSIDIAN"
        Window.clearcolor = self.theme_bg

    def build(self):
        global APP_DIR, SETTINGS_FILE, HISTORY_FILE, MEMORY_FILE, CONVERSATIONS_FILE
        APP_DIR = Path(self.user_data_dir)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE = APP_DIR / "settings.json"
        HISTORY_FILE = APP_DIR / "history.json"
        MEMORY_FILE = APP_DIR / "memory.json"
        CONVERSATIONS_FILE = APP_DIR / "conversations.json"
        Window.softinput_mode = "resize"

        self.settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        self.settings.setdefault("theme", "OBSIDIAN")
        self.apply_theme(self.settings.get("theme"))
        self.request_in_progress = False
        self.history = load_json(HISTORY_FILE, [])
        self.memory = load_json(MEMORY_FILE, [])
        self.conversations = load_json(CONVERSATIONS_FILE, [])
        self.conversations = [item for item in self.conversations if isinstance(item, dict) and isinstance(item.get("history"), list)]
        self.memory = [item[:500] for item in self.memory if isinstance(item, str) and item.strip()][:50]
        self.history = [m for m in self.history if isinstance(m, dict)
                        and m.get("role") in ("user", "assistant")
                        and isinstance(m.get("content"), str)]
        self.last_model_report = {"models_used": [], "model_answers": [], "synthesis_model": None, "errors": []}
        Builder.load_string(KV)
        self.sm = ScreenManager()
        self.chat_screen = ChatScreen()
        self.settings_screen = SettingsScreen()
        self.sm.add_widget(self.chat_screen)
        self.sm.add_widget(self.settings_screen)
        Clock.schedule_once(lambda _dt: self.render_history(), 0)
        return self.sm

    def persist(self):
        SETTINGS_FILE.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")
        HISTORY_FILE.write_text(json.dumps(self.history[-100:], ensure_ascii=False, indent=2), encoding="utf-8")
        MEMORY_FILE.write_text(json.dumps(self.memory, ensure_ascii=False, indent=2), encoding="utf-8")
        CONVERSATIONS_FILE.write_text(json.dumps(self.conversations[-100:], ensure_ascii=False, indent=2), encoding="utf-8")

    def render_history(self):
        container = self.chat_screen.ids.messages
        container.clear_widgets()
        if not self.history:
            self.add_bubble("Cześć! Jestem NEXUS. Napisz, w czym mogę pomóc.", "assistant")
        else:
            for item in self.history[-100:]:
                self.add_bubble(item["content"], item["role"])
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.1)

    def add_bubble(self, text, role):
        bubble = ChatBubble(text=text, role=role, size_hint_x=0.94)
        self.chat_screen.ids.messages.add_widget(bubble)

    def open_settings(self):
        ids = self.settings_screen.ids
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.theme.text = self.settings.get("theme", "OBSIDIAN")
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        self.sm.current = "settings"

    def save_settings(self):
        ids = self.settings_screen.ids
        name = ids.assistant_name.text.strip()[:32] or "NEXUS"
        url = ids.api_url.text.strip().rstrip("/")
        if not url.startswith("https://"):
            self.popup("Nieprawidłowy adres", "NEXUS wymaga bezpiecznego adresu HTTPS wdrożonego serwera.")
            return
        self.settings.update({
            "assistant_name": name,
            "personality": ids.personality.text,
            "theme": ids.theme.text,
            "custom_instructions": ids.custom_instructions.text.strip()[:2000],
            "api_url": url,
        })
        self.apply_theme(ids.theme.text)
        self.persist()
        self.open_chat()
        self.chat_screen.status_text = "Ustawienia zapisane"

    def open_chat(self):
        self.sm.current = "chat"
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.message_input, "focus", True), 0.25)

    def confirm_new_chat(self):
        if not self.history:
            self.chat_screen.ids.message_input.focus = True
            return
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(Label(text="Rozpocząć nową rozmowę? Obecna zostanie zachowana w archiwum."))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        popup = Popup(title="NOWA ROZMOWA", content=content, size_hint=(0.88, 0.32))
        yes = __import__("kivy.uix.button", fromlist=["Button"]).Button(text="NOWA ROZMOWA")
        no = __import__("kivy.uix.button", fromlist=["Button"]).Button(text="ANULUJ")
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        yes.bind(on_release=lambda *_: self._start_new_chat(popup))
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _start_new_chat(self, popup=None):
        if self.history:
            first = next((m.get("content", "") for m in self.history if m.get("role") == "user"), "Rozmowa NEXUS")
            self.conversations.append({"title": first[:55] or "Rozmowa NEXUS", "history": list(self.history)})
        self.history = []
        self.persist()
        self.render_history()
        self.chat_screen.status_text = "Nowa rozmowa"
        if popup:
            popup.dismiss()
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.message_input, "focus", True), 0.25)

    def open_conversations(self):
        from kivy.uix.button import Button
        from kivy.uix.scrollview import ScrollView
        content = BoxLayout(orientation="vertical", padding=10, spacing=8)
        rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=7)
        rows.bind(minimum_height=rows.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(rows)
        content.add_widget(scroll)
        popup = Popup(title="ARCHIWUM ROZMÓW", content=content, size_hint=(0.92, 0.78))
        if not self.conversations:
            rows.add_widget(Label(text="Nie ma jeszcze zapisanych rozmów.", size_hint_y=None, height=48))
        for index, conversation in enumerate(list(self.conversations)):
            button = Button(text=conversation.get("title", "Rozmowa NEXUS"), size_hint_y=None, height=48)
            button.bind(on_release=lambda _btn, i=index: restore_conversation(i))
            rows.add_widget(button)
        close = Button(text="ZAMKNIJ", size_hint_y=None, height=42)
        close.bind(on_release=popup.dismiss)
        content.add_widget(close)

        def restore_conversation(index):
            self.history = list(self.conversations[index].get("history", []))
            self.conversations.pop(index)
            self.persist()
            self.render_history()
            self.chat_screen.status_text = "Przywrócono rozmowę"
            popup.dismiss()
            self.open_chat()
        popup.open()

    def send_message(self):
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        if not message:
            return
        if self.request_in_progress:
            self.chat_screen.status_text = "NEXUS nadal przygotowuje odpowiedź. Chwilka..."
            return
        if len(message) > 4000:
            self.popup("Wiadomość za długa", "Maksymalna długość wiadomości to 4000 znaków.")
            return
        self.request_in_progress = True
        self.chat_screen.ids.send_button.disabled = True
        self.chat_screen.ids.send_button.opacity = 0.55
        field.text = ""
        field.focus = True
        self.history.append({"role": "user", "content": message})
        self.add_bubble(message, "user")
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.08)
        Clock.schedule_once(lambda _dt: setattr(field, "focus", True), 0.12)
        self.persist()
        self.chat_screen.status_text = "NEXUS analizuje pytanie w kilku modelach..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        try:
            worker = threading.Thread(target=self._request_reply, args=(message, history_snapshot, settings_snapshot, memory_snapshot), daemon=True)
            worker.start()
        except Exception as exc:
            self._show_error("Nie udało się uruchomić zapytania: " + str(exc))

    def _request_reply(self, message, history_snapshot, settings_snapshot, memory_snapshot):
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
        except Exception as exc:
            error = f"Wystąpił nieoczekiwany błąd zapytania: {exc}"
            Clock.schedule_once(lambda _dt: self._show_error(error), 0)

    def _show_reply(self, answer, report=None):
        self.request_in_progress = False
        self.chat_screen.ids.send_button.disabled = False
        self.chat_screen.ids.send_button.opacity = 1
        self.last_model_report = report or self.last_model_report
        self.history.append({"role": "assistant", "content": answer})
        self.persist()
        self.add_bubble(answer, "assistant")
        self.chat_screen.status_text = "Gotowy do rozmowy"
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.1)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.message_input, "focus", True), 0.15)

    def _show_error(self, message):
        self.request_in_progress = False
        self.chat_screen.ids.send_button.disabled = False
        self.chat_screen.ids.send_button.opacity = 1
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
        self.persist()
        self.render_history()
        popup.dismiss()
        self.chat_screen.status_text = "Historia wyczyszczona"

    def popup(self, title, message):
        Popup(title=title, content=Label(text=message), size_hint=(0.85, 0.3)).open()


if __name__ == "__main__":
    NexusApp().run()