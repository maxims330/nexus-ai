"""Ari nexus_ui Ghost Hand routing helpers (no Kivy)."""

import unittest
from pathlib import Path

from nexus_ui.ghost_hand_client import (
    extract_plan_id,
    format_ghost_hand_status,
    ghost_hand_reply_text,
    should_route_to_ghost_hand,
)

ROOT = Path(__file__).resolve().parents[1]


class GhostHandClientUiTests(unittest.TestCase):
    def test_routes_repair_and_confirm(self):
        self.assertTrue(should_route_to_ghost_hand("napraw błąd w testach izolacji"))
        self.assertTrue(should_route_to_ghost_hand("Ghost Hand: crash na starcie"))
        self.assertTrue(should_route_to_ghost_hand("potwierdź plan_id: abcdef12"))
        self.assertTrue(should_route_to_ghost_hand("confirm plan_id=deadbeef99"))
        self.assertTrue(should_route_to_ghost_hand("fix the bug in chat worker"))

    def test_skips_ordinary_chat_and_known_off(self):
        self.assertFalse(should_route_to_ghost_hand("cześć, jak się masz?"))
        self.assertFalse(should_route_to_ghost_hand("jaki error code oznacza timeout?"))
        self.assertFalse(should_route_to_ghost_hand("nie działa wifi"))
        self.assertFalse(
            should_route_to_ghost_hand("napraw błąd", capabilities={"ghost_hand": False})
        )
        # Unknown/missing capability still routes (503 falls back to chat).
        self.assertTrue(should_route_to_ghost_hand("napraw błąd", capabilities={}))

    def test_reply_and_plan_helpers(self):
        self.assertEqual(extract_plan_id("potwierdź plan_id: abcdef12"), "abcdef12")
        self.assertEqual(
            ghost_hand_reply_text({"message": "Plan gotowy", "reply": ""}),
            "Plan gotowy",
        )
        self.assertEqual(
            ghost_hand_reply_text({"status": "awaiting_confirmation", "plan_id": "ab"}),
            "Ghost Hand: awaiting_confirmation · plan_id=ab",
        )
        self.assertIn("tak", format_ghost_hand_status({"ghost_hand": True, "ghost_hand_publish": False}))
        self.assertIn("nie", format_ghost_hand_status({"ghost_hand": False}))

    def test_runtime_fixes_wires_ghost_hand(self):
        text = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")
        self.assertIn("_dispatch_ghost_hand", text)
        self.assertIn("_ghost_hand_fallback_to_chat", text)
        self.assertIn("/ghost-hand", text)
        self.assertIn("should_route_to_ghost_hand", text)
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('__version__ = "0.4.5"', main)
        self.assertIn('"_dispatch_ghost_hand"', main)


if __name__ == "__main__":
    unittest.main()
