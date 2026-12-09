"""Quality helpers and conversation pruning tests."""
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.conversations import ConversationStore


class TestReplyQuality(unittest.TestCase):
    def test_rejects_single_letter(self):
        self.assertFalse(is_usable_reply("D"))
        self.assertFalse(is_usable_reply("."))
        self.assertFalse(is_usable_reply(""))

    def test_accepts_normal(self):
        self.assertTrue(is_usable_reply("Cześć, w czym mogę pomóc?"))

    def test_normalize(self):
        self.assertEqual(normalize_reply("  a\r\nb  "), "a\nb")


class TestPruneEmpty(unittest.TestCase):
    def test_create_reuses_empty(self):
        td = tempfile.TemporaryDirectory()
        path = Path(td.name) / "c.json"
        store = ConversationStore(path)
        a = store.create()
        b = store.create()
        self.assertEqual(a["id"], b["id"])
        empties = [i for i in store.items if not i.get("messages")]
        self.assertEqual(len(empties), 1)
        td.cleanup()

    def test_prune_on_load(self):
        td = tempfile.TemporaryDirectory()
        path = Path(td.name) / "c.json"
        store = ConversationStore(path)
        store.create()
        # Force duplicate empties on disk
        store.items.append(
            {
                "id": "deadbeefcafe",
                "title": "Nowa rozmowa",
                "pinned": False,
                "archived": False,
                "created_at": 1,
                "updated_at": 1,
                "preferred_model": "auto",
                "messages": [],
            }
        )
        store.persist()
        again = ConversationStore(path)
        empties = [i for i in again.items if not i.get("messages")]
        self.assertLessEqual(len(empties), 1)
        td.cleanup()


if __name__ == "__main__":
    unittest.main()
