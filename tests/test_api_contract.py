"""HTTP contract tests for NEXUS backend — no production network, no real keys.

Uses direct handlers (same style as test_backend_app) so CI does not require
httpx/TestClient packages beyond backend/requirements.txt.
"""

from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from backend.app import ChatRequest, chat, health
from nexus_core.engine import NexusCoreError


class FakeNexusCore:
    def __init__(self, provider_count: int = 1):
        self.providers = [
            SimpleNamespace(name="mock-{}".format(i)) for i in range(provider_count)
        ]
        self.last_call = None

    async def answer(
        self, question, *, context="", instructions="",
        preferred_model="auto", response_length="balanced",
        user_content_override=None, multi_brain=False,
    ):
        self.last_call = {
            "question": question,
            "context": context,
            "instructions": instructions,
            "preferred_model": preferred_model,
            "response_length": response_length,
            "user_content_override": user_content_override,
            "multi_brain": multi_brain,
        }
        return {
            "answer": "Odpowiedź kontraktowa",
            "models_used": ["mock-0"],
            "model_answers": [{"model": "mock-0", "answer": "Odpowiedź kontraktowa"}],
            "synthesis_model": None,
            "errors": [],
        }


class ApiContractTests(unittest.TestCase):
    def test_health_legacy_fields_always_present(self):
        fake = FakeNexusCore(provider_count=2)
        with patch("backend.app.get_nexus_core", return_value=fake):
            data = health()
        for key in ("status", "service", "engine"):
            self.assertIn(key, data)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["service"], "nexus-ai")
        self.assertEqual(data["engine"], "NEXUS CORE")

    def test_health_includes_readiness_without_secrets(self):
        fake = FakeNexusCore(provider_count=3)
        with patch("backend.app.get_nexus_core", return_value=fake):
            data = health()
        self.assertTrue(data["core_ready"])
        self.assertTrue(data["providers_configured"])
        self.assertEqual(data["provider_count"], 3)
        blob = str(data).lower()
        for forbidden in ("bearer", "api_key", "secret", "token=", "openrouter"):
            self.assertNotIn(forbidden, blob)

    def test_health_reports_not_ready_when_core_misconfigured(self):
        with patch("backend.app.get_nexus_core", side_effect=ValueError("missing models")):
            data = health()
        self.assertEqual(data["status"], "ok")
        self.assertFalse(data["core_ready"])
        self.assertFalse(data["providers_configured"])
        self.assertEqual(data["provider_count"], 0)

    def test_chat_returns_legacy_reply_contract(self):
        fake = FakeNexusCore()
        body = ChatRequest(message="Cześć NEXUS")
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = asyncio.run(chat(body))
        self.assertEqual(response.reply, "Odpowiedź kontraktowa")
        self.assertEqual(response.models_used, ["mock-0"])
        self.assertEqual(len(response.model_answers), 1)
        self.assertIsNone(response.synthesis_model)
        self.assertEqual(response.errors, [])
        self.assertEqual(fake.last_call["question"], "Cześć NEXUS")

    def test_chat_accepts_history_memory_and_personality_fields(self):
        fake = FakeNexusCore()
        body = ChatRequest(
            message="Co dalej?",
            history=[
                {"role": "user", "content": "Cześć"},
                {"role": "assistant", "content": "Hej"},
            ],
            memory=["Preferuje krótkie odpowiedzi"],
            assistant_name="NEXUS",
            personality="Przyjazny i konkretny",
            custom_instructions="Bez lania wody",
        )
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = asyncio.run(chat(body))
        self.assertEqual(response.reply, "Odpowiedź kontraktowa")
        self.assertIn("user: Cześć", fake.last_call["context"])
        self.assertIn("Preferuje krótkie odpowiedzi", fake.last_call["context"])
        self.assertIn("Bez lania wody", fake.last_call["instructions"])


    def test_chat_passes_multi_brain_preference_to_core(self):
        fake = FakeNexusCore()
        body = ChatRequest(message="Hej", multi_brain=True)
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = asyncio.run(chat(body))
        self.assertEqual(response.reply, "Odpowiedź kontraktowa")
        self.assertTrue(fake.last_call["multi_brain"])

    def test_chat_rejects_empty_message(self):
        with self.assertRaises(ValidationError):
            ChatRequest(message="   ")

    def test_chat_returns_503_when_core_not_configured(self):
        body = ChatRequest(message="Test")
        with patch("backend.app.get_nexus_core", side_effect=ValueError("not configured")):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(chat(body))
        self.assertEqual(error.exception.status_code, 503)

    def test_chat_returns_502_when_core_raises_nexus_error(self):
        class FailingCore(FakeNexusCore):
            async def answer(
                self, question, *, context="", instructions="",
                preferred_model="auto", response_length="balanced",
                user_content_override=None, multi_brain=False,
            ):
                raise NexusCoreError("all models failed")

        body = ChatRequest(message="Test")
        with patch("backend.app.get_nexus_core", return_value=FailingCore()):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(chat(body))
        self.assertEqual(error.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
