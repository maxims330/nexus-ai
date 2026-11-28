__version__ = "0.2.0"

import json
import os
import threading
from pathlib import Path

import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen

# Ścieżki są ustawiane dopiero w NexusApp.build(), gdy Kivy zna
# prywatny, zapisywalny katalog danych aplikacji na Androidzie.
APP_DIR = None
SETTINGS_FILE = None
HISTORY_FILE = None

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    # Adres HTTPS zostanie ustawiony po wdrożeniu backendu.
    "api_url": "",
}

KV = r"""
#:import dp kivy.metrics.dp
<ChatBubble>:
    size_hint_y: None
    height: self.texture_size[1] + dp(22)
    text_size: self.width - dp(24), None
    padding: dp(12), dp(10)
    halign: "left"
    valign: "middle"
    color: (1, 1, 1, 1)
    canvas.before:
        Color:
            rgba: (0.20, 0.07, 0.09, 1) if self.role == "assistant" else (0.12, 0.14, 0.19, 1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: dp(12)
        spacing: dp(8)
        canvas.before:
            Color:
                rgba: (0.035, 0.04, 0.055, 1)
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "[b]NEXUS AI[/b]"
                markup: True
                font_size: "21sp"
                color: (1, 0.28, 0.32, 1)
                halign: "left"
            Button:
                text: "MODELE"
                size_hint_x: None
                width: dp(82)
                background_normal: ""
                background_color: (0.16, 0.16, 0.19, 1)
                on_release: app.show_model_report()
            Button:
                text: "USTAWIENIA"
                size_hint_x: None
                width: dp(112)
                background_normal: ""
                background_color: (0.35, 0.08, 0.11, 1)
                on_release: app.open_settings()
        ScrollView:
            id: scroll
            do_scroll_x: False
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                padding: dp(2), dp(4)
        Label:
            id: status
            text: root.status_text
            size_hint_y: None
            height: dp(22)
            color: (0.75, 0.75, 0.78, 1)
            font_size: "12sp"
        BoxLayout:
            size_hint_y: None
            height: dp(54)
            spacing: dp(8)
            TextInput:
                id: message_input
                hint_text: "Napisz do asystenta..."
                multiline: False
                background_color: (0.11, 0.12, 0.16, 1)
                foreground_color: (1, 1, 1, 1)
                cursor_color: (1, 0.3, 0.35, 1)
                padding: dp(12), dp(15)
                on_text_validate: app.send_message()
            Button:
                text: "Wyślij"
                size_hint_x: None
                width: dp(88)
                background_normal: ""
                background_color: (0.72, 0.10, 0.16, 1)
                on_release: app.send_message()

<SettingsScreen>:
    name: "settings"
    BoxLayout:
        orientation: "vertical"
        padding: dp(16)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: (0.035, 0.04, 0.055, 1)
            Rectangle:
                pos: self.pos
                size: self.size
        Label:
            text: "[b]PERSONALIZACJA NEXUS[/b]"
            markup: True
            size_hint_y: None
            height: dp(45)
            font_size: "20sp"
            color: (1, 0.28, 0.32, 1)
        Label:
            text: "Imię asystenta"
            size_hint_y: None
            height: dp(22)
            halign: "left"
        TextInput:
            id: assistant_name
            multiline: False
            size_hint_y: None
            height: dp(44)
        Label:
            text: "Styl odpowiedzi"
            size_hint_y: None
            height: dp(22)
            halign: "left"
        Spinner:
            id: personality
            text: "Przyjazny i konkretny"
            values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
            size_hint_y: None
            height: dp(44)
        Label:
            text: "Własne instrukcje dla AI"
            size_hint_y: None
            height: dp(22)
            halign: "left"
        TextInput:
            id: custom_instructions
            hint_text: "Np. odpowiadaj po polsku, prosto i bez lania wody..."
            size_hint_y: 0.35
        Label:
            text: "Adres backendu (serwera AI)"
            size_hint_y: None
            height: dp(22)
            halign: "left"
        TextInput:
            id: api_url
            multiline: False
            size_hint_y: None
            height: dp(44)
        Label:
            text: "Klucze API są przechowywane wyłącznie na serwerze."
            size_hint_y: None
            height: dp(34)
            font_size: "11sp"
            color: (0.85, 0.55, 0.58, 1)
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            Button:
                text: "Zapisz"
                background_normal: ""
                background_color: (0.72, 0.10, 0.16, 1)
                on_release: app.save_settings()
            Button:
                text: "Wróć do czatu"
                on_release: app.open_chat()
        Button:
            text: "Wyczyść historię rozmów"
            size_hint_y: None
            height: dp(44)
            background_normal: ""
            background_color: (0.25, 0.25, 0.29, 1)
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

    def build(self):
        global APP_DIR, SETTINGS_FILE, HISTORY_FILE
        APP_DIR = Path(self.user_data_dir)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE = APP_DIR / "settings.json"
        HISTORY_FILE = APP_DIR / "history.json"

        self.settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        self.history = load_json(HISTORY_FILE, [])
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
            "custom_instructions": ids.custom_instructions.text.strip()[:2000],
            "api_url": url,
        })
        self.persist()
        self.open_chat()
        self.chat_screen.status_text = "Ustawienia zapisane"

    def open_chat(self):
        self.sm.current = "chat"

    def send_message(self):
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        if not message:
            return
        if len(message) > 4000:
            self.popup("Wiadomość za długa", "Maksymalna długość wiadomości to 4000 znaków.")
            return
        field.text = ""
        self.history.append({"role": "user", "content": message})
        self.add_bubble(message, "user")
        self.persist()
        self.chat_screen.status_text = "NEXUS analizuje pytanie w kilku modelach..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        threading.Thread(target=self._request_reply, args=(message, history_snapshot, settings_snapshot), daemon=True).start()

    def _request_reply(self, message, history_snapshot, settings_snapshot):
        base = settings_snapshot.get("api_url", "").rstrip("/")
        if not base:
            Clock.schedule_once(lambda _dt: self._show_error("Najpierw skonfiguruj adres HTTPS serwera NEXUS w ustawieniach."), 0)
            return
        payload = {
            "message": message,
            "history": history_snapshot,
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

    def _show_reply(self, answer, report=None):
        self.last_model_report = report or self.last_model_report
        self.history.append({"role": "assistant", "content": answer})
        self.persist()
        self.add_bubble(answer, "assistant")
        self.chat_screen.status_text = "Gotowy do rozmowy"
        self.chat_screen.ids.scroll.scroll_y = 0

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
