"""NEXUS AI Kivy application base — multi-chat, themes, screens."""

from __future__ import annotations

from pathlib import Path
import logging
import sys
import threading
import faulthandler

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, StringProperty
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.screenmanager import ScreenManager, SlideTransition
from kivy.uix.widget import Widget

from nexus_ui.conversations import ConversationStore
from nexus_ui.long_term_memory import LongTermMemory
from nexus_ui.kv_layout import KV
from nexus_ui.settings_mixin import SettingsMixin
from nexus_ui.settings_actions import SettingsActionsMixin
from nexus_ui.storage import (
    DEFAULT_SETTINGS,
    is_valid_backend_url,
    load_json,
    sanitize_history,
    sanitize_memory,
    save_json,
)
from nexus_ui.themes import (
    DEFAULT_THEME,
    THEME_ORDER,
    THEMES,
    normalize_theme,
)
from nexus_ui.widgets import (
    ChatEntry,
    NexusLogo,
    NexusIconButton,
    ChatScreen,
    HistoryScreen,
    SettingsDrawer,
    SettingsScreen,
    SplashScreen,
)


class NexusAppBase(SettingsActionsMixin, SettingsMixin, App):
    title = "NEXUS AI"

    c_bg = ListProperty([0.018, 0.012, 0.040, 1])
    c_panel = ListProperty([0.035, 0.024, 0.075, 1])
    c_card = ListProperty([0.060, 0.040, 0.115, 1])
    c_card_press = ListProperty([0.095, 0.065, 0.175, 1])
    c_accent = ListProperty([0.285, 0.185, 0.690, 1])
    c_accent_press = ListProperty([0.375, 0.255, 0.820, 1])
    c_accent_line = ListProperty([0.665, 0.555, 1.000, 0.98])
    c_text = ListProperty([0.955, 0.945, 1.000, 1])
    c_muted = ListProperty([0.665, 0.625, 0.805, 1])
    c_hint = ListProperty([0.430, 0.385, 0.575, 1])
    c_cursor = ListProperty([0.710, 0.625, 1.000, 1])
    c_user_bar = ListProperty([0.335, 0.235, 0.680, 0.92])
    c_assistant_bar = ListProperty([0.625, 0.510, 1.000, 0.98])
    c_divider = ListProperty([0.255, 0.190, 0.440, 0.88])
    c_overlay = ListProperty([0, 0, 0, 0.45])
    c_splash_tint = ListProperty([1, 1, 1, 0.82])
    c_chat_tint = ListProperty([1, 1, 1, 0.55])

    theme_name = StringProperty(DEFAULT_THEME)
    drawer_open = BooleanProperty(False)

    def build(self):
        Window.clearcolor = THEMES[DEFAULT_THEME]["bg"]
        Window.softinput_mode = "below_target"

        data_dir = Path(self.user_data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        self.runtime_log_path = data_dir / "nexus_runtime.log"
        self.runtime_logger = logging.getLogger("NEXUS.runtime")
        self.runtime_logger.setLevel(logging.INFO)
        self.runtime_logger.propagate = False
        if not any(getattr(h, "baseFilename", None) == str(self.runtime_log_path) for h in self.runtime_logger.handlers):
            runtime_handler = logging.FileHandler(self.runtime_log_path, encoding="utf-8")
            runtime_handler.setLevel(logging.INFO)
            runtime_handler.setFormatter(logging.Formatter(
                "%(asctime)s %(levelname)s [%(threadName)s] %(message)s"
            ))
            self.runtime_logger.addHandler(runtime_handler)

        # Keep a process-fatal/native crash log open inside Android's private
        # app data directory. faulthandler writes there even when Python hooks
        # cannot run (for example SIGSEGV or a native extension abort).
        self.native_crash_log_path = data_dir / "nexus-native-crash.log"
        try:
            self._native_crash_log_handle = self.native_crash_log_path.open("ab")
            faulthandler.enable(file=self._native_crash_log_handle, all_threads=True)
        except Exception:
            self.runtime_logger.exception("Could not enable native crash traceback capture")

        self.last_operation = "app_startup"
        self.runtime_logger.info("NEXUS runtime started")
        previous_excepthook = sys.excepthook
        self._previous_excepthook = previous_excepthook

        def capture_uncaught_exception(exc_type, exc_value, traceback):
            self.runtime_logger.critical(
                "Unhandled NEXUS runtime exception",
                exc_info=(exc_type, exc_value, traceback),
            )
            if previous_excepthook is not capture_uncaught_exception:
                previous_excepthook(exc_type, exc_value, traceback)

        sys.excepthook = capture_uncaught_exception

        previous_thread_hook = getattr(threading, "excepthook", None)
        self._previous_thread_excepthook = previous_thread_hook
        if previous_thread_hook is not None:
            def capture_thread_exception(args):
                self.runtime_logger.critical(
                    "Unhandled NEXUS worker-thread exception",
                    exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
                )
                try:
                    previous_thread_hook(args)
                except Exception:
                    self.runtime_logger.exception("Previous thread exception hook failed")
            threading.excepthook = capture_thread_exception

        self.settings_path = data_dir / "settings.json"
        self.history_path = data_dir / "history.json"
        self.memory_path = data_dir / "memory.json"
        self.conversations_path = data_dir / "conversations.json"

        icon = Path(__file__).resolve().parent.parent / "assets" / "nexus_icon.png"
        if icon.is_file():
            self.icon = str(icon)

        self.settings = load_json(self.settings_path, DEFAULT_SETTINGS)
        url = str(self.settings.get("api_url") or "").strip()
        if not is_valid_backend_url(url):
            self.settings["api_url"] = DEFAULT_SETTINGS["api_url"]
            save_json(self.settings_path, self.settings)
        else:
            self.settings["api_url"] = url.rstrip("/")

        self.conversations = ConversationStore(self.conversations_path)
        legacy = sanitize_history(load_json(self.history_path, []))
        active = self.conversations.active()
        if legacy and not active.get("messages"):
            self.conversations.set_messages(active["id"], legacy)
            active = self.conversations.active()

        self.history = list(active.get("messages") or [])
        legacy_memory = sanitize_memory(load_json(self.memory_path, []))
        self.memory_store = LongTermMemory(data_dir / "nexus_memory.sqlite3")
        if legacy_memory:
            self.memory_store.import_legacy(legacy_memory)
        self.memory = [item["content"] for item in self.memory_store.list(50)]
        self.pending_attachments: list[dict] = []
        self.model_options = [{"id": "auto", "label": "Automatyczny (zalecany)"}]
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

        self.scrim = Widget(size_hint=(1, 1), opacity=0)
        self.scrim.bind(on_touch_down=self._on_scrim_touch)
        self.root_layout.add_widget(self.scrim)

        self.drawer = SettingsDrawer(size_hint=(None, 1), width=dp(300), x=-dp(300), y=0)
        self.root_layout.add_widget(self.drawer)

        self._sync_chat_header()
        # Startup work is isolated: a failed optional task must not terminate the UI.
        Clock.schedule_once(lambda _dt: self._run_startup_task("render_history", self.render_history), 0)
        Clock.schedule_once(lambda _dt: self._run_startup_task("finish_splash", self._finish_splash), 1.1)
        Clock.schedule_once(lambda _dt: self._run_startup_task("load_models", self.refresh_available_models), 0.6)
        Clock.schedule_once(lambda _dt: self._run_startup_task("probe_backend", lambda: self.probe_backend(silent=True)), 1.0)
        return self.root_layout

    def _run_startup_task(self, task_name: str, callback) -> None:
        self.last_operation = "startup:" + str(task_name)
        self.runtime_logger.info("Starting operation: %s", self.last_operation)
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
        model = str(self.settings.get("preferred_model", "auto") or "auto")
        self.chat_screen.model_label = (
            "AUTO · inteligentny dobór" if model == "auto" else "MODEL · " + model
        )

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

    def refresh_memory_cache(self) -> None:
        """Keep the legacy JSON cache/API payload compatible with SQLite memory."""
        if hasattr(self, "memory_store"):
            self.memory = [item["content"] for item in self.memory_store.list(50)]

    def persist(self) -> None:
        save_json(self.settings_path, self.settings)
        save_json(self.memory_path, self.memory)
        active_id = self.conversations.active_id
        if active_id:
            self.conversations.set_messages(active_id, self.history)
        save_json(self.history_path, self.history[-100:])

    def _finish_splash(self, _dt=0) -> None:
        if self.sm.current == "splash":
            self.sm.current = "chat"

    def _on_scrim_touch(self, _widget, touch):
        if self.drawer_open and self.scrim.collide_point(*touch.pos):
            if not self.drawer.collide_point(*touch.pos):
                self.close_settings_drawer()
                return True
        return False

    def go_chat(self) -> None:
        self.sm.current = "chat"

    def go_history(self) -> None:
        self.refresh_history_list()
        self.sm.current = "history"

    def go_settings(self) -> None:
        self._fill_settings_screen()
        if hasattr(self, "rebuild_theme_tiles"):
            self.rebuild_theme_tiles()
        self.sm.current = "settings"

    def render_history(self) -> None:
        if not hasattr(self, "chat_screen"):
            return
        self._sync_chat_header()
        container = self.chat_screen.ids.messages
        container.clear_widgets()
        self._set_chat_empty_state(not bool(self.history))
        for item in self.history[-100:]:
            self.add_bubble(item["content"], item["role"])
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def _set_chat_empty_state(self, empty: bool) -> None:
        """Switch between the centered welcome view and the real conversation."""
        ids = self.chat_screen.ids
        welcome = ids.get("welcome_panel")
        scroll = ids.get("scroll")
        if welcome is not None:
            welcome.size_hint_y = 1 if empty else None
            welcome.height = 0
            welcome.opacity = 1 if empty else 0
            welcome.disabled = not empty
        if scroll is not None:
            scroll.size_hint_y = None if empty else 1
            scroll.height = 0
            scroll.opacity = 0 if empty else 1
            scroll.disabled = empty

    def set_prompt(self, prompt: str) -> None:
        """Put a welcome suggestion into the composer without sending it."""
        field = self.chat_screen.ids.get("message_input")
        if field is None:
            return
        field.text = str(prompt or "")
        field.focus = True
        self.chat_screen.status_text = ""

    def add_bubble(self, text: str, role: str) -> None:
        self._set_chat_empty_state(False)
        entry = ChatEntry(content=str(text), role=role, size_hint_x=1)
        if role == "assistant":
            for index in range(len(self.history) - 1, -1, -1):
                item = self.history[index]
                if item.get("role") == "assistant" and item.get("content") == str(text):
                    entry.history_index = index
                    break
        self.chat_screen.ids.messages.add_widget(entry)
