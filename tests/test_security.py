import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.security import _RATE_EVENTS, _client_key, enforce_rate_limit


class FakeNexusCore:
    async def answer(self, question, *, context="", instructions="", quality="fast"):
        return {
            "answer": "ok",
            "models_used": ["groq"],
            "model_answers": [{"model": "groq", "answer": "ok"}],
            "synthesis_model": "groq",
            "errors": [],
        }


class _Request:
    def __init__(self, headers, host):
        self.headers = headers
        self.client = type("Client", (), {"host": host})()


class SecurityTests(unittest.TestCase):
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

    def test_health_reports_auth_and_ghost_hand_honesty(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn(payload["status"], ("ok", "degraded"))
        self.assertIn("models_configured", payload)
        self.assertIn("models", payload)
        self.assertIn("models_count", payload)
        self.assertIn("missing_key_env_count", payload)
        self.assertNotIn("missing_key_envs", payload)
        self.assertFalse(payload["ghost_hand"])
        self.assertIn("auth_required", payload)
        self.assertNotIn("GROQ_API_KEY", response.text)

    def test_capabilities_marks_ghost_hand_unavailable(self):
        response = self.client.get("/capabilities")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["chat"])
        self.assertFalse(payload["ghost_hand"])
        self.assertTrue(payload.get("personalization"))
        self.assertIn("free_models", payload)

    def test_public_health_and_capabilities_do_not_echo_untrusted_config_labels(self):
        import json

        hostile_names = [
            "https://api.groq.com",
            "api.groq.com",
            "api.groq.com:443",
            "api.groq.com/v1",
            "api.groq.com:443/v1",
            "GROQ_API_KEY",
            "sk-abcdef123456789",
            "bad\\nlabel",
        ]
        entries = [
            {
                "name": name,
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
                "timeout_seconds": 20,
            }
            for name in hostile_names
        ]
        entries.append({
            "name": "@cf/zai-org/glm-4.7-flash",
            "base_url": "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1",
            "api_key_env": "CLOUDFLARE_API_TOKEN",
            "model": "@cf/zai-org/glm-4.7-flash",
            "free_tier_only": True,
            "timeout_seconds": 20,
        })
        with patch.dict(
            os.environ,
            {
                "NEXUS_FREE_MODELS": json.dumps(entries),
                "GROQ_API_KEY": "",
                "CLOUDFLARE_API_TOKEN": "",
            },
            clear=False,
        ):
            health = self.client.get("/health")
            capabilities = self.client.get("/capabilities")

        self.assertEqual(health.status_code, 200)
        self.assertEqual(capabilities.status_code, 200)
        for response in (health, capabilities):
            for forbidden in ("https://api.groq.com", "api.groq.com", "GROQ_API_KEY", "sk-abcdef123456789", "bad\\nlabel"):
                self.assertNotIn(forbidden, response.text)
        self.assertEqual(health.json()["models"][-1], "@cf/zai-org/glm-4.7-flash")
        self.assertEqual(capabilities.json()["free_models"][-1], "@cf/zai-org/glm-4.7-flash")
        self.assertEqual(health.json()["models"][0], "provider-1")

    def test_public_model_labels_reject_hosts_ports_and_ip_addresses(self):
        from backend.security import public_model_labels

        labels = public_model_labels([
            "api.groq.com",
            "api.groq.com:443",
            "192.168.1.20",
            "127.0.0.1:8000",
            "2001:db8::1",
            "openai/gpt-oss-20b",
            "@cf/zai-org/glm-4.7-flash",
        ])
        self.assertEqual(labels[:5], [
            "provider-1", "provider-2", "provider-3", "provider-4", "provider-5"
        ])
        self.assertEqual(labels[5:], [
            "openai/gpt-oss-20b", "@cf/zai-org/glm-4.7-flash"
        ])

    def test_chat_redacts_untrusted_model_labels_from_public_response(self):
        class HostileNexusCore:
            async def answer(self, question, *, context="", instructions="", quality="fast"):
                return {
                    "answer": "Odpowiedź testowa",
                    "models_used": ["https://api.groq.com", "GROQ_API_KEY"],
                    "model_answers": [
                        {"model": "https://api.groq.com", "answer": "Odpowiedź testowa"},
                        {"model": "GROQ_API_KEY", "answer": "Druga odpowiedź"},
                        {"model": " ", "answer": "Pusta etykieta"},
                    ],
                    "synthesis_model": "sk-abcdef123456789",
                    "errors": [
                        {
                            "model": "https://api.groq.com",
                            "error": "https://api.groq.com returned HTTP 429",
                            "fallback_model": "GROQ_API_KEY",
                        },
                        {
                            "model": "GROQ_API_KEY",
                            "error": "GROQ_API_KEY missing; request to https://api.groq.com failed",
                        },
                        {
                            "model": "openai/gpt-oss-20b",
                            "error": "request to https://api.groq.com failed; GROQ_API_KEY missing",
                        },
                        {"model": "", "error": "empty model should be discarded"},
                        {"model": " ", "error": "whitespace model should be discarded"},
                    ],
                }

        with patch("backend.app.get_nexus_core", return_value=HostileNexusCore()):
            response = self.client.post("/chat", json={"message": "ping"})
        self.assertEqual(response.status_code, 200)
        for forbidden in ("https://api.groq.com", "GROQ_API_KEY", "sk-abcdef123456789"):
            self.assertNotIn(forbidden, response.text)
        payload = response.json()
        self.assertEqual(len(payload["errors"]), 3)
        self.assertEqual(payload["models_used"], ["provider-1", "provider-2"])
        self.assertEqual([item["model"] for item in payload["model_answers"]], ["provider-1", "provider-2"])
        self.assertEqual(payload["synthesis_model"], "provider-1")
        self.assertEqual(payload["errors"][0]["model"], "provider-1")
        self.assertEqual(payload["errors"][0]["fallback_model"], "provider-2")
        self.assertEqual(payload["errors"][1]["model"], "provider-2")
        self.assertEqual(payload["errors"][2]["model"], "openai/gpt-oss-20b")
        self.assertNotIn("api.groq.com", payload["errors"][2]["error"])
        self.assertNotIn("GROQ_API_KEY", payload["errors"][2]["error"])

    def test_model_pool_status_lists_names_without_secrets(self):
        from backend.security import model_pool_status

        sample = (
            '[{"name":"groq-a","base_url":"https://api.groq.com/openai/v1",'
            '"api_key_env":"GROQ_API_KEY","model":"openai/gpt-oss-20b",'
            '"free_tier_only":true,"timeout_seconds":20}]'
        )
        with patch.dict(
            os.environ,
            {"NEXUS_FREE_MODELS": sample, "GROQ_API_KEY": ""},
            clear=False,
        ):
            status = model_pool_status()
        self.assertEqual(status["models"], ["groq-a"])
        self.assertEqual(status["models_count"], 1)
        self.assertEqual(status["models_with_keys"], 0)
        self.assertIn("GROQ_API_KEY", status["missing_key_envs"])
        self.assertFalse(status["models_ready"])
        self.assertNotIn("gsk_", str(status))

    def test_optional_api_key_rejects_wrong_key_and_accepts_bearer(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "secret-key"}, clear=False):
            rejected = self.client.post(
                "/chat",
                json={"message": "ping"},
                headers={"X-Nexus-Api-Key": "wrong"},
            )
            with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
                accepted = self.client.post(
                    "/chat",
                    json={"message": "ping"},
                    headers={"Authorization": "Bearer secret-key"},
                )
        self.assertEqual(rejected.status_code, 401)
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.json()["reply"], "ok")

    def test_rate_limit_counts_failed_auth_and_returns_429(self):
        with patch.dict(os.environ, {
            "NEXUS_API_KEY": "secret-key",
            "NEXUS_RATE_LIMIT_PER_MINUTE": "2",
        }, clear=False):
            first = self.client.post(
                "/chat", json={"message": "one"}, headers={"X-Nexus-Api-Key": "nope"}
            )
            second = self.client.post(
                "/chat", json={"message": "two"}, headers={"X-Nexus-Api-Key": "nope"}
            )
            third = self.client.post(
                "/chat", json={"message": "three"}, headers={"X-Nexus-Api-Key": "secret-key"}
            )
        self.assertEqual(first.status_code, 401)
        self.assertEqual(second.status_code, 401)
        self.assertEqual(third.status_code, 429)

    def test_trusted_proxy_uses_cloudflare_client_ip_not_proxy_hop(self):
        headers = {
            "cf-connecting-ip": "203.0.113.42",
            "x-forwarded-for": "198.51.100.10, 172.16.0.8",
        }
        with patch.dict(os.environ, {"NEXUS_TRUST_PROXY": "true"}, clear=False):
            trusted = _client_key(_Request(headers, "10.0.0.8"))
        with patch.dict(os.environ, {"NEXUS_TRUST_PROXY": ""}, clear=False):
            direct = _client_key(_Request(headers, "10.0.0.8"))
        self.assertEqual(trusted, "203.0.113.42")
        self.assertEqual(direct, "10.0.0.8")

    def test_trusted_proxy_ignores_spoofable_forwarded_for_without_edge_ip(self):
        headers = {"x-forwarded-for": "1.2.3.4, 8.8.8.8"}
        with patch.dict(os.environ, {"NEXUS_TRUST_PROXY": "true"}, clear=False):
            key = _client_key(_Request(headers, "10.0.0.8"))
        self.assertEqual(key, "10.0.0.8")

    def test_trusted_proxy_buckets_by_real_client_ip(self):
        with patch.dict(os.environ, {
            "NEXUS_TRUST_PROXY": "true",
            "NEXUS_RATE_LIMIT_PER_MINUTE": "1",
            "NEXUS_API_KEY": "",
        }, clear=False):
            with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
                first = self.client.post(
                    "/chat",
                    json={"message": "one"},
                    headers={
                        "CF-Connecting-IP": "1.1.1.1",
                        "X-Forwarded-For": "1.1.1.1, 9.9.9.9",
                    },
                )
                second = self.client.post(
                    "/chat",
                    json={"message": "two"},
                    headers={
                        "CF-Connecting-IP": "2.2.2.2",
                        "X-Forwarded-For": "2.2.2.2, 9.9.9.9",
                    },
                )
                third = self.client.post(
                    "/chat",
                    json={"message": "three"},
                    headers={
                        "CF-Connecting-IP": "2.2.2.2",
                        "X-Forwarded-For": "2.2.2.2, 4.4.4.4",
                    },
                )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(third.status_code, 429)

    def test_rate_limit_window_expires(self):
        request = _Request({}, "203.0.113.9")
        with patch.dict(os.environ, {"NEXUS_RATE_LIMIT_PER_MINUTE": "1", "NEXUS_TRUST_PROXY": ""}, clear=False):
            with patch("backend.security.time.monotonic", return_value=1000.0):
                enforce_rate_limit(request)
            with patch("backend.security.time.monotonic", return_value=1010.0):
                with self.assertRaises(HTTPException):
                    enforce_rate_limit(request)
            with patch("backend.security.time.monotonic", return_value=1062.0):
                enforce_rate_limit(request)


if __name__ == "__main__":
    unittest.main()
