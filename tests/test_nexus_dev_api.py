"""Testy integracyjne endpointów /dev/* (autoryzacja, decyzje, rollback).

Uruchamiane bez sieci i bez kluczy API. Testy nie wymagają prawdziwego
modelu: engine z `core=None` zwraca jawny status `requires_model`, co jest
poprawnym zachowaniem i jest tu sprawdzane.

Testy autoryzacji działają na middleware `enforce_client_auth` z
backend.app, tak samo jak istniejące tests/test_client_auth.py.

UWAGA o rollbacku: `/dev/rollback` wymaga tokenu zatwierdzenia tej samej
zmiany. Pełny cykl w testach przekazuje ten sam token, którym zmiana została
zatwierdzona — testy nie omijają tego zabezpieczenia.

UWAGA o workspace: `approve()` celowo NIE zwraca klucza `workspace`
(absolutna ścieżka katalogu roboczego nie może wyciekać przez API).
Zwraca `workspace_id`. Testy, które potrzebują ścieżki, czytają stan
wewnętrzny silnika przez `engine._applied[change_id]["workspace"].root`.
"""

from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.app import _is_protected_path, enforce_client_auth


def _request(path, token=None):
    headers = {} if token is None else {"x-nexus-client-token": token}
    return SimpleNamespace(url=SimpleNamespace(path=path), headers=headers)


def _applied_root(engine, change_id):
    """Zwróć katalog roboczy zmiany z wewnętrznego stanu silnika.

    Asercja `is not None` jest celowa: po restarcie wpis może mieć
    `workspace=None`, gdy katalog zniknął — wtedy chcemy czytelnego
    komunikatu, a nie `AttributeError` z `NoneType`.
    """
    entry = engine._applied[change_id]["workspace"]
    assert entry is not None, "workspace zmiany nie istnieje — rollback niemożliwy"
    return entry.root


class DevPrefixAuthorizationTests(unittest.TestCase):
    """Każda ścieżka /dev/* musi wymagać tokenu klienta."""

    def test_all_dev_endpoints_are_protected(self):
        for path in (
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
        ):
            self.assertTrue(_is_protected_path(path), path)

    def test_dev_prefix_is_not_prefix_confused_with_other_paths(self):
        self.assertFalse(_is_protected_path("/devices"))
        self.assertFalse(_is_protected_path("/development"))

    def test_existing_protected_paths_still_protected(self):
        for path in ("/chat", "/models", "/ghost/session"):
            self.assertTrue(_is_protected_path(path))

    def test_health_stays_public(self):
        self.assertFalse(_is_protected_path("/health"))

    def test_dev_endpoint_rejects_missing_token(self):
        async def downstream(_request):
            return "reached"

        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "S" * 48}):
            response = asyncio.run(enforce_client_auth(_request("/dev/status"), downstream))
        self.assertEqual(response.status_code, 401)

    def test_dev_endpoint_rejects_wrong_token(self):
        async def downstream(_request):
            return "reached"

        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "S" * 48}):
            response = asyncio.run(
                enforce_client_auth(_request("/dev/approve", "wrong-token"), downstream)
            )
        self.assertEqual(response.status_code, 401)

    def test_dev_endpoint_fails_closed_when_server_token_missing(self):
        async def downstream(_request):
            return "reached"

        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": ""}):
            response = asyncio.run(
                enforce_client_auth(_request("/dev/rollback", "anything"), downstream)
            )
        self.assertEqual(response.status_code, 503)

    def test_dev_endpoint_accepts_valid_token(self):
        async def downstream(_request):
            return "reached"

        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "S" * 48}):
            response = asyncio.run(
                enforce_client_auth(_request("/dev/status", "S" * 48), downstream)
            )
        self.assertEqual(response, "reached")

    def test_approve_requires_token_before_any_engine_call(self):
        reached = {"value": False}

        async def downstream(_request):
            reached["value"] = True
            return "reached"

        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "S" * 48}):
            response = asyncio.run(enforce_client_auth(_request("/dev/approve"), downstream))
        self.assertEqual(response.status_code, 401)
        self.assertFalse(reached["value"])


