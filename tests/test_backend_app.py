import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.security import _RATE_EVENTS


class FakeNexusCore:
    def __init__(self):
        self.call = None

    async def answer(self, question, *, context="", instructions="", quality="fast"):
        self.call = {
            "question": question,
            "context": context,
            "instructions": instructions,
        }
        return {
            "answer": "Jedna końcowa odpowiedź",
            "models_used": ["groq", "cloudflare"],
            "model_answers": [
                {"model": "groq", "answer": "Odpowiedź Groq"},
                {"model": "cloudflare", "answer": "Odpowiedź Cloudflare"},
            ],
            "synthesis_model": "groq",
            "errors": [],
        }


class BackendAppTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self._env = patch.dict(
            os.environ,
            {
                "NEXUS_API_KEY": "",
                "NEXUS_RATE_LIMIT_PER_MINUTE": "30",
                "NEXUS_TRUST_PROXY": "",
            },
            clear=False,
        )
        self._env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._env.stop()
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_chat_passes_history_personality_and_current_question_to_core(self):
        fake = FakeNexusCore()
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = self.client.post(
                "/chat",
                json={
                    "message": "Co dalej?",
                    "history": [
                        {"role": "user", "content": "Cześć"},
                        {"role": "assistant", "content": "Hej"},
                        {"role": "user", "content": "Co dalej?"},
                    ],
                    "assistant_name": "NEXUS",
                    "personality": "Spokojny i konkretny",
                    "custom_instructions": "Bez lania wody",
                },
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["reply"], "Jedna końcowa odpowiedź")
        self.assertEqual(payload["models_used"], ["groq", "cloudflare"])
        self.assertEqual(len(payload["model_answers"]), 2)
        self.assertEqual(payload["synthesis_model"], "groq")
        self.assertEqual(fake.call["question"], "Co dalej?")
        self.assertIn("user: Cześć", fake.call["context"])
        self.assertIn("assistant: Hej", fake.call["context"])
        self.assertNotIn("Co dalej?", fake.call["context"])
        self.assertIn("Spokojny i konkretny", fake.call["instructions"])
        self.assertIn("Bez lania wody", fake.call["instructions"])

    def test_missing_free_model_configuration_returns_503(self):
        with patch("backend.app.get_nexus_core", side_effect=ValueError("not configured")):
            response = self.client.post("/chat", json={"message": "Test"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("not configured", response.text)

    def test_unknown_quality_returns_422(self):
        fake = FakeNexusCore()
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = self.client.post(
                "/chat",
                json={"message": "Cześć", "quality": "ultra-mega-mode"},
            )
        self.assertEqual(response.status_code, 422)
        self.assertIsNone(fake.call)

    def test_quality_aliases_map_to_precise(self):
        from backend.app import normalize_chat_quality

        self.assertEqual(normalize_chat_quality("dokładny"), "precise")
        self.assertEqual(normalize_chat_quality("dokladny"), "precise")
        self.assertEqual(normalize_chat_quality("synteza"), "precise")
        self.assertEqual(normalize_chat_quality("fast"), "fast")
        with self.assertRaises(Exception) as ctx:
            normalize_chat_quality("not-a-mode")
        self.assertEqual(ctx.exception.status_code, 422)

    def test_whitespace_message_returns_400(self):
        from nexus_core.engine import NexusCore, ProviderConfig

        core = NexusCore([ProviderConfig(
            "groq",
            "https://api.groq.com/openai/v1",
            "key",
            "openai/gpt-oss-20b",
        )])
        with patch("backend.app.get_nexus_core", return_value=core):
            response = self.client.post("/chat", json={"message": "   "})
        self.assertEqual(response.status_code, 400)

    def test_validation_error_does_not_echo_the_message(self):
        marker = "TAJNA-TRESC-1234567890"
        response = self.client.post("/chat", json={"message": marker * 300})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"], "Nieprawidłowe dane żądania.")
        self.assertNotIn(marker, response.text)


if __name__ == "__main__":
    unittest.main()
