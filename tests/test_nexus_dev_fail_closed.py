"""Audit: /dev/* must be closed unless NEXUS_DEV_API_KEY is set."""

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.dev_api import enforce_dev_key, router as dev_router
from backend.security import _RATE_EVENTS


class NexusDevFailClosedTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self.client = TestClient(app)

    def tearDown(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_every_dev_route_requires_the_dev_key(self):
        for route in dev_router.routes:
            calls = {d.call for d in route.dependant.dependencies}
            self.assertIn(enforce_dev_key, calls, route.path)

    def test_dev_is_disabled_without_dev_key_even_if_chat_is_open(self):
        env = {"NEXUS_DEV_API_KEY": "", "NEXUS_API_KEY": ""}
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(self.client.get("/dev/status").status_code, 404)
            resp = self.client.post("/dev/plan", json={"report": "x"})
            self.assertEqual(resp.status_code, 404)
            self.assertNotIn("approval_token", resp.text)

    def test_wrong_or_missing_dev_key_is_rejected(self):
        with mock.patch.dict(
            os.environ,
            {"NEXUS_DEV_API_KEY": "dev-key-123456", "NEXUS_API_KEY": ""},
            clear=False,
        ):
            self.assertEqual(self.client.get("/dev/status").status_code, 401)
            bad = self.client.get(
                "/dev/status", headers={"X-Nexus-Dev-Key": "nope"}
            )
            self.assertEqual(bad.status_code, 401)
            ok = self.client.get(
                "/dev/status", headers={"X-Nexus-Dev-Key": "dev-key-123456"}
            )
            self.assertEqual(ok.status_code, 200)
            self.assertTrue(ok.json().get("auth_enforced"))


if __name__ == "__main__":
    unittest.main()
