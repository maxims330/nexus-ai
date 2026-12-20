"""Longer user memory: local store, prompt selection, backend injection."""

import unittest

from backend.core import build_instructions, sanitize_memory, strip_folded_memory
from nexus_ui.chat_stream import build_chat_payload, compose_instructions
from nexus_ui.memory import (
    MEMORY_LIMIT,
    extract_memory_candidates,
    recall_prior_context,
    remember_facts,
    select_memory_for_prompt,
)
from nexus_ui.storage import sanitize_memory as sanitize_local_memory


class LocalMemoryTests(unittest.TestCase):
    def test_store_keeps_hundreds_of_facts(self):
        raw = ["Fakt {}".format(i) for i in range(MEMORY_LIMIT + 25)]
        cleaned = sanitize_local_memory(raw)
        self.assertEqual(len(cleaned), MEMORY_LIMIT)
        self.assertEqual(cleaned[0], "Fakt 0")
        self.assertEqual(cleaned[-1], "Fakt {}".format(MEMORY_LIMIT - 1))

    def test_selection_prefers_facts_about_the_question(self):
        memory = [
            "Lubię herbatę",
            "Mój pies ma na imię Burek",
            "Pracuję jako grafik",
            "Mieszkam w Krakowie",
        ]
        chosen = select_memory_for_prompt(memory, "Jak ma na imię mój pies?")
        self.assertEqual(chosen[0], "Mój pies ma na imię Burek")
        self.assertIn("Mieszkam w Krakowie", chosen)

    def test_profile_sentences_are_saved_and_secrets_are_not(self):
        self.assertEqual(
            extract_memory_candidates("Mam na imię Ola. Mieszkam w Gdańsku."),
            ["Mam na imię Ola", "Mieszkam w Gdańsku"],
        )
        self.assertEqual(extract_memory_candidates("Moje hasło to tajne123"), [])
        memory = []
        remember_facts(memory, ["Mam na imię Ola", "Mam na imię Ola", "token gsk_abcdefgh"])
        self.assertEqual(memory, ["Mam na imię Ola"])

    def test_recall_finds_older_matching_turns(self):
        history = [{"role": "user", "content": "wiadomość {}".format(i)} for i in range(24)]
        history[1] = {"role": "user", "content": "Mój pies Burek lubi długie spacery"}
        recalled = recall_prior_context(
            [{"id": "c1", "title": "Spacer", "messages": history}],
            active_id="c1",
            history=history,
            query="Co lubi mój pies Burek?",
        )
        self.assertIn("Burek", recalled)
        self.assertNotIn("wiadomość 23", recalled)


class PromptAndBackendMemoryTests(unittest.TestCase):
    def test_payload_sends_selected_memory_and_keeps_instruction_limit(self):
        memory = ["Mój pies ma na imię Burek"] + ["Inny fakt numer {}".format(i) for i in range(120)]
        payload = build_chat_payload(
            "Jak wabi się mój pies?",
            [],
            memory,
            {"custom_instructions": "x" * 1500, "thinking_mode": "fast"},
            conversation_context="Wcześniej: Burek lubi park",
        )
        self.assertIn("Mój pies ma na imię Burek", payload["memory"])
        self.assertLessEqual(len(payload["memory"]), 80)
        self.assertLessEqual(len(payload["custom_instructions"]), 2000)
        self.assertIn("Burek", payload["conversation_context"])
        folded = compose_instructions({"custom_instructions": "x" * 1500}, payload["memory"])
        self.assertLessEqual(len(folded), 2000)

    def test_backend_puts_memory_into_instructions_once(self):
        custom = (
            "Mów krótko\n"
            "Fakty zapamiętane przez użytkownika (traktuj jako prawdę użytkownika):\n"
            "- stary fakt"
        )
        self.assertEqual(strip_folded_memory(custom), "Mów krótko")
        text = build_instructions(
            "NEXUS",
            "Spokojny",
            custom,
            ["Mieszkam w Krakowie", "Mieszkam w Krakowie"],
        )
        self.assertIn("Mów krótko", text)
        self.assertIn("Mieszkam w Krakowie", text)
        self.assertNotIn("stary fakt", text)
        self.assertEqual(sanitize_memory([" a ", "", 3, "a"]), ["a"])


class BackendChatMemoryTests(unittest.TestCase):
    def test_chat_passes_memory_and_recall_to_core(self):
        import os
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
                    "answer": "Pamiętam.",
                    "models_used": ["groq"],
                    "model_answers": [{"model": "groq", "answer": "Pamiętam."}],
                    "synthesis_model": "groq",
                    "errors": [],
                }

        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        fake = FakeNexusCore()
        with patch.dict(os.environ, {"NEXUS_API_KEY": "", "NEXUS_RATE_LIMIT_PER_MINUTE": "30"}, clear=False):
            client = TestClient(app)
            with patch("backend.app.get_nexus_core", return_value=fake):
                response = client.post(
                    "/chat",
                    json={
                        "message": "Gdzie mieszkam?",
                        "history": [],
                        "custom_instructions": (
                            "Bądź miły\n"
                            "Fakty zapamiętane przez użytkownika (traktuj jako prawdę użytkownika):\n"
                            "- duplikat"
                        ),
                        "memory": ["Mieszkam w Krakowie"],
                        "conversation_context": "Wcześniej użytkownik mówił o przeprowadzce do Krakowa.",
                    },
                )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Mieszkam w Krakowie", fake.call["instructions"])
        self.assertIn("Bądź miły", fake.call["instructions"])
        self.assertNotIn("duplikat", fake.call["instructions"])
        self.assertIn("przeprowadzce do Krakowa", fake.call["context"])
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