class DevApiContractTests(unittest.TestCase):
    """Kontrakt wejściowy i zachowanie silnika bez modelu."""

    def test_invalid_input_rejected_by_validation(self):
        from pydantic import ValidationError

        from backend.dev_api import PlanRequest

        with self.assertRaises(ValidationError):
            PlanRequest(report="")
        with self.assertRaises(ValidationError):
            PlanRequest(report="x" * 5000)

    def test_decision_requires_token_field(self):
        from pydantic import ValidationError

        from backend.dev_api import DecisionRequest, TestsRequest

        with self.assertRaises(ValidationError):
            DecisionRequest(change_id="c1", token="short")
        with self.assertRaises(ValidationError):
            TestsRequest(change_id="")
        with self.assertRaises(ValidationError):
            DecisionRequest(change_id="", token="T" * 32)

    def test_feature_request_requires_request_text(self):
        from pydantic import ValidationError

        from backend.dev_api import FeatureRequest

        with self.assertRaises(ValidationError):
            FeatureRequest(request="")
        self.assertEqual(FeatureRequest(request="Dodaj X").request, "Dodaj X")

    def test_approve_with_unknown_change_returns_404(self):
        from fastapi import HTTPException

        from backend import dev_api

        with patch.object(dev_api, "get_engine") as engine_factory:
            engine = SimpleNamespace()
            from nexus_dev.errors import ApprovalRequired

            def _approve(_change_id, _token):
                raise ApprovalRequired("Nieznana zmiana")

            engine.approve = _approve
            engine_factory.return_value = engine
            body = dev_api.DecisionRequest(change_id="missing", token="T" * 32)
            with self.assertRaises(HTTPException) as error:
                dev_api.dev_approve(body, _request("/dev/approve"))
        self.assertEqual(error.exception.status_code, 404)

    def test_approve_with_invalid_token_returns_403(self):
        from fastapi import HTTPException

        from backend import dev_api
        from nexus_dev.errors import ApprovalInvalid

        with patch.object(dev_api, "get_engine") as engine_factory:
            engine = SimpleNamespace()

            def _approve(_change_id, _token):
                raise ApprovalInvalid("Nieprawidłowy token zatwierdzenia")

            engine.approve = _approve
            engine_factory.return_value = engine
            body = dev_api.DecisionRequest(change_id="c1", token="T" * 32)
            with self.assertRaises(HTTPException) as error:
                dev_api.dev_approve(body, _request("/dev/approve"))
        self.assertEqual(error.exception.status_code, 403)

    def test_tampered_content_returns_409(self):
        from fastapi import HTTPException

        from backend import dev_api
        from nexus_dev.errors import ContentChanged

        with patch.object(dev_api, "get_engine") as engine_factory:
            engine = SimpleNamespace()

            def _approve(_change_id, _token):
                raise ContentChanged("Treść zmiany zmieniła się po zatwierdzeniu")

            engine.approve = _approve
            engine_factory.return_value = engine
            body = dev_api.DecisionRequest(change_id="c1", token="T" * 32)
            with self.assertRaises(HTTPException) as error:
                dev_api.dev_approve(body, _request("/dev/approve"))
        self.assertEqual(error.exception.status_code, 409)

    def test_rollback_reports_real_state(self):
        from backend import dev_api

        with patch.object(dev_api, "get_engine") as engine_factory:
            engine = SimpleNamespace(
                rollback=lambda change_id, token: {
                    "rolled_back": False,
                    "change_id": change_id,
                    "error": "Brak zapisanego stanu dla tej zmiany",
                }
            )
            engine_factory.return_value = engine
            body = dev_api.RollbackRequest(change_id="c1", token="T" * 32)
            result = dev_api.dev_rollback(body, _request("/dev/rollback"))
        self.assertFalse(result["rolled_back"])

    def test_rollback_requires_token_in_request_model(self):
        """Pydantic musi wymagać tokenu — bez niego 422."""
        from pydantic import ValidationError

        from backend.dev_api import RollbackRequest

        with self.assertRaises(ValidationError):
            RollbackRequest(change_id="c1")

    def test_rollback_rejects_unknown_fields(self):
        """Nieznane pola są odrzucane, a nie cicho ignorowane."""
        from pydantic import ValidationError

        from backend.dev_api import RollbackRequest

        with self.assertRaises(ValidationError):
            RollbackRequest(change_id="c1", token="T" * 32, force=True)

    def test_rollback_passes_token_to_engine(self):
        """Token z żądania musi trafić do silnika — nie może być pominięty."""
        from backend import dev_api

        seen = {}

        def fake_rollback(change_id, token):
            seen["change_id"] = change_id
            seen["token"] = token
            return {"rolled_back": True, "change_id": change_id}

        with patch.object(dev_api, "get_engine") as factory:
            factory.return_value = SimpleNamespace(rollback=fake_rollback)
            body = dev_api.RollbackRequest(change_id="chg9", token="X" * 40)
            result = dev_api.dev_rollback(body, _request("/dev/rollback"))
        self.assertTrue(result["rolled_back"])
        self.assertEqual(seen["change_id"], "chg9")
        self.assertEqual(seen["token"], "X" * 40)

    def test_reject_marks_change_rejected(self):
        from backend import dev_api

        with patch.object(dev_api, "get_engine") as engine_factory:
            engine = SimpleNamespace(
                reject=lambda change_id, token, reason: {
                    "change_id": change_id,
                    "rejected": True,
                    "reason": reason,
                }
            )
            engine_factory.return_value = engine
            body = dev_api.DecisionRequest(change_id="c1", token="T" * 32, reason="nie")
            result = dev_api.dev_reject(body, _request("/dev/reject"))
        self.assertTrue(result["rejected"])

    def test_status_reports_auth_enforced(self):
        from backend import dev_api

        with patch.object(dev_api, "get_engine") as engine_factory:
            engine = SimpleNamespace(
                status=lambda: {
                    "branch": "astra/client-b-integration",
                    "model_available": False,
                    "modules": ["approval", "rollback"],
                    "pending_approvals": [],
                }
            )
            engine_factory.return_value = engine
            result = dev_api.dev_status(_request("/dev/status"))
        self.assertTrue(result["auth_enforced"])
        self.assertIn("approval", result["modules"])

    def test_status_never_exposes_absolute_paths(self):
        """Odpowiedź /dev/status nie może ujawniać absolutnej ścieżki workspace."""
        from backend import dev_api

        with patch.object(dev_api, "get_engine") as engine_factory:
            engine = SimpleNamespace(
                status=lambda: {
                    "workspace": "(redacted)",
                    "branch": "astra/client-b-integration",
                    "model_available": False,
                    "modules": ["approval", "rollback"],
                    "pending_approvals": [],
                }
            )
            engine_factory.return_value = engine
            result = dev_api.dev_status(_request("/dev/status"))
        blob = str(result)
        self.assertNotIn("/srv", blob)
        self.assertNotIn("/home", blob)
        self.assertNotIn("/tmp/", blob)
        self.assertEqual(result["workspace"], "(redacted)")


