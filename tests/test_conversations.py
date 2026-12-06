"""Unit tests for multi-conversation store."""
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui.conversations import ConversationStore, default_title_from_messages
from nexus_ui.storage import load_json, save_json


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


    def test_json_persistence_leaves_valid_file_and_cleans_temp_file(self):
        target = Path(self.tmp.name) / "settings.json"
        payload = {"theme": "phantom", "assistant_name": "NEXUS"}
        save_json(target, payload)
        self.assertEqual(load_json(target, {}), payload)
        self.assertEqual(list(Path(self.tmp.name).glob("settings.json.*.tmp")), [])

    def test_persist_reload(self):
        item = self.store.create(title="Persist me")
        self.store.set_messages(item["id"], [{"role": "user", "content": "saved"}])
        again = ConversationStore(self.path)
        found = again.get(item["id"])
        self.assertIsNotNone(found)
        self.assertEqual(found["messages"][0]["content"], "saved")


if __name__ == "__main__":
    unittest.main()
