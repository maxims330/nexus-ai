import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.security import _RATE_EVENTS


class FakeNexusCore:
    async def answer(self, question, *, context="", instructions=""):
        return {
            "answer": "Streaming działa poprawnie w NEXUS.",
            "models_used": ["groq"],
            "model_answers": [{"model": "groq", "answer": "Streaming działa poprawnie w NEXUS."}],
            "synthesis_model": None,
            "selection_model": "groq",
            "selection_method": "local_score",
            "ranking": [{"model": "groq", "score": 70}],
            "errors": [],
        }


class StreamingTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self.client = TestClient(app)

    def tearDown(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_chat_stream_emits_status_delta_and_final(self):
        with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
            with self.client.stream(
                "POST",
                "/chat/stream",
                json={"message": "Cześć"},
            ) as response:
                self.assertEqual(response.status_code, 200)
                body = "".join(response.iter_text())
        self.assertIn("event: status", body)
        self.assertIn("event: delta", body)
        self.assertIn("event: final", body)
        self.assertIn("Streaming działa poprawnie w NEXUS.", body)

    def test_classic_chat_still_works(self):
        with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
            response = self.client.post("/chat", json={"message": "Cześć"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["reply"], "Streaming działa poprawnie w NEXUS.")


if __name__ == "__main__":
    unittest.main()
