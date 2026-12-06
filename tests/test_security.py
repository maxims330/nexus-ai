import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.security import _RATE_EVENTS


class FakeNexusCore:
    async def answer(self, question, *, context="", instructions=""):
        return {
            "answer": "ok",
            "models_used": ["groq"],
            "model_answers": [{"model": "groq", "answer": "ok"}],
            "synthesis_model": "groq",
            "errors": [],
        }


class SecurityTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self.client = TestClient(app)

    def tearDown(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_health_reports_auth_and_ghost_hand_honesty(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn(payload["status"], ("ok", "degraded"))
        self.assertIn("models_configured", payload)
        self.assertEqual(payload["ghost_hand_mode"], "diagnostics-only")
        self.assertIn("auth_required", payload)
        self.assertIn("trust_proxy", payload)

    def test_capabilities_marks_ghost_hand_diagnostics_only(self):
        response = self.client.get("/capabilities")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["chat"])
        self.assertEqual(payload["ghost_hand_mode"], "diagnostics-only")
        self.assertFalse(payload["grok_provider"])
        self.assertTrue(payload["streaming"])
        self.assertTrue(payload["chat_stream"])

    def test_optional_api_key_rejects_wrong_key(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "secret-key"}, clear=False):
            response = self.client.post(
                "/chat",
                json={"message": "ping"},
                headers={"X-Nexus-Api-Key": "wrong"},
            )
        self.assertEqual(response.status_code, 401)

    def test_optional_api_key_accepts_matching_header(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "secret-key"}, clear=False):
            with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
                response = self.client.post(
                    "/chat",
                    json={"message": "ping"},
                    headers={"X-Nexus-Api-Key": "secret-key"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reply"], "ok")

    def test_rate_limit_returns_429(self):
        with patch.dict(os.environ, {"NEXUS_RATE_LIMIT_PER_MINUTE": "2", "NEXUS_API_KEY": ""}, clear=False):
            with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
                first = self.client.post("/chat", json={"message": "one"})
                second = self.client.post("/chat", json={"message": "two"})
                third = self.client.post("/chat", json={"message": "three"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(third.status_code, 429)


if __name__ == "__main__":
    unittest.main()
