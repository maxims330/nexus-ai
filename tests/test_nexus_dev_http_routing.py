"""Testy rzeczywistego routingu HTTP endpointów /dev/* (FastAPI TestClient).

Testy uruchamiają prawdziwą aplikację FastAPI, więc sprawdzają:

* rejestrację routera (ścieżki faktycznie istnieją),
* deserializację i walidację ciał żądań przez Pydantic,
* działanie middleware autoryzacji na poziomie HTTP,
* pełne kody odpowiedzi (401 / 403 / 404 / 409 / 422 / 200).

Środowisko:
* `NEXUS_DEV_STATE_DIR` wskazuje katalog tymczasowy, aby testy nie tworzyły
  plików stanu w repozytorium,
* `NEXUS_CLIENT_TOKEN` ustawiany na czas testu,
* brak kluczy API — silnik działa z `core=None` i zwraca `requires_model`.

Wymaga `fastapi` oraz `httpx` (TestClient). Brak którejkolwiek z tych
zależności jest BŁĘDEM TWARDYM (ImportError przy imporcie modułu), a nie
pominięciem — brak środowiska nie może wyglądać jak sukces.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

VALID_TOKEN = "S" * 48



class DevHttpRoutingTests(unittest.TestCase):
    """Routing, autoryzacja i walidacja przez prawdziwy stos ASGI."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="nexus-dev-http-")
        cls._env = patch.dict(
            os.environ,
            {
                "NEXUS_CLIENT_TOKEN": VALID_TOKEN,
                "NEXUS_DEV_STATE_DIR": cls._tmp.name,
                "NEXUS_FREE_MODELS": "[]",
            },
        )
        cls._env.start()
        from backend.app import app

        cls.client = TestClient(app)
        cls.app = app

    @classmethod
    def tearDownClass(cls):
        cls._env.stop()
        cls._tmp.cleanup()

    # -- 1. rejestracja routera ------------------------------------------
    def test_all_dev_routes_are_registered(self):
        routes = {
            (getattr(r, "path", None), tuple(sorted(getattr(r, "methods", []) or [])))
            for r in self.app.routes
        }
        paths = {path for path, _ in routes if path}
        expected = {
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
        }
        missing = expected - paths
        self.assertEqual(missing, set(), "Brak zarejestrowanych tras: {}".format(missing))
        self.assertEqual(self.app.version, "0.6.0")
        self.assertIn(( "/dev/status", ("GET",)), routes)

    # -- 2. autoryzacja przez HTTP ---------------------------------------
    def test_dev_endpoints_require_token_over_http(self):
        for path in ("/dev/status", "/dev/pending", "/dev/report"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 401, path)
            self.assertEqual(response.json().get("code"), "invalid_client_token")

    def test_dev_endpoints_reject_wrong_token_over_http(self):
        response = self.client.get(
            "/dev/status", headers={"x-nexus-client-token": "wrong-token"}
        )
        self.assertEqual(response.status_code, 401)

    def test_dev_endpoints_accept_valid_token_over_http(self):
        response = self.client.get(
            "/dev/status", headers={"x-nexus-client-token": VALID_TOKEN}
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload.get("auth_enforced"))

    def test_dev_fails_closed_over_http_when_server_token_missing(self):
        with patch.dict(os.environ, {"NEXUS_CLIENT_TOKEN": ""}):
            response = self.client.get(
                "/dev/status", headers={"x-nexus-client-token": VALID_TOKEN}
            )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json().get("code"), "client_auth_not_configured")

    def test_post_endpoints_also_protected(self):
        for path in (
            "/dev/diagnose",
            "/dev/plan",
            "/dev/feature",
            "/dev/approve",
            "/dev/reject",
            "/dev/tests",
            "/dev/rollback",
        ):
            response = self.client.post(path, json={})
            self.assertEqual(response.status_code, 401, path)

    # -- 7. /devices nie jest objęte prefiksem ---------------------------
    def test_devices_path_is_not_treated_as_dev_prefix(self):
        """Ścieżka /devices nie może wejść w ochronę prefiksu /dev/."""
        from backend.app import _is_protected_path

        self.assertFalse(_is_protected_path("/devices"))
        # Aplikacja nie ma trasy /devices; brak tokenu nie może dać 401 z /dev/.
        response = self.client.get("/devices")
        self.assertNotEqual(response.status_code, 401)
        self.assertEqual(response.status_code, 404)

    def test_dev_prefix_without_slash_is_not_protected_namespace(self):
        from backend.app import _is_protected_path

        # "/dev" sam w sobie nie jest kończony ukośnikiem -> nie łapie prefiksu.
        self.assertFalse(_is_protected_path("/dev"))
        # Ale realne endpointy są chronione.
        self.assertTrue(_is_protected_path("/dev/status"))

    # -- 3. walidacja i deserializacja -----------------------------------
    def test_plan_rejects_empty_report_over_http(self):
        response = self.client.post(
            "/dev/plan",
            json={"report": ""},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 422)

    def test_plan_rejects_missing_body_field(self):
        response = self.client.post(
            "/dev/plan",
            json={"logs": "x"},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 422)

    def test_approve_rejects_short_token_field(self):
        response = self.client.post(
            "/dev/approve",
            json={"change_id": "c1", "token": "short"},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 422)

    def test_feature_rejects_empty_request(self):
        response = self.client.post(
            "/dev/feature",
            json={"request": ""},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 422)

    def test_diagnose_accepts_empty_defaults_over_http(self):
        response = self.client.post(
            "/dev/diagnose",
            json={},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("syntax_ok", payload)

    def test_reject_requires_reason_type(self):
        response = self.client.post(
            "/dev/reject",
            json={"change_id": "c1", "token": VALID_TOKEN, "reason": "x" * 600},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 422)

    # -- 6. approve / reject / tests / rollback przez HTTP ---------------
    def test_approve_unknown_change_returns_404_over_http(self):
        response = self.client.post(
            "/dev/approve",
            json={"change_id": "does-not-exist", "token": VALID_TOKEN},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 404)

    def test_tests_for_unapplied_change_reports_not_run(self):
        response = self.client.post(
            "/dev/tests",
            json={"change_id": "never-applied", "targets": []},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload.get("ran"))
        self.assertFalse(payload.get("passed"))

    def test_rollback_unknown_change_reports_failure(self):
        response = self.client.post(
            "/dev/rollback",
            json={"change_id": "never-applied"},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json().get("rolled_back"))

    def test_pending_and_report_over_http(self):
        pending = self.client.get(
            "/dev/pending", headers={"x-nexus-client-token": VALID_TOKEN}
        )
        self.assertEqual(pending.status_code, 200)
        self.assertIn("pending", pending.json())

        report = self.client.get(
            "/dev/report", headers={"x-nexus-client-token": VALID_TOKEN}
        )
        self.assertEqual(report.status_code, 200)
        self.assertIsInstance(report.json(), dict)

    # -- 5. izolacja stanu ------------------------------------------------
    def test_state_dir_is_used_and_repo_untouched(self):
        """Stan silnika trafia do NEXUS_DEV_STATE_DIR, nie do repozytorium."""
        state_dir = Path(os.environ["NEXUS_DEV_STATE_DIR"])
        self.assertTrue(state_dir.is_dir())
        # Wywołanie endpointu inicjalizującego silnik
        self.client.get("/dev/pending", headers={"x-nexus-client-token": VALID_TOKEN})
        # Katalog stanu żyje w tmp, nie w drzewie projektu.
        self.assertNotIn("nexus-ai", str(state_dir))
        repo_scripts = Path(__file__).resolve().parent.parent / "scripts" / "reports"
        # Jeśli katalog istnieje, nie może zawierać naszej bazy testowej.
        if repo_scripts.is_dir():
            for candidate in ("dev_approvals.db", "dev_rollback.db"):
                self.assertFalse(
                    (repo_scripts / candidate).exists(),
                    "Test zapisał stan w repozytorium: {}".format(candidate),
                )


class DevStatusErrorVisibilityTests(unittest.TestCase):
    """_dev_status musi ujawniać, że silnik nie wstał — nie ukrywać błędu."""

    def test_dev_status_reports_failure_instead_of_silent_fallback(self):
        from backend import app as backend_app

        with patch(
            "nexus_dev.manager.get_dev_engine",
            side_effect=RuntimeError("symulowany błąd inicjalizacji"),
        ):
            payload = backend_app._dev_status()
        self.assertFalse(payload["dev_engine_ready"])
        # Pole z przyczyną musi istnieć, aby awaria nie była cicha.
        self.assertIn("dev_engine_error", payload)
        self.assertIn("RuntimeError", payload["dev_engine_error"])

    def test_dev_status_reports_ready_when_engine_starts(self):
        from backend import app as backend_app
        from types import SimpleNamespace

        fake = SimpleNamespace(
            status=lambda: {
                "modules": ["approval", "rollback"],
                "model_available": False,
                "pending_approvals": [],
            }
        )
        with patch("nexus_dev.manager.get_dev_engine", return_value=fake):
            payload = backend_app._dev_status()
        self.assertTrue(payload["dev_engine_ready"])
        self.assertEqual(payload["dev_modules"], ["approval", "rollback"])
        self.assertNotIn("dev_engine_error", payload)


if __name__ == "__main__":
    unittest.main()
