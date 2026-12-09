"""Regression: persist() must keep self.active pointing at the stored conversation.

Skipped in backend-only CI (no requests/kivy); still runs where phone deps exist.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class PersistActiveRebindTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        phone_dir = str(ROOT / "phone")
        if phone_dir not in sys.path:
            sys.path.insert(0, phone_dir)
        os.environ.setdefault("KIVY_NO_ARGS", "1")
        os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
        try:
            from _phone_loader import load_phone_main
            phone_main = load_phone_main()
        except Exception as exc:  # pragma: no cover - backend CI without phone deps
            raise unittest.SkipTest(
                "kivy/phone.main unavailable: {}".format(exc)
            ) from exc
        cls.phone = phone_main

    def test_persist_rebinding_keeps_messages_across_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            phone_main = self.phone
            with patch.dict(os.environ, {"NEXUS_DATA_DIR": str(data)}, clear=False):
                phone_main.APP_DIR = data
                phone_main.SETTINGS_FILE = data / "settings.json"
                phone_main.CONVERSATIONS_FILE = data / "conversations.json"
                phone_main.PINNED_FACTS_FILE = data / "pinned_facts.json"
                phone_main.PASSPORTS_FILE = data / "passports.json"
                phone_main.DRAFT_FILE = data / "draft.txt"

                app = phone_main.NexusApp.__new__(phone_main.NexusApp)
                app.settings = phone_main.DEFAULT_SETTINGS.copy()
                app.conversations = []
                app.active = app._create_conversation(title="Nowa rozmowa", persist=False)
                app.conversations.insert(0, app.active)
                app.settings["active_conversation_id"] = app.active["id"]

                app.active.setdefault("messages", []).append(
                    {"role": "user", "content": "2+2"}
                )
                app.active["title"] = "2+2"
                app.persist()

                app.active.setdefault("messages", []).append(
                    {"role": "user", "content": "3*7"}
                )
                app.persist()

                stored = json.loads(
                    phone_main.CONVERSATIONS_FILE.read_text(encoding="utf-8")
                )
                self.assertEqual(len(stored), 1)
                msgs = [m["content"] for m in stored[0]["messages"]]
                self.assertEqual(msgs, ["2+2", "3*7"])
                self.assertIs(app.active, app.conversations[0])

    def test_normalize_settings_coerces_font_size_and_url(self):
        phone_main = self.phone
        app = phone_main.NexusApp.__new__(phone_main.NexusApp)
        app.settings = {
            "font_size": 18,  # non-str — used to crash Spinner.text
            "api_url": "http://10.0.2.2:8000",
            "theme": "Nexus Noir",
            "accent": "theme",
            "streaming_enabled": "Włączone",
        }
        app._normalize_settings()
        self.assertEqual(app.settings["font_size"], "Normalny")
        self.assertEqual(
            app.settings["api_url"],
            "https://nexus-ai-backend-4z66.onrender.com",
        )
        self.assertIs(app.settings["streaming_enabled"], True)


if __name__ == "__main__":
    unittest.main()
