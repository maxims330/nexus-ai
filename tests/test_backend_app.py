import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.security import _RATE_EVENTS


class FakeNexusCore:
    def __init__(self):
        self.call = None

    async def answer(self, question, *, context="", instructions=""):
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
        self.client = TestClient(app)

    def tearDown(self):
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


if __name__ == "__main__":
    unittest.main()
