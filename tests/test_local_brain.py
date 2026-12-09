"""Local Instant Brain — zero-quota answers shared by phone + backend."""
import hashlib
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.security import _RATE_EVENTS
from nexus_core.local_brain import try_local_answer

ROOT = Path(__file__).resolve().parents[1]


class FakeNexusCore:
    async def answer(self, question, *, context="", instructions="", quality="fast"):
        return {
            "answer": "SHOULD_NOT_CALL_PROVIDER",
            "models_used": ["groq"],
            "model_answers": [],
            "synthesis_model": None,
            "errors": [],
        }


class LocalBrainUnitTests(unittest.TestCase):
    def test_math_and_time_and_identity(self):
        math = try_local_answer("oblicz 2+2*3")
        self.assertIsNotNone(math)
        self.assertIn("8", math["answer"])
        self.assertEqual(math["models_used"], ["local:instant"])

        bare = try_local_answer("12/4")
        self.assertIsNotNone(bare)
        self.assertIn("3", bare["answer"])

        polish_math = try_local_answer("ile jest 7+5?")
        self.assertIsNotNone(polish_math)
        self.assertIn("12", polish_math["answer"])

        clock = try_local_answer("która godzina")
        self.assertIsNotNone(clock)
        self.assertEqual(clock["local_kind"], "time")

        identity = try_local_answer("kim jesteś", assistant_name="NEXUS")
        self.assertIsNotNone(identity)
        self.assertIn("Local Instant Brain", identity["answer"])

        quota = try_local_answer("dlaczego wolno / limity")
        self.assertIsNotNone(quota)
        self.assertIn("429", quota["answer"])

        diag = try_local_answer("nexus diag", app_version="0.4.1")
        self.assertIsNotNone(diag)
        self.assertIn("0.4.1", diag["answer"])

        unique = try_local_answer("co jest unikalne")
        self.assertIsNotNone(unique)
        self.assertIn("Paszport", unique["answer"])

        cost = try_local_answer("czy to zużywa quota")
        self.assertIsNotNone(cost)
        self.assertIn("0 quota", cost["answer"])

    def test_emoji_only_messages_are_handled_locally(self):
        from nexus_core.local_brain import _is_emoji_only

        for message in ("🙂🔥🚀", "👨‍👩‍👧‍👦", "🇵🇱", "👍🏽", "1️⃣"):
            self.assertTrue(_is_emoji_only(message), message)
            result = try_local_answer(message)
            self.assertIsNotNone(result, message)
            self.assertEqual(result["local_kind"], "emoji")
            self.assertEqual(result["models_used"], ["local:instant"])

        self.assertFalse(_is_emoji_only("123"))
        self.assertFalse(_is_emoji_only("hej 🙂"))
        self.assertIsNone(try_local_answer("hej 🙂"))

    def test_polish_day_phrases_and_names(self):
        for phrase in ("jaki dziś dzień", "jaki mamy dzień", "jaka data", "data"):
            hit = try_local_answer(phrase)
            self.assertIsNotNone(hit, phrase)
            self.assertEqual(hit["local_kind"], "date", phrase)
            self.assertNotRegex(hit["answer"], r"Sunday|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday")
            self.assertRegex(
                hit["answer"],
                r"poniedziałek|wtorek|środa|czwartek|piątek|sobota|niedziela",
            )
            self.assertRegex(
                hit["answer"],
                r"stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|października|listopada|grudnia",
            )

    def test_compound_time_and_date_question(self):
        hit = try_local_answer("która godzina i jaki dziś dzień?")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["local_kind"], "datetime")
        self.assertRegex(hit["answer"], r"Jest \d{2}:\d{2}:\d{2}")
        self.assertIn("dziś jest", hit["answer"])
        self.assertRegex(
            hit["answer"],
            r"poniedziałek|wtorek|środa|czwartek|piątek|sobota|niedziela",
        )

    def test_diag_is_whole_command_only(self):
        self.assertIsNotNone(try_local_answer("diag"))
        self.assertIsNotNone(try_local_answer("nexus diag"))
        self.assertIsNotNone(try_local_answer("diagnostyka"))
        # Substrings / normal words must fall through to providers.
        self.assertIsNone(try_local_answer("diagnoza"))
        self.assertIsNone(try_local_answer("zrób diagnozę pacjenta"))

    def test_now_pl_falls_back_without_zoneinfo(self):
        from nexus_core import local_brain as lb

        with patch.object(lb, "_ZoneInfo", None):
            now = lb._now_pl()
        self.assertIsNotNone(now.tzinfo)

    def test_polish_decimal_commas_and_percent_of_math(self):
        cases = (
            ("1,5+2,5", "4"),
            ("oblicz 1,5*2", "3"),
            ("ile to 20% z 150?", "30"),
            ("policz 12,5% z 200", "25"),
            ("calculate 20% of 150", "30"),
            ("oblicz 20 procent z 150", "30"),
        )
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                result = try_local_answer(prompt)
                self.assertIsNotNone(result)
                self.assertEqual(result["local_kind"], "math")
                self.assertIn(expected, result["answer"])
                self.assertEqual(result["models_used"], ["local:instant"])

    def test_unsafe_math_falls_through(self):
        self.assertIsNone(try_local_answer("oblicz __import__('os').system('x')"))
        self.assertIsNone(try_local_answer("oblicz True"))
        self.assertIsNone(try_local_answer("napisz wiersz o morzu"))

    def test_overflow_math_falls_through_without_exception(self):
        self.assertIsNone(try_local_answer("oblicz 1e308*1e308"))

    def test_phone_and_core_modules_stay_identical(self):
        core = (ROOT / "nexus_core" / "local_brain.py").read_bytes()
        phone = (ROOT / "phone" / "local_brain.py").read_bytes()
        self.assertEqual(hashlib.sha256(core).hexdigest(), hashlib.sha256(phone).hexdigest())


class LocalBrainApiTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self._env = patch.dict(
            os.environ,
            {"NEXUS_API_KEY": "", "NEXUS_RATE_LIMIT_PER_MINUTE": "30"},
            clear=False,
        )
        self._env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._env.stop()
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_chat_serves_local_math_without_provider(self):
        with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
            response = self.client.post("/chat", json={"message": "oblicz 7*8"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("56", payload["reply"])
        self.assertEqual(payload["models_used"], ["local:instant"])
        self.assertEqual(payload["mode"], "local_instant")
        self.assertNotIn("SHOULD_NOT_CALL_PROVIDER", payload["reply"])

    def test_chat_serves_emoji_only_without_provider(self):
        with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
            response = self.client.post("/chat", json={"message": "🙂🔥🚀"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["models_used"], ["local:instant"])
        self.assertEqual(payload["mode"], "local_instant")
        self.assertIn("same emoji", payload["reply"])
        self.assertNotIn("SHOULD_NOT_CALL_PROVIDER", payload["reply"])

    def test_health_and_capabilities_advertise_local_brain(self):
        health = self.client.get("/health").json()
        caps = self.client.get("/capabilities").json()
        self.assertTrue(health["local_instant_brain"])
        self.assertIn("providers_cooling", health)
        self.assertTrue(caps["local_instant_brain"])
        self.assertTrue(caps["provenance"])


if __name__ == "__main__":
    unittest.main()
