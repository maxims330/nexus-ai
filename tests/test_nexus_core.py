import asyncio
import json
import os
import unittest
from unittest.mock import patch

from nexus_core.engine import NexusCore, ProviderConfig


class NexusCoreTests(unittest.TestCase):
    def provider(self, name="test"):
        return ProviderConfig(
            name=name,
            base_url="https://api.groq.com/openai/v1",
            api_key="test-key",
            model="openai/gpt-oss-20b",
            free_tier_only=True,
        )

    def test_rejects_unapproved_host(self):
        bad = ProviderConfig("bad", "https://example.com/v1", "key", "model")
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_gemini_until_native_adapter_exists(self):
        bad = ProviderConfig(
            "gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
            "key", "gemini-model",
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_insecure_http_endpoint(self):
        bad = ProviderConfig(
            "insecure", "http://api.groq.com/openai/v1", "key", "model"
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_non_free_openrouter_model(self):
        bad = ProviderConfig(
            "router", "https://openrouter.ai/api/v1", "key", "some/model"
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_paid_or_unknown_groq_model(self):
        bad = ProviderConfig(
            "groq-paid", "https://api.groq.com/openai/v1", "key", "llama-3.3-70b-versatile"
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_accepts_verified_cloudflare_free_model(self):
        cloudflare = ProviderConfig(
            "cloudflare",
            "https://api.cloudflare.com/client/v4/accounts/account123/ai/v1",
            "token",
            "@cf/zai-org/glm-4.7-flash",
        )
        self.assertEqual(NexusCore([cloudflare]).providers[0].name, "cloudflare")

    def test_rejects_cloudflare_model_outside_free_allowlist(self):
        paid = ProviderConfig(
            "cloudflare-paid",
            "https://api.cloudflare.com/client/v4/accounts/account123/ai/v1",
            "token",
            "@cf/moonshotai/kimi-k2.6",
        )
        with self.assertRaises(ValueError):
            NexusCore([paid])

    def test_rejects_provider_not_marked_free(self):
        bad = ProviderConfig(
            "groq", "https://api.groq.com/openai/v1", "key", "model",
            free_tier_only=False,
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_parallel_answers_and_synthesis_preserve_context(self):
        core = NexusCore([self.provider("one"), self.provider("two")])
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append((provider.name, messages))
            if "modułem syntezy" not in messages[0]["content"].lower():
                return "Odpowiedź " + provider.name
            return "Wspólna odpowiedź"

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer(
            "Pytanie testowe",
            context="user: poprzednia wiadomość",
            instructions="Odpowiadaj krótko",
        ))
        self.assertEqual(result["answer"], "Wspólna odpowiedź")
        self.assertEqual(set(result["models_used"]), {"one", "two"})
        self.assertEqual(result["synthesis_model"], "one")
        self.assertEqual(len(calls), 3)
        self.assertIn("poprzednia wiadomość", calls[0][1][1]["content"])
        self.assertIn("Odpowiadaj krótko", calls[0][1][0]["content"])
        self.assertIn("poprzednia wiadomość", calls[-1][1][1]["content"])

    def test_openrouter_free_entry_expands_to_four_workers_and_maps_judge(self):
        config = [{
            "name": "openrouter-free",
            "base_url": "https://openrouter.ai/api/v1",
            "api_key_env": "OPENROUTER_API_KEY",
            "model": "openrouter/free",
            "free_tier_only": True,
        }]
        with patch.dict(os.environ, {
            "NEXUS_FREE_MODELS": json.dumps(config),
            "OPENROUTER_API_KEY": "or-test-key",
            "NEXUS_JUDGE_PROVIDER": "openrouter-free",
        }, clear=False):
            core = NexusCore.from_env()
        self.assertEqual(len(core.providers), 4)
        self.assertEqual(len({p.model for p in core.providers}), 4)
        self.assertTrue(all(p.model.endswith(":free") for p in core.providers))
        self.assertTrue(all(p.api_key == "or-test-key" for p in core.providers))
        self.assertEqual(core.judge_provider, "or-nemotron-3.5-super-vl")

    def test_empty_question_rejected(self):
        core = NexusCore([self.provider()])
        with self.assertRaises(ValueError):
            asyncio.run(core.answer("  "))


if __name__ == "__main__":
    unittest.main()
