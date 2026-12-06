import os
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.app import app
from backend.security import _RATE_EVENTS


class FakeNexusCore:
    def __init__(self):
        self.calls = []

    async def answer(self, question, *, context="", instructions="", quality="fast"):
        self.calls.append({
            "question": question,
            "context": context,
            "instructions": instructions,
            "quality": quality,
        })
        return {"answer": "Fakt: zgłoszono błąd inicjalizacji. Hipoteza: problem z kolejnością startu."}


class GhostDiagnosticsEndpointTests(unittest.TestCase):
    def setUp(self):
        _RATE_EVENTS.clear()
        self.env = patch.dict(
            os.environ,
            {
                "NEXUS_API_KEY": "",
                "NEXUS_RATE_LIMIT_PER_MINUTE": "30",
                "NEXUS_TRUST_PROXY": "",
            },
            clear=False,
        )
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.env.stop()
        _RATE_EVENTS.clear()

    def test_diagnostics_endpoint_fails_closed_without_server_key(self):
        response = self.client.post(
            "/ghost/diagnose",
            json={"summary": "Aplikacja wyłącza się przy starcie"},
        )
        self.assertEqual(response.status_code, 503)

    def test_diagnostics_requires_authentication(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}):
            response = self.client.post(
                "/ghost/diagnose",
                json={"summary": "Aplikacja wyłącza się przy starcie"},
            )
        self.assertEqual(response.status_code, 401)

    def test_diagnostics_redacts_input_and_output_and_never_enables_execution(self):
        secret = "sk-abcdefghijklmnop"
        with (
            patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}),
            patch("backend.app.get_nexus_core", return_value=object()),
            patch(
                "backend.app.diagnose_plan",
                new_callable=AsyncMock,
                return_value="Hipoteza: problem z inicjalizacją. " + secret,
            ) as diagnose,
        ):
            response = self.client.post(
                "/ghost/diagnose",
                headers={"X-Nexus-Api-Key": "server-secret-value"},
                json={
                    "summary": "Crash podczas startu. api_key=" + secret,
                    "evidence": ["Bearer " + secret, "Log: inicjalizacja UI"],
                },
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["mode"], "diagnostics_only")
        self.assertFalse(payload["execution_enabled"])
        self.assertEqual(payload["evidence_items"], 2)
        self.assertNotIn(secret, response.text)
        self.assertNotIn(secret, str(diagnose.await_args))
        self.assertIn("[REDACTED]", str(diagnose.await_args))

    def test_endpoint_calls_real_diagnosis_adapter_with_sanitized_evidence(self):
        core = FakeNexusCore()
        secret = "sk-abcdefghijklmnop"
        with (
            patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}),
            patch("backend.app.get_nexus_core", return_value=core),
        ):
            response = self.client.post(
                "/ghost/diagnose",
                headers={"X-Nexus-Api-Key": "server-secret-value"},
                json={
                    "summary": "Crash podczas startu api_key=" + secret,
                    "evidence": ["Traceback: inicjalizacja"],
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Fakt:", response.json()["diagnosis"])
        self.assertEqual(len(core.calls), 1)
        self.assertEqual(core.calls[0]["quality"], "precise")
        self.assertNotIn(secret, core.calls[0]["context"])
        self.assertIn("[REDACTED]", core.calls[0]["context"])
        self.assertFalse(response.json()["execution_enabled"])

    def test_diagnostics_rejects_more_than_eight_evidence_items(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}):
            response = self.client.post(
                "/ghost/diagnose",
                headers={"X-Nexus-Api-Key": "server-secret-value"},
                json={
                    "summary": "Crash",
                    "evidence": ["log"] * 9,
                },
            )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "Nieprawidłowe dane żądania.")

    def test_diagnostics_rejects_oversized_evidence_entry(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}):
            response = self.client.post(
                "/ghost/diagnose",
                headers={"X-Nexus-Api-Key": "server-secret-value"},
                json={
                    "summary": "Crash",
                    "evidence": ["x" * 4001],
                },
            )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "Nieprawidłowe dane żądania.")

    def test_diagnostics_uses_shared_rate_limit(self):
        with patch.dict(
            os.environ,
            {
                "NEXUS_API_KEY": "server-secret-value",
                "NEXUS_RATE_LIMIT_PER_MINUTE": "1",
            },
        ):
            headers = {"X-Nexus-Api-Key": "server-secret-value"}
            with patch("backend.app.get_nexus_core", return_value=object()), patch(
                "backend.app.diagnose_plan",
                new_callable=AsyncMock,
                return_value="Raport testowy",
            ):
                payload = {"summary": "Crash przy starcie"}
                first = self.client.post("/ghost/diagnose", headers=headers, json=payload)
                second = self.client.post("/ghost/diagnose", headers=headers, json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)


if __name__ == "__main__":
    unittest.main()
