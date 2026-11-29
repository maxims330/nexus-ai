"""HTTP contract tests for NEXUS backend — no production network, no real keys."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app


class FakeNexusCore:
    def __init__(self, provider_count: int = 1):
        self.providers = [SimpleNamespace(name="mock-{}".format(i)) for i in range(provider_count)]
        self.last_call = None

    async def answer(self, question, *, context="", instructions=""):
        self.last_call = {
            "question": question,
            "context": context,
            "instructions": instructions,
        }
        return {
            "answer": "Odpowiedź kontraktowa",
            "models_used": ["mock-0"],
            "model_answers": [{"model": "mock-0", "answer": "Odpowiedź kontraktowa"}],
            "synthesis_model": None,
            "errors": [],
        }


class ApiContractTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_legacy_fields_always_present(self):
        fake = FakeNexusCore(provider_count=2)
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        for key in ("status", "service", "engine"):
            self.assertIn(key, data)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "nexus-ai")
        self.assertEqual(data["engine"], "NEXUS CORE")

    def test_health_includes_readiness_without_secrets(self):
        fake = FakeNexusCore(provider_count=3)
        with patch("backend.app.get_nexus_core", return_value=fake):
            data = self.client.get("/health").json()
        self.assertTrue(data["core_ready"])
        self.assertTrue(data["providers_configured"])
        self.assertEqual(data["provider_count"], 3)
        blob = str(data).lower()
        for forbidden in ("bearer", "api_key", "secret", "token=", "openrouter"):
            self.assertNotIn(forbidden, blob)

    def test_health_reports_not_ready_when_core_misconfigured(self):
        with patch("backend.app.get_nexus_core", side_effect=ValueError("missing models")):
            data = self.client.get("/health").json()
        self.assertEqual(data["status"], "ok")
        self.assertFalse(data["core_ready"])
        self.assertFalse(data["providers_configured"])
        self.assertEqual(data["provider_count"], 0)

    def test_chat_returns_legacy_reply_contract(self):
        fake = FakeNexusCore()
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = self.client.post(
                "/chat",
                json={"message": "Cześć NEXUS"},
            )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["reply"], "Odpowiedź kontraktowa")
        self.assertIn("models_used", data)
        self.assertIn("model_answers", data)
        self.assertIn("errors", data)
        self.assertIn("synthesis_model", data)
        self.assertEqual(fake.last_call["question"], "Cześć NEXUS")

    def test_chat_accepts_history_memory_and_personality_fields(self):
        fake = FakeNexusCore()
        payload = {
            "message": "Co dalej?",
            "history": [
                {"role": "user", "content": "Cześć"},
                {"role": "assistant", "content": "Hej"},
            ],
            "memory": ["Preferuje krótkie odpowiedzi"],
            "assistant_name": "NEXUS",
            "personality": "Przyjazny i konkretny",
            "custom_instructions": "Bez lania wody",
        }
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = self.client.post("/chat", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reply"], "Odpowiedź kontraktowa")
        self.assertIn("user: Cześć", fake.last_call["context"])
        self.assertIn("Preferuje krótkie odpowiedzi", fake.last_call["context"])
        self.assertIn("Bez lania wody", fake.last_call["instructions"])

    def test_chat_rejects_empty_message(self):
        response = self.client.post("/chat", json={"message": "   "})
        self.assertEqual(response.status_code, 422)

    def test_chat_returns_503_when_core_not_configured(self):
        with patch("backend.app.get_nexus_core", side_effect=ValueError("not configured")):
            response = self.client.post("/chat", json={"message": "Test"})
        self.assertEqual(response.status_code, 503)

    def test_chat_returns_502_when_core_raises_nexus_error(self):
        from nexus_core.engine import NexusCoreError

        class FailingCore(FakeNexusCore):
            async def answer(self, question, *, context="", instructions=""):
                raise NexusCoreError("all models failed")

        with patch("backend.app.get_nexus_core", return_value=FailingCore()):
            response = self.client.post("/chat", json={"message": "Test"})
        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()
