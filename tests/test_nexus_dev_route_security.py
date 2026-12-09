"""The NEXUS DEV router must be registered and protected as a whole."""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.dev_api import enforce_dev_key, router as dev_router
from backend.security import _RATE_EVENTS, enforce_api_key, enforce_rate_limit


class NexusDevRouteSecurityTests(unittest.TestCase):
    def test_dev_routes_are_registered_in_backend_openapi(self):
        paths = set(app.openapi()["paths"])
        self.assertTrue({
            "/dev/status",
            "/dev/diagnose",
            "/dev/plan",
            "/dev/feature",
            "/dev/approve",
            "/dev/reject",
            "/dev/tests",
            "/dev/rollback",
            "/dev/pending",
            "/dev/report",
        }.issubset(paths), "registered paths: " + repr(sorted(paths)))

    def test_every_dev_route_has_auth_and_rate_limit_dependencies(self):
        self.assertTrue(dev_router.routes)
        for route in dev_router.routes:
            dependency_calls = {
                dependency.call for dependency in route.dependant.dependencies
            }
            self.assertIn(enforce_api_key, dependency_calls, route.path)
            self.assertIn(enforce_rate_limit, dependency_calls, route.path)
            self.assertIn(enforce_dev_key, dependency_calls, route.path)

    def test_dev_status_requires_dev_key_even_when_chat_key_set(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        client = TestClient(app)
        with patch.dict(
            os.environ,
            {"NEXUS_API_KEY": "chat-key", "NEXUS_DEV_API_KEY": ""},
            clear=False,
        ):
            # Fail-closed: missing NEXUS_DEV_API_KEY hides /dev entirely.
            self.assertEqual(client.get("/dev/status").status_code, 404)
        with patch.dict(
            os.environ,
            {"NEXUS_API_KEY": "chat-key", "NEXUS_DEV_API_KEY": "dev-key"},
            clear=False,
        ):
            denied = client.get("/dev/status", headers={"X-Nexus-Api-Key": "chat-key"})
            self.assertEqual(denied.status_code, 401)
            ok = client.get(
                "/dev/status",
                headers={
                    "X-Nexus-Api-Key": "chat-key",
                    "X-Nexus-Dev-Key": "dev-key",
                },
            )
            self.assertEqual(ok.status_code, 200)
            self.assertTrue(ok.json().get("auth_enforced"))
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()


if __name__ == "__main__":
    unittest.main()
