"""Regression: persist() must keep self.active pointing at the stored conversation.

Skipped in backend-only CI (no requests/kivy); still runs where phone deps exist.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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
            import main as phone_main  # noqa: WPS433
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

    def test_wake_backend_retries_transient_503_then_marks_online(self):
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app.settings = {"api_url": "https://example.com"}
        app._backend_awake = False
        app._last_cooling = 0
        app._set_connection_ui = Mock()

        unavailable = Mock(status_code=503)
        available = Mock(status_code=200)
        available.json.return_value = {
            "models": ["model-a", "model-b"],
            "models_ready": True,
        }
        with patch.object(
            self.phone.requests, "get", side_effect=[unavailable, available]
        ) as get, patch.object(self.phone.time, "sleep") as sleep, patch.object(
            self.phone.Clock, "schedule_once"
        ) as schedule:
            app._wake_backend()

        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(2)
        self.assertTrue(app._backend_awake)
        schedule.call_args_list[-1].args[0](0)
        status, link, models_line = app._set_connection_ui.call_args.args
        self.assertIn("Online", status)
        self.assertEqual(link, "online")
        self.assertIn("Modele AI (2)", models_line)

    def test_wake_backend_does_not_mark_http_4xx_as_online(self):
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app.settings = {"api_url": "https://example.com"}
        app._backend_awake = False
        app._set_connection_ui = Mock()
        rejected = Mock(status_code=404)
        with patch.object(self.phone.requests, "get", return_value=rejected), patch.object(
            self.phone.Clock, "schedule_once"
        ) as schedule:
            app._wake_backend()
        self.assertFalse(app._backend_awake)
        rejected.close.assert_called_once()
        schedule.call_args.args[0](0)
        status, link = app._set_connection_ui.call_args.args
        self.assertIn("404", status)
        self.assertEqual(link, "błąd 404")

    def test_wake_backend_retries_connection_error_and_stops_after_budget(self):
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app.settings = {"api_url": "https://example.com"}
        app._backend_awake = False
        app._set_connection_ui = Mock()
        with patch.object(
            self.phone.requests,
            "get",
            side_effect=self.phone.requests.ConnectionError("offline"),
        ) as get, patch.object(self.phone.time, "sleep") as sleep, patch.object(
            self.phone.Clock, "schedule_once"
        ) as schedule:
            app._wake_backend()

        self.assertEqual(get.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])
        self.assertFalse(app._backend_awake)
        schedule.call_args_list[-1].args[0](0)
        status, link = app._set_connection_ui.call_args.args
        self.assertIn("Local Brain", status)
        self.assertEqual(link, "offline")

    def test_successful_chat_response_marks_backend_online(self):
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app._backend_awake = False
        app._set_connection_ui = Mock()
        with patch.object(self.phone.Clock, "schedule_once") as schedule:
            app._mark_backend_online()
        self.assertTrue(app._backend_awake)
        schedule.call_args.args[0](0)
        app._set_connection_ui.assert_called_once_with(
            "Online · serwer odpowiada", "online"
        )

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
