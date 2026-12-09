"""The NEXUS DEV router must be registered and protected as a whole."""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.dev_api import router as dev_router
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

    def test_dev_status_auth_enforced_matches_configured_api_key(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        client = TestClient(app)
        with patch.dict(os.environ, {"NEXUS_API_KEY": ""}, clear=False):
            payload = client.get("/dev/status").json()
            self.assertFalse(payload.get("auth_enforced"))
        with patch.dict(os.environ, {"NEXUS_API_KEY": "test-dev-key"}, clear=False):
            denied = client.get("/dev/status")
            self.assertEqual(denied.status_code, 401)
            ok = client.get("/dev/status", headers={"X-Nexus-Api-Key": "test-dev-key"})
            self.assertEqual(ok.status_code, 200)
            self.assertTrue(ok.json().get("auth_enforced"))
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()


if __name__ == "__main__":
    unittest.main()
