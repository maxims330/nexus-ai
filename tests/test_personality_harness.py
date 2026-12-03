"""Structural tests for the personality evaluation harness (no live network)."""

from __future__ import annotations

import importlib.util
import json
import unittest
from unittest.mock import patch
from pathlib import Path


def _load_harness():
    path = Path(__file__).resolve().parents[1] / "scripts" / "live_personality_check.py"
    spec = importlib.util.spec_from_file_location("live_personality_check", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class PersonalityHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = _load_harness()

    def test_default_base_is_localhost(self):
        self.assertEqual(self.mod.DEFAULT_BASE, "http://127.0.0.1:8765")

    def test_blocks_render_hosts_without_allow_flag(self):
        self.assertTrue(
            self.mod._is_blocked_base("https://nexus-ai-backend-4z66.onrender.com")
        )
        self.assertFalse(self.mod._is_blocked_base("http://127.0.0.1:8765"))
        self.assertFalse(self.mod._is_blocked_base("http://localhost:8765"))

    def test_single_and_multi_scenarios_are_non_empty(self):
        self.assertGreaterEqual(len(self.mod.SINGLE_SHOT), 7)
        self.assertGreaterEqual(len(self.mod.MULTI_TURN), 5)
        areas = {c.get("area") for c in self.mod.SINGLE_SHOT + self.mod.MULTI_TURN}
        for required in (
            "naturalność",
            "kontekst",
            "rozumowanie",
            "zachowanie",
            "konsekwencja",
            "techniczne",
        ):
            self.assertIn(required, areas)

    def test_multi_turn_cases_have_at_least_two_turns(self):
        for case in self.mod.MULTI_TURN:
            self.assertGreaterEqual(len(case["turns"]), 2, case["id"])
            for turn in case["turns"]:
                self.assertTrue(turn["message"].strip())

    def test_multi_turn_history_format_matches_api_contract(self):
        """Document the payload shape multi-turn uses (role/content pairs)."""
        # Simulate accumulation logic from _run_multi without network.
        history = []
        message = "pierwsza"
        reply = "odpowiedź"
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": reply})
        history = history[-20:]
        self.assertEqual(history[0]["role"], "user")
        self.assertEqual(history[1]["role"], "assistant")
        payload = {
            "message": "druga",
            "history": list(history),
            "memory": [],
            "assistant_name": "NEXUS",
            "personality": "Przyjazny i konkretny",
            "custom_instructions": "",
        }
        self.assertIsInstance(payload["history"], list)
        self.assertEqual(len(payload["history"]), 2)
        for item in payload["history"]:
            self.assertIn(item["role"], ("user", "assistant"))
            self.assertIsInstance(item["content"], str)

    def test_post_chat_requires_and_sends_client_token(self):
        original = self.mod.CLIENT_TOKEN
        self.mod.CLIENT_TOKEN = "T" * 48
        captured = {}
        class Response:
            def read(self):
                return b"{}"
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
        def fake_urlopen(request, timeout=0):
            captured["header"] = request.get_header("X-nexus-client-token")
            return Response()
        try:
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                self.mod._post_chat({"message": "test"})
            self.assertEqual(captured["header"], "T" * 48)
        finally:
            self.mod.CLIENT_TOKEN = original

    def test_post_chat_rejects_missing_client_token(self):
        original = self.mod.CLIENT_TOKEN
        self.mod.CLIENT_TOKEN = ""
        try:
            with self.assertRaises(RuntimeError):
                self.mod._post_chat({"message": "test"})
        finally:
            self.mod.CLIENT_TOKEN = original
    def test_redact_strips_secret_shaped_keys(self):
        sample = {"reply": "ok", "api_key": "sk-secret", "nested": {"token": "abc"}}
        redacted = self.mod._redact(sample)
        self.assertEqual(redacted["api_key"], "[redacted]")
        self.assertEqual(redacted["nested"]["token"], "[redacted]")
        self.assertEqual(redacted["reply"], "ok")

    def test_rubric_mentions_manual_scoring(self):
        text = self.mod.MANUAL_RUBRIC.lower()
        self.assertIn("ręczn", text)
        self.assertIn("naturalność", text)
        self.assertIn("kontekst", text)


if __name__ == "__main__":
    unittest.main()
