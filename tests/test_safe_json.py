"""Corruption-safe JSON helpers used by phone persistence."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from phone.safe_json import atomic_write_json, load_json_file


class SafeJsonTests(unittest.TestCase):
    def test_missing_file_returns_default_without_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, error = load_json_file(Path(tmp) / "missing.json", [])
            self.assertEqual(data, [])
            self.assertIsNone(error)

    def test_corrupt_json_preserves_file_and_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "conversations.json"
            original = b'{"broken"'
            path.write_bytes(original)
            data, error = load_json_file(path, [])
            self.assertEqual(data, [])
            self.assertIsNotNone(error)
            self.assertEqual(path.read_bytes(), original)

    def test_atomic_write_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            atomic_write_json(path, {"api_url": "https://example.test"})
            data, error = load_json_file(path, {})
            self.assertIsNone(error)
            self.assertEqual(data["api_url"], "https://example.test")

    def test_settings_merge_keeps_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"assistant_name": "X"}), encoding="utf-8")
            data, error = load_json_file(path, {"assistant_name": "NEXUS", "theme": "Noir"})
            self.assertIsNone(error)
            self.assertEqual(data["assistant_name"], "X")
            self.assertEqual(data["theme"], "Noir")

    def test_failed_atomic_write_leaves_previous_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "conversations.json"
            path.write_text("[]", encoding="utf-8")
            with patch("phone.safe_json.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    atomic_write_json(path, [{"id": "1"}])
            self.assertEqual(path.read_text(encoding="utf-8"), "[]")


if __name__ == "__main__":
    unittest.main()
