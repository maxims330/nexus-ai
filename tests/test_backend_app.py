import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.app import ChatRequest, chat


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
    def test_chat_passes_history_personality_and_current_question_to_core(self):
        fake = FakeNexusCore()
        body = ChatRequest(
            message="Co dalej?",
            history=[
                {"role": "user", "content": "Cześć"},
                {"role": "assistant", "content": "Hej"},
                {"role": "user", "content": "Co dalej?"},
            ],
            assistant_name="NEXUS",
            personality="Spokojny i konkretny",
            custom_instructions="Bez lania wody",
        )

        with patch("backend.app.get_nexus_core", return_value=fake):
            response = asyncio.run(chat(body))

        self.assertEqual(response.reply, "Jedna końcowa odpowiedź")
        self.assertEqual(response.models_used, ["groq", "cloudflare"])
        self.assertEqual(len(response.model_answers), 2)
        self.assertEqual(response.synthesis_model, "groq")
        self.assertEqual(fake.call["question"], "Co dalej?")
        self.assertIn("user: Cześć", fake.call["context"])
        self.assertIn("assistant: Hej", fake.call["context"])
        self.assertNotIn("Co dalej?", fake.call["context"])
        self.assertIn("Spokojny i konkretny", fake.call["instructions"])
        self.assertIn("Bez lania wody", fake.call["instructions"])

    def test_missing_free_model_configuration_returns_503(self):
        body = ChatRequest(message="Test")
        with patch("backend.app.get_nexus_core", side_effect=ValueError("not configured")):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(chat(body))
        self.assertEqual(error.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
