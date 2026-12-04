"""Tests for encrypted settings-secret persistence."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus_ui.secure_store import SecureStoreUnavailable
from nexus_ui.storage import DEFAULT_SETTINGS, load_json, save_json


class SecureSettingsPersistenceTests(unittest.TestCase):
    def test_settings_never_write_secret_values_as_plaintext(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            settings = dict(DEFAULT_SETTINGS)
            settings["client_token"] = "CLIENT_SECRET_VALUE_123456789012345"
            settings["ghost_session_token"] = "GHOST_SECRET_VALUE_123456789012345"
            with patch("nexus_ui.storage.encrypt_secret", side_effect=lambda value: "encrypted:" + hashlib.sha256(value.encode("utf-8")).hexdigest()):
                save_json(path, settings)
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn(settings["client_token"], raw)
            self.assertNotIn(settings["ghost_session_token"], raw)
            payload = json.loads(raw)
            self.assertEqual(payload["client_token_encrypted"], "encrypted:" + hashlib.sha256(settings["client_token"].encode("utf-8")).hexdigest())
            self.assertEqual(payload["ghost_session_token_encrypted"], "encrypted:" + hashlib.sha256(settings["ghost_session_token"].encode("utf-8")).hexdigest())

    def test_load_decrypts_settings_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text(json.dumps({
                "client_token_encrypted": "cipher-client",
                "ghost_session_token_encrypted": "cipher-ghost",
            }), encoding="utf-8")
            def decrypt(value):
                return {"cipher-client": "client-clear", "cipher-ghost": "ghost-clear"}[value]
            with patch("nexus_ui.storage.decrypt_secret", side_effect=decrypt):
                settings = load_json(path, DEFAULT_SETTINGS)
            self.assertEqual(settings["client_token"], "client-clear")
            self.assertEqual(settings["ghost_session_token"], "ghost-clear")

    def test_legacy_plaintext_settings_are_migrated(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text(json.dumps({"client_token": "legacy-client-secret"}), encoding="utf-8")
            with patch("nexus_ui.storage.encrypt_secret", side_effect=lambda value: "encrypted:" + hashlib.sha256(value.encode("utf-8")).hexdigest()):
                settings = load_json(path, DEFAULT_SETTINGS)
            raw = path.read_text(encoding="utf-8")
            self.assertEqual(settings["client_token"], "legacy-client-secret")
            self.assertNotIn("legacy-client-secret", raw)
            self.assertIn("client_token_encrypted", json.loads(raw))

    def test_migration_failure_removes_plaintext_from_disk(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text(json.dumps({"client_token": "legacy-client-secret"}), encoding="utf-8")
            with patch("nexus_ui.storage.encrypt_secret", side_effect=SecureStoreUnavailable("keystore unavailable")):
                settings = load_json(path, DEFAULT_SETTINGS)
            raw = path.read_text(encoding="utf-8")
            self.assertEqual(settings["client_token"], "")
            self.assertNotIn("legacy-client-secret", raw)
            self.assertNotIn("client_token_encrypted", json.loads(raw))


if __name__ == "__main__":
    unittest.main()
