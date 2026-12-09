"""Unit tests for multi-conversation store."""
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui.conversations import ConversationStore, default_title_from_messages


class TestConversations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "conversations.json"
        self.store = ConversationStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_starts_with_one_conversation(self):
        self.assertGreaterEqual(len(self.store.items), 1)
        self.assertIsNotNone(self.store.active_id)

    def test_create_isolates_history(self):
        a = self.store.active()
        self.store.set_messages(a["id"], [{"role": "user", "content": "hello A"}])
        b = self.store.create(title="Chat B")
        self.assertEqual(b["messages"], [])
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(self.store.get(a["id"])["messages"][0]["content"], "hello A")

    def test_rename_pin_delete(self):
        item = self.store.create(title="Temp")
        cid = item["id"]
        self.store.rename(cid, "Renamed")
        self.assertEqual(self.store.get(cid)["title"], "Renamed")
        self.store.toggle_pin(cid)
        self.assertTrue(self.store.get(cid)["pinned"])
        self.store.delete(cid)
        self.assertIsNone(self.store.get(cid))

    def test_search(self):
        a = self.store.create(title="Python tips")
        self.store.set_messages(a["id"], [{"role": "user", "content": "decorators"}])
        hits = self.store.search("decor")
        self.assertTrue(any(h["id"] == a["id"] for h in hits))

    def test_title_from_messages(self):
        title = default_title_from_messages([{"role": "user", "content": "Explain recursion"}])
        self.assertIn("Explain", title)

    def test_persist_reload(self):
        item = self.store.create(title="Persist me")
        self.store.set_messages(item["id"], [{"role": "user", "content": "saved"}])
        again = ConversationStore(self.path)
        found = again.get(item["id"])
        self.assertIsNotNone(found)
        self.assertEqual(found["messages"][0]["content"], "saved")

    def test_full_transcript_is_not_truncated_at_100_messages(self):
        item = self.store.active()
        messages = [
            {"role": "user" if index % 2 == 0 else "assistant", "content": "wiadomość {}".format(index)}
            for index in range(125)
        ]
        self.store.set_messages(item["id"], messages)
        again = ConversationStore(self.path)
        self.assertEqual(len(again.get(item["id"])["messages"]), 125)
        self.assertEqual(again.get(item["id"])["messages"][-1]["content"], "wiadomość 124")

    def test_context_for_retrieves_relevant_pair_from_another_chat(self):
        old = self.store.create(title="Projekt NEXUS")
        self.store.set_messages(
            old["id"],
            [
                {"role": "user", "content": "Budujemy silnik pamięci długoterminowej NEXUS."},
                {"role": "assistant", "content": "Zapis będzie lokalny w SQLite i przetrwa aktualizacje APK."},
            ],
        )
        self.store.create(title="Nowa rozmowa")
        context = self.store.context_for("pamięć SQLite NEXUS", limit=4)
        self.assertIn("Projekt NEXUS", context)
        self.assertIn("SQLite", context)
        self.assertIn("długoterminowej", context)


if __name__ == "__main__":
    unittest.main()
