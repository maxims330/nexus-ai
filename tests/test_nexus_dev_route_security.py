"""The NEXUS DEV router must be registered and protected as a whole."""

import unittest

from backend.app import app
from backend.dev_api import router as dev_router
from backend.security import enforce_api_key, enforce_rate_limit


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


if __name__ == "__main__":
    unittest.main()
