__version__ = "0.2.5"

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
}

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
            text: "Osobisty asystent AI"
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
            height: dp(48)
            spacing: dp(8)
            Label:
                text: "NEXUS"
                bold: True
                color: C_TEXT
                halign: "left"
                text_size: self.size
                valign: "middle"
            Button:
                text: "Nowa"
                size_hint_x: None
                width: dp(72)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.new_conversation()
            Button:
                text: "Historia"
                size_hint_x: None
                width: dp(84)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.open_history()
            Button:
                text: "Ustawienia"
                size_hint_x: None
                width: dp(96)
                background_normal: ""
                background_color: C_PANEL
                on_release: app.open_settings()
        Label:
            text: root.status_text
            size_hint_y: None
            height: dp(22)
            color: C_MUTED
            font_size: "12sp"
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
            height: dp(52)
            spacing: dp(8)
            TextInput:
                id: message_input
                hint_text: "Napisz do NEXUS..."
                multiline: False
                foreground_color: C_TEXT
                cursor_color: C_ACCENT
                background_color: C_PANEL
                on_text_validate: app.send_message()
            Button:
                id: cancel_btn
                text: "Stop"
                size_hint_x: None
                width: dp(72)
                background_normal: ""
                background_color: C_PANEL
                color: C_MUTED
                disabled: True
                opacity: 0.45
                on_release: app.cancel_generation()
            Button:
                text: "Wyślij"
                size_hint_x: None
                width: dp(92)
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
    canvas.before:
        Color:
            rgba: C_BG
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        orientation: "vertical"
        padding: dp(14)
        spacing: dp(8)
        Label:
            text: "Ustawienia NEXUS"
            size_hint_y: None
            height: dp(36)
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
            height: dp(20)
            color: C_MUTED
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
            text: "Osobowość"
            size_hint_y: None
            height: dp(20)
            color: C_MUTED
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
            text: "Własne instrukcje"
            size_hint_y: None
            height: dp(20)
            color: C_MUTED
        TextInput:
            id: custom_instructions
            size_hint_y: 0.22
            foreground_color: C_TEXT
            background_color: C_PANEL
        Label:
            text: "Adres backendu (HTTPS w produkcji)"
            size_hint_y: None
            height: dp(20)
            color: C_MUTED
        TextInput:
            id: api_url
            multiline: False
            size_hint_y: None
            height: dp(42)
            foreground_color: C_TEXT
            background_color: C_PANEL
        Label:
            text: "Opcjonalny klucz dostępu (NEXUS_API_KEY)"
            size_hint_y: None
            height: dp(20)
            color: C_MUTED
        TextInput:
            id: api_key
            multiline: False
            password: True
            size_hint_y: None
            height: dp(42)
            foreground_color: C_TEXT
            background_color: C_PANEL
        Label:
            text: "Klucze Groq/Cloudflare tylko na serwerze."
            size_hint_y: None
            height: dp(28)
            color: C_MUTED
            font_size: "11sp"
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            Button:
                text: "Zapisz"
                background_normal: ""
                background_color: C_ACCENT
                on_release: app.save_settings()
            Button:
                text: "Czat"
                background_normal: ""
                background_color: C_PANEL
                on_release: app.open_chat()
        Button:
            text: "Wyczyść aktywną rozmowę"
            size_hint_y: None
            height: dp(44)
            background_normal: ""
            background_color: (0.25, 0.08, 0.10, 1)
            on_release: app.confirm_clear_history()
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


class HistoryScreen(Screen):
    pass


class SettingsScreen(Screen):
    pass


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default.copy() if isinstance(default, dict) else list(default)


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
                    msg = "Backend OK · {} model(e) na cooldown".format(cooling)
                else:
                    msg = "Backend rozgrzany"
                Clock.schedule_once(
                    lambda _dt, text=msg: setattr(self.chat_screen, "status_text", text),
                    0,
                )
        except requests.RequestException:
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

    def open_history(self):
        container = self.history_screen.ids.conversation_list
        container.clear_widgets()
        for conv in self.conversations:
            title = conv.get("title") or "Rozmowa"
            count = len(conv.get("messages") or [])
            btn = Button(
                text="{} ({})".format(title, count),
                size_hint_y=None,
                height="44dp",
                background_normal="",
                background_color=C_PANEL,
                color=C_TEXT,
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
                self.add_bubble(item["content"], item["role"])
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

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

    def open_settings(self):
        ids = self.settings_screen.ids
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.api_key.text = self.settings.get("api_key", "")
        ids.build_info.text = "Wersja aplikacji {} · pakiet z buildu APK".format(__version__)
        self.sm.current = "settings"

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
        })
        self.persist()
        self.open_chat()
        self.chat_screen.status_text = "Ustawienia zapisane"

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

        # Unique: answer clock/math/diag on-device before any network / free quota.
        local = try_local_answer(
            message,
            assistant_name=self.settings.get("assistant_name", "NEXUS"),
            app_version=__version__,
        )
        if local is not None and (local.get("answer") or "").strip():
            answer = local["answer"].strip()
            provenance = "via local:instant · 0 quota"
            display = "{}\n\n· {}".format(answer, provenance)
            self.add_bubble(display, "assistant")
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
                    shown = final_reply
                    if self._last_provenance:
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
        if self._last_provenance and self._last_provenance not in answer:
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
        self._stream_bubble = None
        self._stream_text = ""
        self._last_provenance = ""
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
