"""Data from Nexus <= 0.3.5 (main, phone client) must survive the update to the new UI."""
import json
import tempfile
import unittest
from pathlib import Path

from nexus_ui.conversations import ConversationStore
from nexus_ui.storage import legacy_pinned_facts


def _old_conversations():
    return [
        {
            "id": "old-1",
            "title": "Pierwsza rozmowa",
            "created_at": 1000,
            "updated_at": 1100,
            "messages": [
                {"role": "user", "content": "Cześć"},
                {"role": "assistant", "content": "Hej!", "provenance": "via remote"},
            ],
        },
        {
            "id": "old-2",
            "title": "Druga rozmowa",
            "created_at": 2000,
            "updated_at": 2100,
            "messages": [{"role": "user", "content": "Pytanie"}],
        },
    ]


class LegacyConversationMigrationTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "conversations.json"

    def test_old_list_format_is_imported(self):
        self.path.write_text(json.dumps(_old_conversations()), encoding="utf-8")
        store = ConversationStore(self.path)
        by_id = {item["id"]: item for item in store.items}
        self.assertIn("old-1", by_id)
        self.assertIn("old-2", by_id)
        self.assertEqual(len(by_id["old-1"]["messages"]), 2)
        self.assertEqual(by_id["old-1"]["messages"][1]["content"], "Hej!")
        # Rewritten in new dict format, original kept as backup.
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertIsInstance(raw, dict)
        self.assertIn("items", raw)
        backup = json.loads((self.dir / "conversations.legacy-0.3.5.json").read_text(encoding="utf-8"))
        self.assertIsInstance(backup, list)
        # Second start keeps everything.
        again = ConversationStore(self.path)
        self.assertEqual({i["id"] for i in again.items} & {"old-1", "old-2"}, {"old-1", "old-2"})

    def test_new_dict_format_unchanged(self):
        self.path.write_text(
            json.dumps({"active_id": "n1", "items": [{"id": "n1", "title": "N", "messages": []}]}),
            encoding="utf-8",
        )
        store = ConversationStore(self.path)
        self.assertEqual(store.active_id, "n1")
        self.assertFalse((self.dir / "conversations.legacy-0.3.5.json").exists())


class LegacyPinnedFactsTests(unittest.TestCase):
    def test_from_settings_text(self):
        facts = legacy_pinned_facts({"pinned_facts": "- Lubię kawę\n• Mieszkam w Warszawie"}, Path("/nonexistent"))
        self.assertEqual(facts, ["Lubię kawę", "Mieszkam w Warszawie"])

    def test_from_file(self):
        d = Path(tempfile.mkdtemp())
        f = d / "pinned_facts.json"
        f.write_text(json.dumps(["Fakt A", "Fakt B"]), encoding="utf-8")
        self.assertEqual(legacy_pinned_facts({}, f), ["Fakt A", "Fakt B"])

    def test_empty(self):
        self.assertEqual(legacy_pinned_facts({}, Path("/nonexistent")), [])


if __name__ == "__main__":
    unittest.main()
