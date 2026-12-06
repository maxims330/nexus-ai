#!/usr/bin/env python3
"""Render the phone UI to PNGs with a headless Kivy window.

Run under xvfb:  xvfb-run -a python3 scripts/render_phone_screens.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT = Path(os.environ.get("NEXUS_SHOT_DIR", "/opt/cursor/artifacts/phone-ui"))
DATA = Path("/tmp/nexus-shots-1576")
DATA.mkdir(parents=True, exist_ok=True)
os.environ["NEXUS_DATA_DIR"] = str(DATA)
os.environ["KIVY_NO_ARGS"] = "1"
os.environ.setdefault("KIVY_LOG_LEVEL", "warning")

conv = DATA / "conversations.json"
if conv.exists():
    conv.unlink()

(DATA / "settings.json").write_text(
    json.dumps(
        {
            "assistant_name": "NEXUS",
            "personality": "Przyjazny i konkretny",
            "custom_instructions": "Odpowiadaj po polsku, krótko.",
            "api_url": "http://127.0.0.1:9",
            "api_key": "",
            "active_conversation_id": "",
        }
    ),
    encoding="utf-8",
)

from kivy.config import Config

Config.set("graphics", "width", "390")
Config.set("graphics", "height", "844")
Config.set("graphics", "resizable", "0")

from kivy.clock import Clock
from kivy.uix.screenmanager import NoTransition

from phone.appearance import parse_capabilities
from phone.main import NexusApp


OUT.mkdir(parents=True, exist_ok=True)


class ShotApp(NexusApp):
    def on_start(self):
        self.sm.transition = NoTransition()
        self._queue = [
            (0.7, self._shot_splash),
            (0.45, self._shot_empty),
            (0.35, self._do_local),
            (0.45, lambda: self._shot("03-czat-local-brain")),
            (0.25, self._do_thread),
            (0.45, lambda: self._shot("04-czat-watek")),
            (0.2, self._do_stop),
            (0.35, lambda: self._shot("05-czat-stop")),
            (0.25, self.open_settings),
            (0.45, lambda: self._shot("06-ustawienia")),
            (0.2, self._scroll_settings),
            (0.35, lambda: self._shot("07-ustawienia-dol")),
            (0.2, self.open_personalize),
            (0.45, lambda: self._shot("08-personalizacja-wyglad")),
            (0.2, lambda: self.show_section("chat")),
            (0.4, lambda: self._shot("09-personalizacja-czat")),
            (0.25, lambda: self.show_section("model")),
            (0.55, lambda: self._shot("10-personalizacja-model")),
            (0.2, self._do_choice),
            (0.4, lambda: self._shot("11-personalizacja-wybor")),
            (0.2, self._do_light),
            (0.5, lambda: self._shot("12-czat-jasny")),
            (0.2, self._do_lagoon),
            (0.5, lambda: self._shot("13-czat-laguna")),
            (0.2, self.open_history),
            (0.45, lambda: self._shot("14-historia")),
            (0.1, self.stop),
        ]
        # Splash finishes at 1.35s; grab it once the wordmark has faded in.
        Clock.schedule_once(self._next, 0.95)

    def _next(self, _dt):
        if not self._queue:
            self.stop()
            return
        pause, action = self._queue.pop(0)
        try:
            action()
        except Exception as exc:
            print("SHOT STEP FAILED", action, exc)
            self.stop()
            return
        Clock.schedule_once(self._next, pause)

    def _shot(self, name):
        # Widget export matches layout. Window.screenshot() shifts the frame on llvmpipe.
        path = OUT / f"{name}.png"
        self.root.export_to_png(str(path))
        print("saved", path)

    def _shot_splash(self):
        self._shot("01-splash")

    def _shot_empty(self):
        if self.sm.current != "chat":
            self._finish_splash()
        self._shot("02-czat-pusty")

    def _do_local(self):
        self.chat_screen.ids.message_input.text = "oblicz 2+2"
        self.send_message()

    def _do_thread(self):
        self.active.setdefault("messages", []).append(
            {"role": "user", "content": "Streść ten tydzień w trzech zdaniach."}
        )
        self.active["messages"].append(
            {
                "role": "assistant",
                "content": (
                    "Tydzień był spokojny. Najważniejsze jest dokończyć "
                    "personalizację NEXUS. Reszta może poczekać."
                ),
                "provenance": "via groq-oss, cloudflare",
            }
        )
        self.render_history()
        self.chat_screen.status_text = "Gotowy"

    def _do_stop(self):
        self._clear_empty_state()
        self.add_bubble("…", "assistant")
        self.chat_screen.status_text = "Odpytywanie modeli"
        self._set_cancel_enabled(True)
        self.chat_screen.ids.scroll.scroll_y = 0

    def _scroll_settings(self):
        self.settings_screen.ids.settings_scroll.scroll_y = 0

    def _do_choice(self):
        self.capabilities = parse_capabilities(
            {
                "multi_model_synthesis": True,
                "stream": True,
                "local_instant_brain": True,
                "provenance": True,
                "modes": [
                    {"id": "auto", "label": "Automatycznie"},
                    {"id": "fast", "label": "Szybko"},
                ],
                "models": [
                    {"id": "groq-oss", "label": "Groq OSS"},
                    {"id": "cloudflare", "label": "Cloudflare"},
                ],
            }
        )
        self.settings["preferred_mode"] = "fast"
        self.settings["preferred_model"] = "groq-oss"
        self.section = "model"
        self._rebuild_personalize()

    def _do_light(self):
        self._set_cancel_enabled(False)
        self._pick_appearance(
            theme_id="light",
            accent_id="crimson",
            background="none",
            bubble_style="rounded",
        )
        self.open_chat()
        self.render_history()

    def _do_lagoon(self):
        self._pick_appearance(
            theme_id="lagoon",
            accent_id="gold",
            background="glow",
            bubble_style="pill",
            font_scale="large",
        )
        self.open_chat()
        self.render_history()
        self.chat_screen.status_text = "Backend rozgrzany"


if __name__ == "__main__":
    ShotApp().run()
