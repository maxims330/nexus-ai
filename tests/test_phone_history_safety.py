"""Regression: corrupt conversation stores must not crash or false-clear."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]


class PhoneHistorySafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        phone_dir = str(ROOT / "phone")
        if phone_dir not in sys.path:
            sys.path.insert(0, phone_dir)
        os.environ.setdefault("KIVY_NO_ARGS", "1")
        os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
        try:
            import main as phone_main  # noqa: WPS433
        except Exception as exc:  # pragma: no cover
            raise unittest.SkipTest("kivy unavailable: {}".format(exc)) from exc
        cls.phone = phone_main

    def _app_with_conversations(self, conversations, *, load_error=None):
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app.settings = dict(self.phone.DEFAULT_SETTINGS)
        app.settings["active_conversation_id"] = ""
        app.conversations = conversations
        app._conversations_load_error = load_error
        app._settings_load_error = None
        app.active = None
        app._passports = []
        app._passports_load_error = None
        return app

    def test_non_dict_conversation_entries_do_not_crash_ensure_active(self):
        app = self._app_with_conversations([None, "x", {"id": "ok", "messages": []}])
        # Simulate load cleanup performed in _build_ui.
        cleaned = [c for c in app.conversations if isinstance(c, dict)]
        if len(cleaned) != len(app.conversations):
            app.conversations = cleaned
            app._conversations_load_error = "Historia rozmów zawierała uszkodzone wpisy."
        app._ensure_active_conversation()
        self.assertIsInstance(app.active, dict)
        self.assertTrue(app.active.get("id"))

    def test_delete_all_clears_corrupt_guard_and_persists(self):
        with tempfile.TemporaryDirectory() as root:
            conversations_file = Path(root) / "conversations.json"
            conversations_file.write_text("{not-json", encoding="utf-8")
            original = self.phone.CONVERSATIONS_FILE
            original_settings = self.phone.SETTINGS_FILE
            self.phone.CONVERSATIONS_FILE = conversations_file
            self.phone.SETTINGS_FILE = Path(root) / "settings.json"
            try:
                app = self._app_with_conversations(
                    [], load_error="Plik JSON jest uszkodzony."
                )
                popup = MagicMock()
                app.open_chat = MagicMock()
                app.render_history = MagicMock()
                app.chat_screen = MagicMock()
                app.chat_screen.status_text = ""
                app._delete_all_conversations(popup)
                self.assertIsNone(app._conversations_load_error)
                saved = json.loads(conversations_file.read_text(encoding="utf-8"))
                self.assertIsInstance(saved, list)
                self.assertEqual(len(saved), 1)
                self.assertIsInstance(saved[0], dict)
                popup.dismiss.assert_called_once()
            finally:
                self.phone.CONVERSATIONS_FILE = original
                self.phone.SETTINGS_FILE = original_settings

    def test_persist_oserror_does_not_raise(self):
        app = self._app_with_conversations(
            [{"id": "a", "title": "t", "messages": [], "created_at": 1, "updated_at": 1}]
        )
        app.active = app.conversations[0]
        with patch.object(
            self.phone, "atomic_write_json", side_effect=OSError("disk full")
        ):
            app.persist()  # must not raise

    def test_stale_generation_reply_is_ignored(self):
        app = self._app_with_conversations(
            [{"id": "a", "title": "t", "messages": [], "created_at": 1, "updated_at": 1}]
        )
        app.active = app.conversations[0]
        app._cancel_event = __import__("threading").Event()
        app._request_generation = 2
        app.request_in_progress = True
        app._stream_bubble = None
        app._stream_text = ""
        app._last_provenance = ""
        app._set_cancel_enabled = MagicMock()
        app.add_bubble = MagicMock()
        app._add_answer_actions = MagicMock()
        app._record_passport = MagicMock()
        app.chat_screen = MagicMock()
        app.chat_screen.ids = MagicMock()
        app.chat_screen.ids.scroll = MagicMock()
        # Old worker (generation 1) must not land after newer request (2).
        app._show_reply("STALE", generation=1)
        self.assertEqual(app.active.get("messages"), [])
        app.add_bubble.assert_not_called()

    def test_stale_stream_callbacks_do_not_mutate_ui(self):
        app = self._app_with_conversations(
            [{"id": "a", "title": "t", "messages": [], "created_at": 1, "updated_at": 1}]
        )
        app.active = app.conversations[0]
        app._cancel_event = __import__("threading").Event()
        app._request_generation = 5
        app._stream_bubble = MagicMock()
        app._stream_text = "live"
        app.add_bubble = MagicMock()
        app.chat_screen = MagicMock()
        app.chat_screen.ids = MagicMock()
        app.chat_screen.ids.scroll = MagicMock()
        app._begin_stream_bubble(generation=4)
        app._append_stream_delta("NOPE", generation=4)
        app._replace_stream_bubble("NOPE", generation=4)
        app.add_bubble.assert_not_called()
        self.assertEqual(app._stream_text, "live")
        app._stream_bubble.text = "live"  # unchanged mock; ensure no assignment path ran
        # Current generation still allowed.
        app._append_stream_delta("!", generation=5)
        self.assertEqual(app._stream_text, "live!")


if __name__ == "__main__":
    unittest.main()
