"""Regresyjne testy warstwy danych: storage.py, conversations, sessions.py.

Nie wymagaja Kivy ani jniusa — secure_store jest podmieniany atrapa,
bo na non-Android ma fail-closed. Zero sieci.
"""
import json
import os
import sqlite3
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path

# --- atrapa secure_store: na "nie-Androidzie" dziala jak prosty XOR ---
fake = types.ModuleType("nexus_ui.secure_store")


class SecureStoreUnavailable(RuntimeError):
    pass


def encrypt_secret(value):
    if not value:
        return ""
    return "keystore:v1:" + value[::-1]


def decrypt_secret(value):
    if not value:
        return ""
    if not value.startswith("keystore:v1:"):
        raise SecureStoreUnavailable("bad format")
    return value[len("keystore:v1:"):][::-1]


fake.SecureStoreUnavailable = SecureStoreUnavailable
fake.encrypt_secret = encrypt_secret
fake.decrypt_secret = decrypt_secret
fake._ALIAS = "test"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules["nexus_ui.secure_store"] = fake
from nexus_ui.storage import (  # noqa: E402
    DEFAULT_SETTINGS, load_json, save_json, sanitize_history, sanitize_memory,
    is_valid_backend_url,
)


class TestAtomicWrite(unittest.TestCase):
    def test_concurrent_writes_never_corrupt(self):
        """10 watkow pisze ten sam plik; plik MUSI zostac poprawnym JSON-em."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            errors = []

            def writer(n):
                try:
                    for i in range(25):
                        save_json(path, {"items": [{"n": n, "i": i}] * 20})
                except Exception as exc:
                    errors.append(exc)

            threads = [threading.Thread(target=writer, args=(n,)) for n in range(10)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            self.assertEqual(errors, [], f"zapis rzucil wyjatek: {errors[:3]}")
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)
            self.assertEqual(len(data["items"]), 20)

    def test_no_temp_files_left_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            save_json(path, {"a": 1})
            left = [p.name for p in Path(tmp).iterdir() if ".tmp" in p.name]
            self.assertEqual(left, [], f"zostaly pliki tymczasowe: {left}")


class TestCorruptFileRecovery(unittest.TestCase):
    def test_corrupt_file_is_quarantined_not_deleted(self):
        """Uszkodzony plik nie moze zniknac — ma trafic do kwarantanny."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.json"
            path.write_text('{"items": [{"role": "user", "con', encoding="utf-8")
            before = path.read_text(encoding="utf-8")

            data = load_json(path, {"active_id": None, "items": []})

            self.assertEqual(data, {"active_id": None, "items": []})
            quarantined = [p for p in Path(tmp).iterdir() if ".corrupt-" in p.name]
            self.assertEqual(len(quarantined), 1, "brak pliku kwarantanny")
            self.assertEqual(quarantined[0].read_text(encoding="utf-8"), before,
                             "kwarantanna nie zachowala oryginalnych bajtow")

    def test_valid_file_still_loads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "h.json"
            save_json(path, {"active_id": "a", "items": [{"x": 1}]})
            self.assertEqual(load_json(path, {})["active_id"], "a")

    def test_missing_file_returns_default_without_quarantine(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nope.json"
            self.assertEqual(load_json(path, {"a": 1}), {"a": 1})
            self.assertEqual([p for p in Path(tmp).iterdir()], [])


class TestSettingsSecrets(unittest.TestCase):
    def test_secrets_never_written_in_plaintext(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            save_json(path, {"assistant_name": "N", "client_token": "TAJNE123456"})
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("TAJNE123456", raw, "sekret zapisany jawnie!")
            self.assertIn("client_token_encrypted", raw)

    def test_secret_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            save_json(path, {"client_token": "abc123", "ghost_session_token": "def456"})
            back = load_json(path, {"client_token": "", "ghost_session_token": ""})
            self.assertEqual(back["client_token"], "abc123")
            self.assertEqual(back["ghost_session_token"], "def456")

    def test_legacy_plaintext_is_migrated_out(self):
        """Pelny zestaw kluczy w default jest wymagany, by migracja sie uruchomila."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"client_token": "STARYTOKEN1"}), encoding="utf-8")
            load_json(path, dict(DEFAULT_SETTINGS))
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("STARYTOKEN1", raw, "legacy plaintext nie zostal zmigrowany")
            self.assertIn("client_token_encrypted", raw)


class TestSanitizers(unittest.TestCase):
    def test_history_drops_bad_entries(self):
        raw = [{"role": "system", "content": "x"}, "junk",
               {"role": "user", "content": "ok"}]
        self.assertEqual(sanitize_history(raw), [{"role": "user", "content": "ok"}])

    def test_history_caps_length(self):
        long = [{"role": "user", "content": "a" * 20000}]
        self.assertEqual(len(sanitize_history(long)[0]["content"]), 8000)

    def test_memory_limits(self):
        self.assertEqual(len(sanitize_memory([str(i) for i in range(100)])), 50)
        self.assertEqual(sanitize_memory(["  x  ", "", 5]), ["x"])


class TestBackendUrl(unittest.TestCase):
    def test_accepts_https_only(self):
        self.assertTrue(is_valid_backend_url("https://example.com"))
        self.assertTrue(is_valid_backend_url("https://example.com:443"))

    def test_rejects_dangerous_urls(self):
        for bad in ["http://example.com", "https://user:pw@example.com",
                    "https://example.com:8080", "https://example.com/?q=1",
                    "https://example.com/#f", "", "not a url"]:
            self.assertFalse(is_valid_backend_url(bad), f"{bad!r} powinien byc odrzucony")


if __name__ == "__main__":
    unittest.main(verbosity=2)
