"""Testy rzeczywistego routingu HTTP endpointów /dev/* (FastAPI TestClient).

Testy uruchamiają prawdziwą aplikację FastAPI, więc sprawdzają:

* rejestrację routera (ścieżki faktycznie istnieją),
* deserializację i walidację ciał żądań przez Pydantic,
* działanie middleware autoryzacji na poziomie HTTP,
* pełne kody odpowiedzi (401 / 403 / 404 / 409 / 422 / 200),
* że publiczny /health nie ujawnia danych diagnostycznych,
* że /dev/rollback wymaga tokenu zatwierdzenia,
* że wykonanie testów idzie wyłącznie przez zarejestrowany runner izolacji.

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
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

VALID_TOKEN = "S" * 48


def _request(path, token=None):
    """Minimalne żądanie dla testów wywołujących handlery bezpośrednio."""
    headers = {} if token is None else {"x-nexus-client-token": token}
    return SimpleNamespace(url=SimpleNamespace(path=path), headers=headers)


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

    # -- /devices nie jest objęte prefiksem ------------------------------
    def test_devices_path_is_not_treated_as_dev_prefix(self):
        """Ścieżka /devices nie może wejść w ochronę prefiksu /dev/."""
        from backend.app import _is_protected_path

        self.assertFalse(_is_protected_path("/devices"))
        response = self.client.get("/devices")
        self.assertNotEqual(response.status_code, 401)
        self.assertEqual(response.status_code, 404)

    def test_dev_prefix_without_slash_is_not_protected_namespace(self):
        from backend.app import _is_protected_path

        self.assertFalse(_is_protected_path("/dev"))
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

    # -- approve / reject / tests / rollback przez HTTP ------------------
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

    def test_rollback_without_token_field_is_rejected_over_http(self):
        """Bez pola token żądanie nie przechodzi walidacji — 422."""
        response = self.client.post(
            "/dev/rollback",
            json={"change_id": "never-applied"},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 422)

    def test_rollback_with_wrong_token_is_refused_over_http(self):
        response = self.client.post(
            "/dev/rollback",
            json={"change_id": "never-applied", "token": "W" * 32},
            headers={"x-nexus-client-token": VALID_TOKEN},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json().get("rolled_back"))

    def test_rollback_with_foreign_token_is_refused_over_http(self):
        """Token innej zmiany nie uprawnia do wycofania tej zmiany."""
        response = self.client.post(
            "/dev/rollback",
            json={"change_id": "change-of-someone-else", "token": "O" * 40},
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

    # -- izolacja stanu --------------------------------------------------
    def test_state_dir_is_used_and_repo_untouched(self):
        """Stan silnika trafia do NEXUS_DEV_STATE_DIR, nie do repozytorium."""
        state_dir = Path(os.environ["NEXUS_DEV_STATE_DIR"])
        self.assertTrue(state_dir.is_dir())
        self.client.get("/dev/pending", headers={"x-nexus-client-token": VALID_TOKEN})
        self.assertNotIn("nexus-ai", str(state_dir))
        repo_scripts = Path(__file__).resolve().parent.parent / "scripts" / "reports"
        if repo_scripts.is_dir():
            for candidate in ("dev_approvals.db", "dev_rollback.db"):
                self.assertFalse(
                    (repo_scripts / candidate).exists(),
                    "Test zapisał stan w repozytorium: {}".format(candidate),
                )


class DevStatusSafetyTests(unittest.TestCase):
    """_dev_status musi zwracać wyłącznie ogólny stan — bez szczegółów."""

    def test_dev_status_reports_failure_without_leaking_details(self):
        from backend import app as backend_app

        with patch(
            "nexus_dev.manager.get_dev_engine",
            side_effect=RuntimeError("/srv/tajna/sciezka token=abc123"),
        ):
            payload = backend_app._dev_status()
        self.assertFalse(payload["dev_engine_ready"])
        # Żaden szczegół wewnętrzny nie może wyciec.
        blob = str(payload)
        for forbidden in ("RuntimeError", "/srv", "tajna", "abc123", "token", "Traceback"):
            self.assertNotIn(forbidden, blob)

    def test_dev_status_reports_ready_without_secrets(self):
        from backend import app as backend_app
        from types import SimpleNamespace

        fake = SimpleNamespace(
            status=lambda: {
                "workspace": "/srv/nexus-ai",
                "branch": "astra/client-b-integration",
                "modules": ["approval", "rollback"],
                "model_available": False,
                "pending_approvals": [],
            }
        )
        with patch("nexus_dev.manager.get_dev_engine", return_value=fake):
            payload = backend_app._dev_status()
        self.assertTrue(payload["dev_engine_ready"])
        blob = str(payload)
        self.assertNotIn("/srv", blob)
        self.assertNotIn("astra/client-b-integration", blob)


class PublicHealthRedactionTests(unittest.TestCase):
    """Publiczny /health nie może ujawniać danych diagnostycznych."""

    def test_health_returns_only_minimal_fields(self):
        from backend.app import health

        with patch("backend.app.get_nexus_core", side_effect=ValueError("brak")):
            payload = health()
        self.assertEqual(payload.get("status"), "ok")
        self.assertEqual(payload.get("service"), "nexus-ai")
        self.assertIn("api_version", payload)
        self.assertEqual(set(payload.keys()), {"status", "service", "api_version"})

    def test_health_does_not_leak_diagnostic_fields(self):
        from backend.app import health

        payload = health()
        blob = str(payload)
        for forbidden in (
            "client_auth_configured",
            "core_ready",
            "providers_configured",
            "provider_count",
            "skipped_count",
            "ghost_hand_enabled",
            "git_workspace_available",
            "git_branch",
            "autorepair_ready",
            "dev_engine_ready",
            "dev_modules_count",
            "NEXUS_CLIENT_TOKEN",
        ):
            self.assertNotIn(forbidden, blob, "wyciek pola: " + forbidden)

    def test_health_reachable_without_authorization(self):
        from backend.app import _is_protected_path

        self.assertFalse(_is_protected_path("/health"))

    def test_diagnostic_helpers_still_exist_for_internal_use(self):
        """Funkcje diagnostyczne zachowane — usunięte tylko z /health."""
        from backend import app as backend_app

        for name in ("_core_status", "_ghost_hand_status", "_dev_status"):
            self.assertTrue(
                callable(getattr(backend_app, name, None)),
                "brak funkcji wewnętrznej: " + name,
            )


class RollbackEndpointAuthorizationTests(unittest.TestCase):
    """Endpoint /dev/rollback wymaga tokenu zatwierdzenia."""

    def test_rollback_request_requires_token_field(self):
        from pydantic import ValidationError

        from backend.dev_api import RollbackRequest

        with self.assertRaises(ValidationError):
            RollbackRequest(change_id="chg1")
        with self.assertRaises(ValidationError):
            RollbackRequest(change_id="chg1", token="short")

    def test_rollback_without_valid_token_is_refused(self):
        from backend import dev_api
        from backend.dev_api import RollbackRequest

        with patch.object(dev_api, "get_engine") as factory:
            factory.return_value = SimpleNamespace(
                rollback=lambda change_id, token: {
                    "rolled_back": False,
                    "change_id": change_id,
                    "error": "Brak uprawnienia do wycofania tej zmiany",
                }
            )
            body = RollbackRequest(change_id="chg1", token="T" * 32)
            result = dev_api.dev_rollback(body, _request("/dev/rollback"))
        self.assertFalse(result["rolled_back"])

    def test_rollback_passes_token_to_engine(self):
        """Token z żądania musi trafić do silnika — nie może być pominięty."""
        from backend import dev_api

        seen = {}

        def fake_rollback(change_id, token):
            seen["change_id"] = change_id
            seen["token"] = token
            return {"rolled_back": True, "change_id": change_id, "restored": []}

        with patch.object(dev_api, "get_engine") as factory:
            factory.return_value = SimpleNamespace(rollback=fake_rollback)
            body = dev_api.RollbackRequest(change_id="chg9", token="X" * 40)
            result = dev_api.dev_rollback(body, _request("/dev/rollback"))

        self.assertTrue(result["rolled_back"])
        self.assertEqual(seen["change_id"], "chg9")
        self.assertEqual(seen["token"], "X" * 40)

    def test_rollback_does_not_expose_force_flag(self):
        """force=True nie może być ustawiane przez HTTP."""
        from pydantic import ValidationError

        from backend.dev_api import RollbackRequest

        with self.assertRaises(ValidationError):
            RollbackRequest(change_id="chg1", token="T" * 32, force=True)


class IsolatedRunnerGateTests(unittest.TestCase):
    """Wykonanie testów przechodzi wyłącznie przez zarejestrowany runner."""

    def setUp(self):
        from nexus_dev.test_engine import clear_isolated_runner

        clear_isolated_runner()

    def tearDown(self):
        from nexus_dev.test_engine import clear_isolated_runner

        clear_isolated_runner()

    def test_env_var_does_not_unlock_execution(self):
        from nexus_dev.test_engine import detect_isolation

        with patch.dict(os.environ, {"NEXUS_DEV_TEST_ISOLATION": "container"}):
            status = detect_isolation()
        self.assertFalse(status.available)

    def test_fake_runner_without_isolation_flag_is_rejected(self):
        from nexus_dev.test_engine import TestResult, register_isolated_runner

        class FakeRunner:
            mechanism = "fake"

            def run(self, workspace, targets, timeout):
                return TestResult(ran=True, passed=True)

        with self.assertRaises(ValueError):
            register_isolated_runner(FakeRunner())

    def test_code_is_not_executed_without_runner(self):
        """Kod testowy nie może zostać wykonany lokalnie bez runnera."""
        import tempfile

        from nexus_dev.test_engine import TestEngine

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_trap.py").write_text(
                "raise SystemExit('KOD WYKONANY LOKALNIE')\n", encoding="utf-8"
            )
            engine = TestEngine(root, timeout=20)
            result = engine.run_pytest(["tests"])
        self.assertFalse(result.ran)
        self.assertFalse(result.passed)

    def test_execution_routes_through_runner_not_subprocess(self):
        """Gdy runner jest zarejestrowany, wynik pochodzi wyłącznie z niego."""
        import tempfile

        from nexus_dev.test_engine import (
            TestEngine,
            TestResult,
            register_isolated_runner,
        )

        calls = {"count": 0}

        class GoodRunner:
            mechanism = "test-double"
            executes_isolated = True

            def run(self, workspace, targets, timeout):
                calls["count"] += 1
                return TestResult(
                    ran=True,
                    passed=True,
                    tests_run=2,
                    tests_passed=2,
                    command=["isolated-runner"],
                )

        register_isolated_runner(GoodRunner())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            # Ten plik przerwałby zwykły proces — dowód, że nie był uruchamiany.
            (root / "tests" / "test_trap.py").write_text(
                "raise SystemExit('KOD WYKONANY LOKALNIE')\n", encoding="utf-8"
            )
            engine = TestEngine(root, timeout=20)
            result = engine.run_pytest(["tests"])

        self.assertEqual(calls["count"], 1)
        self.assertTrue(result.ran)
        self.assertEqual(result.command, ["isolated-runner"])

    def test_runner_error_does_not_fall_back_to_subprocess(self):
        import tempfile

        from nexus_dev.test_engine import TestEngine, register_isolated_runner

        class BoomRunner:
            mechanism = "boom"
            executes_isolated = True

            def run(self, workspace, targets, timeout):
                raise RuntimeError("padl")

        register_isolated_runner(BoomRunner())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_x.py").write_text(
                "def test_ok():\n    assert True\n", encoding="utf-8"
            )
            engine = TestEngine(root, timeout=20)
            result = engine.run_pytest(["tests"])
        self.assertFalse(result.ran)
        self.assertIn("Runner izolacji", result.error or "")

    def test_runner_returning_wrong_type_is_rejected(self):
        import tempfile

        from nexus_dev.test_engine import TestEngine, register_isolated_runner

        class BadRunner:
            mechanism = "bad"
            executes_isolated = True

            def run(self, workspace, targets, timeout):
                return {"ran": True}

        register_isolated_runner(BadRunner())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "tests" / "test_x.py").write_text(
                "def test_ok():\n    assert True\n", encoding="utf-8"
            )
            engine = TestEngine(root, timeout=20)
            result = engine.run_pytest(["tests"])
        self.assertFalse(result.ran)


if __name__ == "__main__":
    unittest.main()
