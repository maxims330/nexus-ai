import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core, sanitize_provider_errors
from backend.security import _RATE_EVENTS


class FakeNexusCore:
    async def answer(self, question, *, context="", instructions="", quality="fast"):
        return {
            "answer": "Odpowiedź kontraktowa",
            "models_used": ["groq"],
            "model_answers": [{"model": "groq", "answer": "Odpowiedź kontraktowa"}],
            "synthesis_model": "groq",
            "errors": [{"model": "cloudflare", "error": "Bearer gsk_secret_value HTTP 429"}],
        }


class ApiContractTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self._env = patch.dict(
            os.environ,
            {"NEXUS_API_KEY": "", "NEXUS_RATE_LIMIT_PER_MINUTE": "30", "NEXUS_TRUST_PROXY": ""},
            clear=False,
        )
        self._env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._env.stop()
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_health_endpoint(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn(payload["status"], ("ok", "degraded"))
        self.assertEqual(payload["service"], "nexus-ai")
        self.assertIn("models_configured", payload)
        self.assertIn("models", payload)
        self.assertIn("models_count", payload)
        self.assertIn("missing_key_env_count", payload)
        self.assertNotIn("missing_key_envs", payload)
        self.assertFalse(payload["ghost_hand"])

    def test_chat_contract_matches_android_client(self):
        with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
            response = self.client.post(
                "/chat",
                json={
                    "message": "Cześć",
                    "history": [{"role": "user", "content": "Cześć"}],
                    "assistant_name": "NEXUS",
                    "personality": "Przyjazny i konkretny",
                    "custom_instructions": "",
                    "quality": "precise",
                },
            )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("reply", payload)
        self.assertEqual(payload["reply"], "Odpowiedź kontraktowa")
        self.assertTrue(payload["errors"])
        self.assertNotIn("gsk_secret_value", payload["errors"][0]["error"])

    def test_capabilities_advertise_quality_modes(self):
        payload = self.client.get("/capabilities").json()
        self.assertTrue(payload.get("multi_model_synthesis"))
        self.assertEqual(payload.get("quality_modes"), ["fast", "precise"])

    def test_chat_without_configuration_returns_503(self):
        with patch("backend.app.get_nexus_core", side_effect=ValueError("missing")):
            response = self.client.post("/chat", json={"message": "ping"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("missing", response.text)

    def test_sanitize_provider_errors_redacts_secrets_and_env_values(self):
        cleaned = sanitize_provider_errors(
            [{"model": "groq", "error": "Authorization Bearer gsk_abc12345 failed"}]
        )
        self.assertEqual(cleaned[0]["model"], "groq")
        self.assertIn("[REDACTED]", cleaned[0]["error"])
        self.assertNotIn("gsk_abc12345", cleaned[0]["error"])

        with patch.dict(os.environ, {"CLOUDFLARE_API_TOKEN": "cf-plain-secret-value"}, clear=False):
            cleaned = sanitize_provider_errors(
                [{"model": "cloudflare", "error": "token cf-plain-secret-value rejected"}]
            )
        self.assertNotIn("cf-plain-secret-value", cleaned[0]["error"])
        self.assertIn("[REDACTED]", cleaned[0]["error"])


if __name__ == "__main__":
    unittest.main()
