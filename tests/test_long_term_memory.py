"""Tests for local asynchronous long-term memory."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui.long_term_memory import LongTermMemory


class TestLongTermMemory(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = LongTermMemory(Path(self.temp.name) / "memory.sqlite3")

    def tearDown(self):
        self.temp.cleanup()

    def test_manual_add_search_and_context(self):
        memory_id = self.store.add("Użytkownik buduje projekt NEXUS AI", "project")
        self.assertTrue(memory_id)
        self.assertEqual(len(self.store.search("NEXUS")), 1)
        self.assertIn("NEXUS", self.store.context_for("projekt")[0])

    def test_explicit_memory_instruction_is_captured(self):
        saved = self.store.capture_user_message("Zapamiętaj: wolę krótkie, konkretne odpowiedzi.")
        self.assertEqual(len(saved), 1)
        self.assertIn("krótkie", self.store.list()[0]["content"])

    def test_stable_preference_is_captured_without_explicit_command(self):
        saved = self.store.capture_user_message("Wolę, kiedy asystent mówi normalnie i konkretnie.")
        self.assertEqual(len(saved), 1)

    def test_unrelated_chat_is_not_automatically_saved(self):
        self.assertEqual(self.store.capture_user_message("Jaka dziś pogoda?"), [])

    def test_sensitive_health_information_is_not_saved(self):
        self.assertEqual(self.store.capture_user_message("Mam ADHD i chcę o tym pogadać."), [])
        self.assertEqual(self.store.list(), [])

    def test_secrets_are_not_saved(self):
        secret_assignment = "api" + "_key=" + "s" + "k-" + "12345678901234567890"
        self.assertEqual(self.store.capture_user_message("Mój " + secret_assignment), [])
        self.assertEqual(self.store.list(), [])

    def test_duplicate_updates_existing_record(self):
        first = self.store.add("Lubię kawę", "preference")
        second = self.store.add("Lubię kawę", "preference")
        self.assertEqual(first, second)
        self.assertEqual(len(self.store.list()), 1)

    def test_edit_and_delete(self):
        memory_id = self.store.add("Pracuję nad projektem A", "project")
        self.assertTrue(self.store.update(memory_id, "Pracuję nad projektem B"))
        self.assertIn("projektem B", self.store.list()[0]["content"])
        self.assertTrue(self.store.delete(memory_id))
        self.assertEqual(self.store.list(), [])

    def test_legacy_migration_is_one_time(self):
        self.assertEqual(self.store.import_legacy(["Lubię rower", ""]), 1)
        self.assertEqual(len(self.store.list()), 1)
        self.assertTrue(self.store.legacy_import_completed())
        self.assertEqual(self.store.import_legacy(["Nowy fakt z pliku legacy"]), 0)
        self.assertEqual(len(self.store.list()), 1)

    def test_clearing_memory_does_not_reenable_legacy_import(self):
        self.store.import_legacy(["Lubię rower"])
        self.store.clear_all()
        self.assertEqual(self.store.import_legacy(["Lubię rower"]), 0)
        self.assertEqual(self.store.list(), [])

    def test_manual_secret_is_rejected(self):
        secret_assignment = "api" + "_key=" + "s" + "k-" + "12345678901234567890"
        self.assertIsNone(self.store.add(secret_assignment, "note"))
        self.assertEqual(self.store.list(), [])

    def test_export_is_json(self):
        self.store.add("Jestem z Polski", "fact")
        exported = self.store.export_json()
        self.assertIn('"version": 1', exported)
        self.assertIn("Jestem z Polski", exported)

    def test_clear_all_removes_memories(self):
        self.store.add("Projekt NEXUS AI", "project")
        self.store.add("Wolę krótkie odpowiedzi", "preference")
        self.assertEqual(self.store.clear_all(), 2)
        self.assertEqual(self.store.list(), [])


if __name__ == "__main__":
    unittest.main()
