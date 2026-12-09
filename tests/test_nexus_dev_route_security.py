"""The NEXUS DEV router must be registered and protected as a whole."""

from fastapi.routing import APIRoute

from backend.app import app
from backend.security import enforce_api_key, enforce_rate_limit


def test_dev_routes_are_registered():
    paths = {
        route.path
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/dev/")
    }
    assert {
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
    }.issubset(paths)


def test_every_dev_route_has_auth_and_rate_limit_dependencies():
    routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/dev/")
    ]
    assert routes
    for route in routes:
        dependency_calls = {dependency.call for dependency in route.dependant.dependencies}
        assert enforce_api_key in dependency_calls, route.path
        assert enforce_rate_limit in dependency_calls, route.path