class DevEngineApprovalFlowTests(unittest.TestCase):
    """Pełny cykl na prawdziwym silniku, bez modelu i bez sieci."""

    def _engine(self, tmp):
        from pathlib import Path

        from nexus_dev.manager import DevEngine

        workspace = Path(tmp) / "workspace"
        for name in ("nexus_ui", "nexus_core", "nexus_ghost", "nexus_dev", "backend", "tests"):
            (workspace / name).mkdir(parents=True)
        (workspace / "backend" / "app.py").write_text("OLD = 1\n", encoding="utf-8")
        return DevEngine(workspace, Path(tmp) / "state")

    def test_approve_result_does_not_expose_workspace_path(self):
        """Regresja: redakcja ścieżki roboczej nie może zostać cofnięta.

        Odpowiedź `approve()` musi zawierać `workspace_id`, nie zawierać
        `workspace` i nie ujawniać absolutnej ścieżki katalogu roboczego.
        """
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            engine = self._engine(tmp)
            files = {"nexus_core/feature.py": "VALUE = 1\n"}
            token = engine.approvals.create("redact1", {"kind": "repair", "files": files})
            applied = engine.approve("redact1", token)

            self.assertIn("workspace_id", applied)
            self.assertNotIn("workspace", applied)
            self.assertNotIn("workspace_path", applied)

            blob = str(applied)
            self.assertNotIn(str(engine.workspace), blob)
            self.assertNotIn(str(engine.state_dir), blob)
            self.assertNotIn("/tmp/", blob)

    def test_full_cycle_approve_test_rollback(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            engine = self._engine(tmp)
            files = {
                "nexus_core/feature.py": "def double(v):\n    return v * 2\n",
                "tests/test_feature.py": (
                    "from nexus_core.feature import double\n\n"
                    "def test_double():\n    assert double(2) == 4\n"
                ),
            }
            token = engine.approvals.create("flow1", {"kind": "repair", "files": files})

            applied = engine.approve("flow1", token)
            self.assertTrue(applied["applied"])
            self.assertNotIn("workspace", applied)
            work = _applied_root(engine, "flow1")
            self.assertEqual(
                (work / "nexus_core" / "feature.py").read_text(encoding="utf-8"),
                "def double(v):\n    return v * 2\n",
            )
            self.assertFalse((engine.workspace / "nexus_core" / "feature.py").exists())

            # Rollback wymaga tego samego tokenu, którym zmiana została zatwierdzona.
            rolled = engine.rollback("flow1", token)
            self.assertTrue(rolled["rolled_back"])
            self.assertFalse(work.exists())

    def test_rollback_without_token_changes_nothing(self):
        """Nieprawidłowy token nie może zmienić stanu workspace."""
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            engine = self._engine(tmp)
            files = {"nexus_core/feature.py": "VALUE = 1\n"}
            token = engine.approvals.create("flow3", {"kind": "repair", "files": files})
            applied = engine.approve("flow3", token)
            self.assertNotIn("workspace", applied)
            work = _applied_root(engine, "flow3")
            self.assertTrue(work.exists())

            refused = engine.rollback("flow3", "zly-token-000000")
            self.assertFalse(refused["rolled_back"])
            # Workspace pozostaje nietknięty po odmowie.
            self.assertTrue(work.exists())
            self.assertEqual(
                (work / "nexus_core" / "feature.py").read_text(encoding="utf-8"),
                "VALUE = 1\n",
            )
            # Snapshot pozostaje — odmowa nie może zniszczyć stanu rollbacku.
            self.assertIsNotNone(engine.rollback_store.load_snapshot("flow3"))

    def test_rollback_restores_existing_file(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            engine = self._engine(tmp)
            files = {"backend/app.py": "NEW = 2\n"}
            token = engine.approvals.create("flow2", {"kind": "repair", "files": files})
            applied = engine.approve("flow2", token)
            self.assertNotIn("workspace", applied)
            work = _applied_root(engine, "flow2")

            self.assertEqual(
                (work / "backend" / "app.py").read_text(encoding="utf-8"),
                "NEW = 2\n",
            )
            rolled = engine.rollback("flow2", token)
            self.assertTrue(rolled["rolled_back"])
            # Główny katalog projektu pozostaje nietknięty — praca szła na kopii.
            self.assertEqual(
                (engine.workspace / "backend" / "app.py").read_text(encoding="utf-8"),
                "OLD = 1\n",
            )

    def test_rollback_unknown_change_reports_failure(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            engine = self._engine(tmp)
            result = engine.rollback("nie-istnieje", "T" * 32)
        self.assertFalse(result["rolled_back"])

    def test_feature_builder_without_model_reports_requires_model(self):
        import tempfile

        from backend.dev_api import FeatureRequest

        with tempfile.TemporaryDirectory() as tmp:
            engine = self._engine(tmp)
            request = FeatureRequest(request="Dodaj system przypomnień")
            result = asyncio.run(
                engine.build_feature(request.request)
            )
        self.assertEqual(result["status"], "requires_model")
        self.assertEqual(result["files"], [])
        self.assertFalse(result.get("approval_required", False))

    def test_plan_without_model_does_not_create_approval(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            engine = self._engine(tmp)
            result = asyncio.run(engine.analyze_and_plan("mam błąd"))
        self.assertNotEqual(result["status"], "awaiting_approval")
        self.assertFalse(result.get("approval_required", False))


if __name__ == "__main__":
    unittest.main()
