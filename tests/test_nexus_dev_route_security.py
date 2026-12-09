"""The NEXUS DEV router must be registered and closed unless a dev key exists."""

import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from backend.app import app
from backend.dev_api import router as dev_router
from backend.security import enforce_api_key, enforce_dev_api_key, enforce_rate_limit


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
            self.assertIn(enforce_dev_api_key, dependency_calls, route.path)

    def test_dev_is_hidden_when_dev_key_is_not_configured(self):
        with mock.patch.dict(os.environ, {"NEXUS_DEV_API_KEY": "", "NEXUS_API_KEY": ""}, clear=False):
            client = TestClient(app)
            response = client.get("/dev/status")
        self.assertEqual(response.status_code, 404)

    def test_dev_rejects_a_wrong_key_and_accepts_the_configured_one(self):
        with mock.patch.dict(os.environ, {"NEXUS_DEV_API_KEY": "dev-key-for-test", "NEXUS_API_KEY": ""}, clear=False):
            client = TestClient(app)
            rejected = client.get("/dev/status", headers={"X-Nexus-Dev-Key": "wrong-key"})
            accepted = client.get("/dev/status", headers={"X-Nexus-Dev-Key": "dev-key-for-test"})
        self.assertEqual(rejected.status_code, 401)
        self.assertEqual(accepted.status_code, 200)
        self.assertNotIn("dev-key-for-test", accepted.text)

    def test_chat_health_stays_available_without_a_dev_key(self):
        with mock.patch.dict(os.environ, {"NEXUS_DEV_API_KEY": "", "NEXUS_API_KEY": ""}, clear=False):
            client = TestClient(app)
            response = client.get("/health")
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
