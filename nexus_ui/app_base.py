"""NEXUS AI Kivy application base — multi-chat, themes, screens."""

from __future__ import annotations

from pathlib import Path

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.screenmanager import ScreenManager, SlideTransition
from kivy.uix.widget import Widget

from nexus_ui.conversations import ConversationStore
from nexus_ui.kv_layout import KV
from nexus_ui.settings_mixin import SettingsMixin
from nexus_ui.storage import (
    DEFAULT_SETTINGS,
    is_valid_backend_url,
    load_json,
    migrate_backend_url,
    sanitize_history,
    legacy_pinned_facts,
    normalize_response_length,
    sanitize_memory,
    save_json,
)
from nexus_ui.themes import (
    DEFAULT_THEME,
    THEME_ORDER,
    THEMES,
    normalize_theme,
)
from nexus_ui.safe_area import system_insets
from nexus_ui.widgets import (
    ChatEntry,
    ChatScreen,
    HistoryScreen,
    NavScrim,
    SettingsDrawer,
    SettingsScreen,
    SplashScreen,
)


class NexusAppBase(SettingsMixin, App):
    title = "NEXUS AI"

    # Pixels cleared under the status / nav bars (Android). Used from KV.
    safe_top = NumericProperty(0)
    safe_bottom = NumericProperty(0)

    c_bg = ListProperty([0.04, 0.055, 0.065, 1])
    c_panel = ListProperty([0.045, 0.065, 0.078, 1])
    c_card = ListProperty([0.075, 0.105, 0.125, 1])
    c_card_press = ListProperty([0.11, 0.16, 0.18, 1])
    c_accent = ListProperty([0.09, 0.42, 0.39, 1])
    c_accent_press = ListProperty([0.12, 0.53, 0.48, 1])
    c_accent_line = ListProperty([0.36, 0.86, 0.76, 0.9])
    c_text = ListProperty([0.91, 0.96, 0.96, 1])
    c_muted = ListProperty([0.48, 0.72, 0.70, 1])
    c_hint = ListProperty([0.39, 0.49, 0.52, 1])
    c_cursor = ListProperty([0.42, 0.88, 0.78, 1])
    c_user_bar = ListProperty([0.34, 0.48, 0.51, 0.75])
    c_assistant_bar = ListProperty([0.34, 0.83, 0.73, 0.88])
    c_divider = ListProperty([0.20, 0.43, 0.43, 0.75])
    c_overlay = ListProperty([0, 0, 0, 0.45])
    c_splash_tint = ListProperty([1, 1, 1, 0.82])
    c_chat_tint = ListProperty([1, 1, 1, 0.55])

    # Vertical gradient (top -> bottom) used by active accent elements.
    accent_gradient = ObjectProperty(None, allownone=True)
    accent_gradient_press = ObjectProperty(None, allownone=True)
    # Lighter lavender -> accent gradient for small icons on black.
    icon_gradient = ObjectProperty(None, allownone=True)
    # White = no tint (other themes keep flat colours); light lavender sheen for violet.
    sheen_color = ListProperty([1, 1, 1, 0])

    theme_name = StringProperty(DEFAULT_THEME)
    drawer_open = BooleanProperty(False)

    # Settings screen state (see settings_actions.SettingsActionsMixin).
    _settings_loading = False
    _persist_event = None
    _persist_pending = False

    def build(self):
        Window.clearcolor = THEMES[DEFAULT_THEME]["bg"]
        Window.softinput_mode = "below_target"
        top, bottom = system_insets()
        self.safe_top = top
        self.safe_bottom = bottom

        data_dir = Path(self.user_data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = data_dir / "settings.json"
        self.history_path = data_dir / "history.json"
        self.memory_path = data_dir / "memory.json"
        self.conversations_path = data_dir / "conversations.json"

        icon = Path(__file__).resolve().parent.parent / "assets" / "nexus_icon.png"
        if icon.is_file():
            self.icon = str(icon)

        self.settings = load_json(self.settings_path, DEFAULT_SETTINGS)
        self.settings["response_length"] = normalize_response_length(
            self.settings.get("response_length")
        )
        raw_url = str(self.settings.get("api_url") or "").strip()
        url = migrate_backend_url(raw_url)
        self.settings["api_url"] = url
        if url != raw_url.rstrip("/"):
            # Stale default (e.g. the old -042 service) or invalid value: persist the fix.
            save_json(self.settings_path, self.settings)

        self.conversations = ConversationStore(self.conversations_path)
        legacy = sanitize_history(load_json(self.history_path, []))
        active = self.conversations.active()
        if legacy and not active.get("messages"):
            self.conversations.set_messages(active["id"], legacy)
            active = self.conversations.active()

        self.history = list(active.get("messages") or [])
        # Carry over the conversation that was open in Nexus <= 0.3.5.
        legacy_active = str(self.settings.get("active_conversation_id") or "").strip()
        if legacy_active and legacy_active != self.conversations.active_id:
            if self.conversations.set_active(legacy_active) is not None:
                active = self.conversations.active()
                self.history = list(active.get("messages") or [])

        self.memory = sanitize_memory(load_json(self.memory_path, []))
        if not self.memory:
            migrated_memory = legacy_pinned_facts(self.settings, data_dir / "pinned_facts.json")
            if migrated_memory:
                self.memory = migrated_memory
                save_json(self.memory_path, self.memory)
        self.pending_attachments: list[dict] = []
        self.model_options = [{"id": "auto", "label": "Automatyczny"}]
        self.model_display_to_id = {self.model_options[0]["label"]: "auto"}
        self.request_in_progress = False
        self.last_model_report = {
            "models_used": [],
            "model_answers": [],
            "synthesis_model": None,
            "errors": [],
        }

        theme = normalize_theme(self.settings.get("theme"))
        self.settings["theme"] = theme
        self._apply_theme_colors(theme)

        Builder.load_string(KV)

        self.root_layout = FloatLayout()
        self.sm = ScreenManager(
            size_hint=(1, 1),
            pos_hint={"x": 0, "y": 0},
            transition=SlideTransition(duration=0.18),
        )
        self.splash_screen = SplashScreen()
        self.chat_screen = ChatScreen()
        self.history_screen = HistoryScreen()
        self.settings_screen = SettingsScreen()
        for screen in (
            self.splash_screen,
            self.chat_screen,
            self.history_screen,
            self.settings_screen,
        ):
            self.sm.add_widget(screen)
        self.sm.current = "splash"
        self.root_layout.add_widget(self.sm)

        self.scrim = NavScrim(size_hint=(1, 1), opacity=0)
        self.scrim.bind(on_touch_down=self._on_scrim_touch)
        self.root_layout.add_widget(self.scrim)

        drawer_w = self._drawer_width()
        self.drawer = SettingsDrawer(size_hint=(None, 1), width=drawer_w, x=-drawer_w, y=0)
        self.root_layout.add_widget(self.drawer)
        Window.bind(width=self._on_window_width)
        Window.bind(on_keyboard=self._on_back_key)

        self._sync_chat_header()
        # Log markers (logcat on Android) used by the CI emulator smoke test.
        self._ui_ready_logged = False
        self.sm.bind(current=self._log_screen)
        self.bind(drawer_open=self._log_drawer)
        # CI-only smoke inbox: inert unless smoke_flag exists in app-private storage.
        Clock.schedule_interval(self._poll_smoke_inbox, 0.5)
        # Startup work is isolated: a failed optional task must not terminate the UI.
        Clock.schedule_once(lambda _dt: self._run_startup_task("render_history", self.render_history), 0)
        Clock.schedule_once(lambda _dt: self._run_startup_task("finish_splash", self._finish_splash), 1.1)
        Clock.schedule_once(lambda _dt: self._run_startup_task("load_models", self.refresh_available_models), 0.6)
        Clock.schedule_once(lambda _dt: self._run_startup_task("probe_backend", lambda: self.probe_backend(silent=True)), 1.0)
        return self.root_layout

    def _run_startup_task(self, task_name: str, callback) -> None:
        try:
            callback()
        except Exception:
            import logging
            logging.getLogger("NEXUS.startup").exception("Startup task failed: %s", task_name)
            try:
                from kivy.logger import Logger
                Logger.exception("NEXUS: startup task failed: %s" % task_name)
            except Exception:
                pass
            if hasattr(self, "splash_screen"):
                try:
                    self.sm.current = "splash"
                    self.splash_screen.ids.startup_error.text = "Błąd uruchamiania. Zapisano raport diagnostyczny."
                except Exception:
                    pass

    def _sync_chat_header(self) -> None:
        active = self.conversations.active()
        self.chat_screen.chat_title = str(active.get("title") or "Nowa rozmowa")
        model = self.settings.get("preferred_model", "auto")
        self.chat_screen.model_label = str(model)
        name = str(self.settings.get("assistant_name") or "").strip() or "NEXUS"
        self.chat_screen.input_hint = "Zapytaj " + name
        self.chat_screen.model_display = self._model_display_name(model, assistant_name=name)
        # Only look tappable when there is more than one real choice.
        self.chat_screen.model_selectable = self._model_picker_available()
        self.chat_screen.empty = not self.history
        initial = name[:1].upper() or "N"
        for target in (getattr(self, "drawer", None), getattr(self, "settings_screen", None)):
            if target is not None:
                target.profile_name = name
                target.profile_initial = initial

    def _model_picker_available(self) -> bool:
        options = getattr(self, "model_options", None) or []
        return len(options) > 1

    def _model_display_name(self, model, assistant_name=None) -> str:
        """Short friendly name for the top-bar pill (no fake 'Auto' dropdown)."""
        model = str(model or "auto")
        name = str(assistant_name or self.settings.get("assistant_name") or "").strip() or "NEXUS"
        if model == "auto":
            # Single automatic mode: show the assistant, not a fake model picker label.
            text = name
        else:
            text = model
            for option in getattr(self, "model_options", []) or []:
                if option.get("id") == model:
                    text = str(option.get("label") or model)
                    break
            text = text.replace("(zalecany)", "").replace("(niedostępny)", "").strip()
            text = text.split(" · ")[0].split("/")[-1]
        return text if len(text) <= 24 else text[:23] + "…"

    def _apply_theme_colors(self, key: str) -> None:
        key = normalize_theme(key)
        palette = THEMES[key]
        self.theme_name = key
        self.c_bg = list(palette["bg"])
        self.c_panel = list(palette["panel"])
        self.c_card = list(palette["card"])
        self.c_card_press = list(palette["card_press"])
        self.c_accent = list(palette["accent"])
        self.c_accent_press = list(palette["accent_press"])
        self.c_accent_line = list(palette["accent_line"])
        self.c_text = list(palette["text"])
        self.c_muted = list(palette["muted"])
        self.c_hint = list(palette["hint"])
        self.c_cursor = list(palette["cursor"])
        self.c_user_bar = list(palette["user_bar"])
        self.c_assistant_bar = list(palette["assistant_bar"])
        self.c_divider = list(palette["divider"])
        self.c_overlay = list(palette["overlay"])
        self.c_splash_tint = list(palette["splash_tint"])
        self.c_chat_tint = list(palette["chat_tint"])
        Window.clearcolor = palette["bg"]
        from nexus_ui.gradients import shade, vertical_gradient

        top = palette.get("grad_top", shade(palette["accent"], 1.12))
        bottom = palette.get("grad_bottom", shade(palette["accent"], 0.55))
        self.accent_gradient = vertical_gradient(top, bottom)
        self.accent_gradient_press = vertical_gradient(shade(top, 0.82), shade(bottom, 0.82))
        self.sheen_color = list(palette.get("sheen", (1, 1, 1, 1)))[:3] + [0.30]
        self.icon_gradient = vertical_gradient(
            palette.get("accent_line", top), shade(palette["accent"], 1.08)
        )

    def apply_theme(self, key: str, persist: bool = True) -> None:
        key = normalize_theme(key)
        self._apply_theme_colors(key)
        self.settings["theme"] = key
        if persist:
            self.persist()
        self.render_history()

    def cycle_theme(self) -> None:
        try:
            idx = THEME_ORDER.index(self.theme_name)
        except ValueError:
            idx = 0
        self.apply_theme(THEME_ORDER[(idx + 1) % len(THEME_ORDER)])
        self.chat_screen.status_text = "Motyw: " + THEMES[self.theme_name]["label"]

    def persist(self) -> None:
        save_json(self.settings_path, self.settings)
        save_json(self.memory_path, self.memory)
        active_id = self.conversations.active_id
        if active_id:
            self.conversations.set_messages(active_id, self.history)
        from nexus_ui.memory import HISTORY_STORE_LIMIT

        save_json(self.history_path, self.history[-HISTORY_STORE_LIMIT:])

    @staticmethod
    def _marker(text: str) -> None:
        try:
            print(text, flush=True)
        except Exception:
            pass

    def _log_screen(self, _sm, name) -> None:
        self._marker("NEXUS_SCREEN_{}".format(str(name).upper()))
        if name == "chat" and not self._ui_ready_logged:
            self._ui_ready_logged = True
            self._marker("NEXUS_UI_READY screen=chat")

    def _log_drawer(self, _app, value) -> None:
        self._marker("NEXUS_DRAWER_OPEN" if value else "NEXUS_DRAWER_CLOSED")

    def _smoke_paths(self):
        root = Path(self.user_data_dir)
        return root / "smoke_flag", root / "smoke_inbox.txt"

    def _poll_smoke_inbox(self, _dt=0) -> None:
        """CI emulator smoke only: send one line from smoke_inbox.txt via send_message().

        Inert unless CI created smoke_flag in app-private storage with `adb run-as`
        (impossible on a user's phone without root/debuggable access).
        """
        try:
            flag, inbox = self._smoke_paths()
            if not flag.is_file() or not inbox.is_file():
                return
            message = inbox.read_text(encoding="utf-8").strip()
            try:
                inbox.unlink()
            except OSError:
                pass
        except Exception:
            return
        if not message or self.request_in_progress or self.sm.current != "chat":
            return
        self._marker("NEXUS_SMOKE_INBOX " + message[:80])
        try:
            self.chat_screen.ids.message_input.text = message
        except Exception:
            return
        self.send_message()

    def _finish_splash(self, _dt=0) -> None:
        if self.sm.current == "splash":
            self.sm.current = "chat"

    def _on_back_key(self, _window, key, *_args):
        """Android back button / Esc: close the drawer, leave sub-screens, else exit."""
        if key != 27:
            return False
        if self.drawer_open:
            self.close_settings_drawer()
            return True
        current = self.sm.current
        if current == "settings":
            self.settings_back()
            return True
        if current == "history":
            self.go_chat()
            return True
        return False

    def _on_scrim_touch(self, _widget, touch):
        if self.drawer_open and self.scrim.collide_point(*touch.pos):
            if not self.drawer.collide_point(*touch.pos):
                self.close_settings_drawer()
                return True
        return False

    def go_chat(self) -> None:
        self._close_drawer_now()
        self.sm.current = "chat"

    def go_history(self) -> None:
        self.refresh_history_list()
        self.sm.current = "history"

    def go_settings(self) -> None:
        self._close_drawer_now()
        self._fill_settings_screen()
        if hasattr(self, "rebuild_theme_tiles"):
            self.rebuild_theme_tiles()
        if hasattr(self, "_refresh_settings_info"):
            self._refresh_settings_info()
        self.sm.current = "settings"

    def render_history(self) -> None:
        if not hasattr(self, "chat_screen"):
            return
        self._sync_chat_header()
        container = self.chat_screen.ids.messages
        container.clear_widgets()
        # An empty conversation shows the centred "Witaj ponownie" state instead of a message.
        # Pass real history indexes so long-press acts on *that* bubble, not "the last" one.
        start = max(0, len(self.history) - 100)
        for index in range(start, len(self.history)):
            item = self.history[index]
            self.add_bubble(item["content"], item["role"], history_index=index)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def add_bubble(self, text: str, role: str, history_index=None):
        entry = ChatEntry(content=str(text), role=role, size_hint_x=1)
        self.chat_screen.empty = False
        if role == "assistant":
            if history_index is not None and int(history_index) >= 0:
                entry.history_index = int(history_index)
            else:
                for index in range(len(self.history) - 1, -1, -1):
                    item = self.history[index]
                    if item.get("role") == "assistant" and item.get("content") == str(text):
                        entry.history_index = index
                        break
        self.chat_screen.ids.messages.add_widget(entry)
        return entry
