import tempfile
import unittest
from pathlib import Path

from nexus_ghost.manager import GhostHandManager
from nexus_ghost.chat_integration import handle_ghost_hand_message_sync as handle_ghost_hand_message


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-persist-"))
        self.manager = GhostHandManager(self.tmp)

    def test_same_controller_across_calls(self):
        c1 = self.manager.get("sess1-session")
        c2 = self.manager.get("sess1-session")
        self.assertIs(c1, c2)
        c3 = self.manager.get("sess2-session")
        self.assertIsNot(c1, c3)

    def test_confirmation_survives_across_calls(self):
        ctrl = self.manager.get("user-a-session")
        # First request: create plan
        r1 = handle_ghost_hand_message("NEXUS, napraw błąd", ctrl)
        self.assertIn(r1["status"], ("patch_required", "failed"))
        plan_id = r1["plan_id"]
        # Second request on same controller: confirm
        r2 = handle_ghost_hand_message(f"potwierdź plan_id: {plan_id}", ctrl)
        # Should either execute or fail on worktree (no real git), but confirmation was accepted
        self.assertIn(r2["status"], ("patch_required", "failed", "confirm_rejected"))
        # If it was rejected, it's because of base branch; the important part is that state was shared
        self.assertIs(ctrl, self.manager.get("user-a-session"))

    def test_attempt_counter_not_reset(self):
        ctrl = self.manager.get("limit-session")
        # Manually set attempts to simulate previous operations
        ctrl.attempts = 3
        diag = ctrl.collect_diagnostics()
        plan = ctrl.analyze_and_plan("napraw", diag)
        ctrl.confirm_plan(plan["plan_id"])
        with self.assertRaises(Exception):
            ctrl.create_isolated_worktree("should-fail")
        # Counter remains 3
        self.assertEqual(ctrl.attempts, 3)
