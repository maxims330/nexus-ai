"""Regression tests for corruption-safe local notes persistence."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from phone.notes_store import NotesStore
from phone.client_commands import try_client_command


class NotesStoreSafetyTests(unittest.TestCase):
    def test_corrupt_json_is_not_overwritten_by_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            original = b'{"notes": [broken json'
            path.write_bytes(original)

            store = NotesStore(path)
            self.assertTrue(store.load_error)
            self.assertIn("Oryginalny plik został zachowany", store.format_list())
            with self.assertRaisesRegex(RuntimeError, "Zapis zablokowany"):
                store.add_note("Nowa notatka")

            self.assertEqual(path.read_bytes(), original)

    def test_invalid_schema_is_not_treated_as_empty_store(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            original = json.dumps({"notes": "not-a-list", "todos": []}).encode("utf-8")
            path.write_bytes(original)

            store = NotesStore(path)
            self.assertTrue(store.load_error)
            with self.assertRaises(RuntimeError):
                store.add_todo("Zadanie")

            self.assertEqual(path.read_bytes(), original)

    def test_valid_store_is_written_as_complete_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "notes.json"
            store = NotesStore(path)
            store.add_note("Zapis atomowy")
            store.add_todo("Test zapisu")

            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(payload["notes"][0]["text"], "Zapis atomowy")
            self.assertEqual(payload["todos"][0]["text"], "Test zapisu")
            self.assertEqual(list(path.parent.glob("*.tmp")), [])


    def test_invalid_utf8_is_reported_and_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            original = bytes([0xFF, 0xFE, 0xFA])
            path.write_bytes(original)

            store = NotesStore(path)
            self.assertTrue(store.load_error)
            self.assertIn("poprawnego UTF-8", store.format_list())
            with self.assertRaises(RuntimeError):
                store.add_note("Nie nadpisuj")

            self.assertEqual(path.read_bytes(), original)


    def test_corrupt_store_command_returns_recovery_reply_without_raising(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            original = b'{"notes": [broken json'
            path.write_bytes(original)
            store = NotesStore(path)

            reply = try_client_command("zanotuj ważna rzecz", store)

            self.assertEqual(reply["local_kind"], "storage_error")
            self.assertIn("Nie udało się bezpiecznie zapisać", reply["answer"])
            self.assertIn("Zapis zablokowany", reply["answer"])
            self.assertEqual(path.read_bytes(), original)

    def test_corrupt_store_todo_command_returns_recovery_reply(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            original = b'{"todos": "invalid"}'
            path.write_bytes(original)
            store = NotesStore(path)

            reply = try_client_command("dodaj do listy zadzwonić", store)

            self.assertEqual(reply["local_kind"], "storage_error")
            self.assertEqual(path.read_bytes(), original)


    def test_regular_chat_still_falls_through_when_notes_store_is_corrupt(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            path.write_bytes(b'{"notes": [broken json')
            store = NotesStore(path)

            self.assertIsNone(try_client_command("opowiedz mi żart", store))

    def test_failed_save_rolls_back_in_memory_note(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "notes.json"
            store = NotesStore(path)
            store.add_note("trwała")
            with patch.object(NotesStore, "save", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    store.add_note("fantom")
            self.assertEqual([item["text"] for item in store.data["notes"]], ["trwała"])
            again = NotesStore(path)
            self.assertEqual([item["text"] for item in again.data["notes"]], ["trwała"])


if __name__ == "__main__":
    unittest.main()
