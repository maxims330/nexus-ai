"""Ghost Hand HTTP surface on the current mainline backend."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app


class GhostHandApiTests(unittest.TestCase):
    def setUp(self):
        os.environ.pop("NEXUS_GHOST_WORKSPACE", None)
        os.environ.pop("NEXUS_API_KEY", None)
        self.client = TestClient(app)

    def test_health_reports_ghost_hand_off_without_workspace(self):
        payload = self.client.get("/health").json()
        self.assertFalse(payload["ghost_hand"])
        self.assertIn("NEXUS_GHOST_WORKSPACE", payload.get("ghost_hand_note", ""))

    def test_ghost_hand_endpoint_requires_workspace(self):
        response = self.client.post(
            "/ghost-hand",
            json={"message": "napraw błąd", "session_id": "a" * 16},
        )
        self.assertEqual(response.status_code, 503)

    def test_ghost_hand_endpoint_works_with_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("x\n", encoding="utf-8")
            with patch.dict(os.environ, {"NEXUS_GHOST_WORKSPACE": str(root)}):
                response = self.client.post(
                    "/ghost-hand",
                    json={"message": "napraw błąd w czacie", "session_id": "b" * 16},
                )
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload.get("ghost_hand"))
            self.assertEqual(payload.get("status"), "awaiting_confirmation")
            self.assertIn("plan_id", payload)


if __name__ == "__main__":
    unittest.main()
