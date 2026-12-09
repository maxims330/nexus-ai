"""Natural, ChatGPT-like answer style: prompt rules, greeting routing, client hints."""
import asyncio
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app import app, get_nexus_core  # noqa: E402
from backend.core import STYLE_RULES, build_instructions  # noqa: E402
from backend.security import _RATE_EVENTS  # noqa: E402
from backend.tools.intent_router import try_tool_answer  # noqa: E402
from nexus_core.engine import NexusCore, ProviderConfig, _clear_health_for_tests  # noqa: E402
from nexus_core.local_brain import try_local_answer  # noqa: E402

GREETINGS = ["heh", "heh?", "cześć", "Cześć!", "hej", "siema", "dzień dobry", "Dzień dobry!"]


class PromptContentTests(unittest.TestCase):
    def setUp(self):
        self.text = build_instructions("NEXUS", "Przyjazny i konkretny", "")

    def test_natural_polish_small_talk_rules(self):
        for phrase in (
            "naturalnie i po ludzku",
            "Small talk",
            "jednym lub dwoma zdaniami",
            "Nie przedstawiaj się wykładem",
            "nie wypisuj listy swoich możliwości",
            "„heh”",
        ):
            self.assertIn(phrase, self.text, phrase)

    def test_prose_first_tables_only_on_request(self):
        self.assertIn("Najpierw zwykła proza", self.text)
        self.assertIn("Tabelę wstawiaj wyłącznie wtedy, gdy użytkownik wprost prosi", self.text)

    def test_emoji_only_if_user_uses_them(self):
        self.assertIn("Nie używaj emoji, chyba że użytkownik sam ich używa", self.text)

    def test_no_cannot_do_disclaimers(self):
        self.assertIn("nie dodawaj zastrzeżeń o tym, czego nie potrafisz", self.text)
        self.assertNotIn("Co nie mogę", self.text)

    def test_live_data_comes_from_tools(self):
        self.assertIn("pochodzą z narzędzi serwera", self.text)
        self.assertIn("nie podawaj zmyślonych aktualnych wartości", self.text)

    def test_no_phone_assistant_self_description(self):
        self.assertNotIn("asystentem telefonu", self.text)

    def test_user_preferences_still_appended_last(self):
        text = build_instructions("NEXUS", "", "Mów do mnie po imieniu")
        self.assertTrue(text.rstrip().endswith("Mów do mnie po imieniu"))
        self.assertIn(STYLE_RULES, text)

    def test_personality_core_and_long_term_memory_are_in_prompt(self):
        text = build_instructions(
            "NEXUS", "Przyjazny i konkretny", "",
            memory=["Użytkownik rozwija prywatny projekt NEXUS AI."],
        )
        self.assertIn("Personality Core NEXUS v1.0", text)
        self.assertIn("Nie moralizuj", text)
        self.assertIn("Użytkownik rozwija prywatny projekt NEXUS AI.", text)


class GreetingRoutingTests(unittest.TestCase):
    """Greetings must reach the model (with the style rules), not a local dump."""

    def test_greetings_are_not_answered_locally(self):
        for greeting in GREETINGS:
            self.assertIsNone(try_local_answer(greeting), greeting)
            self.assertIsNone(try_tool_answer(greeting), greeting)

    def test_date_and_time_questions_still_local(self):
        for question, kind in (
            ("dzień", "date"),
            ("jaki dziś dzień", "date"),
            ("jaka data", "date"),
            ("która godzina", "time"),
        ):
            result = try_local_answer(question)
            self.assertIsNotNone(result, question)
            self.assertEqual(result.get("local_kind"), kind, question)


class FakeCore:
    def __init__(self):
        self.calls = []

    async def answer(self, question, *, context="", instructions="", quality="fast"):
        self.calls.append({"question": question, "instructions": instructions, "context": context})
        return {"answer": "Cześć! Co tam?", "models_used": ["fake"], "model_answers": [], "synthesis_model": None, "errors": []}


class GreetingReachesModelWithStyleTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self._env = patch.dict(os.environ, {"NEXUS_API_KEY": ""}, clear=False)
        self._env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._env.stop()
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_greeting_is_sent_to_models_with_small_talk_rules(self):
        for greeting in ("heh", "dzień dobry"):
            fake = FakeCore()
            with patch("backend.app.get_nexus_core", return_value=fake):
                response = self.client.post("/chat", json={"message": greeting})
            self.assertEqual(response.status_code, 200, greeting)
            self.assertEqual(len(fake.calls), 1, greeting)
            self.assertEqual(fake.calls[0]["question"], greeting)
            self.assertIn("Small talk", fake.calls[0]["instructions"])
            self.assertIn("jednym lub dwoma zdaniami", fake.calls[0]["instructions"])

    def test_saved_memory_is_passed_to_the_model_prompt(self):
        fake = FakeCore()
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = self.client.post(
                "/chat",
                json={
                    "message": "heh",
                    "memory": ["Projekt NEXUS ma trwałą pamięć SQLite."],
                    "conversation_context": "Użytkownik wcześniej zdecydował o lokalnej pamięci.",
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(fake.calls), 1)
        self.assertIn("Projekt NEXUS ma trwałą pamięć SQLite.", fake.calls[0]["instructions"])
        self.assertIn("lokalnej pamięci", fake.calls[0]["context"])


class EngineSystemPromptTests(unittest.TestCase):
    def setUp(self):
        _clear_health_for_tests()

    def provider(self, name):
        return ProviderConfig(
            name=name,
            base_url="https://api.groq.com/openai/v1",
            api_key="test-key",
            model="openai/gpt-oss-20b",
            free_tier_only=True,
        )

    def test_answer_and_synthesis_prompts_carry_style(self):
        core = NexusCore(
            [self.provider("one"), self.provider("two")],
            hedge_delay_seconds=0,
            extra_answer_wait_seconds=0,
            min_answers_before_synthesis=2,
            cache_ttl_seconds=0,
        )
        systems = []

        def fake_chat(provider, messages, max_tokens):
            systems.append(messages[0]["content"])
            if "modułem syntezy" in messages[0]["content"]:
                return "Cześć! Co słychać?"
            return "Cześć!"

        core._chat_completion = fake_chat
        asyncio.run(core.answer("heh", instructions=build_instructions("NEXUS", "", "")))
        answer_prompts = [s for s in systems if "modułem syntezy" not in s]
        synth_prompts = [s for s in systems if "modułem syntezy" in s]
        self.assertTrue(answer_prompts)
        self.assertTrue(synth_prompts)
        for prompt in answer_prompts:
            self.assertIn("na powitanie lub krótką uwagę wystarczą", prompt)
            self.assertIn("Small talk", prompt)  # backend rules appended
            self.assertNotIn("niezależnym modelem analizującym", prompt)
        for prompt in synth_prompts:
            self.assertIn("nie zamieniaj prozy w tabelę", prompt)
            self.assertIn("Small talk", prompt)


class ClientHintTests(unittest.TestCase):
    def test_default_client_adds_no_length_hint(self):
        from nexus_ui.chat_stream import compose_instructions

        self.assertEqual(compose_instructions({}, []), "")
        self.assertEqual(compose_instructions({"response_length": "balanced"}, []), "")

    def test_detailed_hint_keeps_small_talk_short(self):
        from nexus_ui.chat_stream import compose_instructions

        hint = compose_instructions({"response_length": "detailed"}, [])
        self.assertIn("small talku", hint)
        self.assertNotIn("wyczerpująco", hint)


if __name__ == "__main__":
    unittest.main()
