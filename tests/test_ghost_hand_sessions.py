import tempfile
import unittest
from pathlib import Path

from nexus_ghost.manager import GhostHandManager
from nexus_ghost.store import GhostHandStore
from nexus_ghost.controller import GhostHandController
from nexus_ghost.chat_integration import handle_ghost_hand_message_sync as handle_ghost_hand_message


class SessionIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-sess-"))
        self.db = self.tmp / "ghost.db"
        self.store = GhostHandStore(self.db)
        self.workspace = self.tmp  # not a real git repo; we only test state

    def _ctrl(self, session_id: str) -> GhostHandController:
        return GhostHandController(self.workspace, session_id, self.store)

    def test_two_sessions_independent_plans(self):
        a = self._ctrl("user-a-session")
        b = self._ctrl("user-b-session")
        plan_a = a.analyze_and_plan("napraw", a.collect_diagnostics())
        plan_b = b.analyze_and_plan("napraw", b.collect_diagnostics())
        self.assertNotEqual(plan_a["plan_id"], plan_b["plan_id"])
        # User B cannot confirm user A's plan
        self.assertFalse(b.confirm_plan(plan_a["plan_id"]))
        # User A can confirm own plan
        self.assertTrue(a.confirm_plan(plan_a["plan_id"]))

    def test_plan_hijack_rejected(self):
        a = self._ctrl("alice")
        plan = a.analyze_and_plan("napraw", a.collect_diagnostics())
        attacker = self._ctrl("eve")
        self.assertFalse(attacker.confirm_plan(plan["plan_id"]))

    def test_persistence_across_restart(self):
        session = "persist-user"
        c1 = self._ctrl(session)
        plan = c1.analyze_and_plan("napraw", c1.collect_diagnostics())
        c1.confirm_plan(plan["plan_id"])
        # Simulate restart: new controller from same store
        c2 = GhostHandController(self.workspace, session, self.store)
        self.assertEqual(c2.confirmed_plan_id, plan["plan_id"])
        self.assertEqual(c2.attempts, 0)  # no worktree created yet
        # Attempts also persist
        c1.attempts = 2
        c1._save_state()
        c3 = GhostHandController(self.workspace, session, self.store)
        self.assertEqual(c3.attempts, 2)

    def test_confirmation_single_use_and_status(self):
        c = self._ctrl("status-user")
        plan = c.analyze_and_plan("napraw", c.collect_diagnostics())
        self.assertEqual(plan["status"], "awaiting_confirmation")
        self.assertTrue(c.confirm_plan(plan["plan_id"]))
        self.assertEqual(c.pending_plan["status"], "confirmed")
        self.assertFalse(c.confirm_plan(plan["plan_id"]))
        self.assertTrue(c.consume_confirmation(plan["plan_id"]))
        self.assertEqual(c.pending_plan["status"], "consumed")
        self.assertFalse(c.consume_confirmation(plan["plan_id"]))
        c.invalidate_confirmation()
        self.assertFalse(c.is_confirmed_for(plan["plan_id"]))

    def test_failed_setup_keeps_confirmation_retryable_without_reconfirming(self):
        c = self._ctrl("retry-user")
        plan = c.analyze_and_plan("napraw", c.collect_diagnostics())
        command = f"potwierdź plan_id: {plan['plan_id']}"

        first = handle_ghost_hand_message(command, c)
        self.assertEqual(first["status"], "failed")
        self.assertTrue(c.is_confirmed_for(plan["plan_id"]))
        self.assertFalse(c.pending_plan.get("consumed", False))

        second = handle_ghost_hand_message(command, c)
        self.assertEqual(second["status"], "failed")
        self.assertTrue(c.is_confirmed_for(plan["plan_id"]))
        self.assertFalse(c.pending_plan.get("consumed", False))

    def test_manager_requires_real_session(self):
        mgr = GhostHandManager(self.workspace, self.db)
        with self.assertRaises(ValueError):
            mgr.get("default")
        with self.assertRaises(ValueError):
            mgr.get("")

    def test_chat_flow_status_no_patch(self):
        c = self._ctrl("chat-user")
        r1 = handle_ghost_hand_message("NEXUS, napraw błąd", c)
        self.assertEqual(r1["status"], "awaiting_confirmation")
        self.assertFalse(c.is_confirmed_for(r1["plan_id"]))
        # Confirmation is a separate user action; worktree setup may fail in this fixture.
        r2 = handle_ghost_hand_message(f"potwierdź plan_id: {r1['plan_id']}", c)
        self.assertIn(r2["status"], ("patch_required", "failed", "confirm_rejected"))
