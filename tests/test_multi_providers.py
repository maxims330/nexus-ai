import asyncio
import json
import os
import unittest
from unittest.mock import patch

from nexus_core.engine import NexusCore, NexusCoreError, ProviderConfig


class MultiProviderTests(unittest.TestCase):
    def test_accepts_openai_xai_gemini_hosts(self):
        configs = [
            ProviderConfig(
                "openai",
                "https://api.openai.com/v1",
                "sk-test",
                "gpt-4o-mini",
                free_tier_only=False,
            ),
            ProviderConfig(
                "grok",
                "https://api.x.ai/v1",
                "xai-test",
                "grok-2-latest",
                free_tier_only=False,
            ),
            ProviderConfig(
                "gemini",
                "https://generativelanguage.googleapis.com/v1beta/openai",
                "google-test",
                "gemini-2.0-flash",
                free_tier_only=False,
                supports_vision=True,
            ),
        ]
        core = NexusCore(configs)
        self.assertEqual(len(core.providers), 3)
        listed = core.list_models()
        self.assertEqual({m["id"] for m in listed}, {"openai", "grok", "gemini"})
        self.assertTrue(next(m for m in listed if m["id"] == "gemini")["supports_vision"])

    def test_from_env_skips_missing_keys_keeps_configured(self):
        models = [
            {
                "name": "openrouter-free",
                "base_url": "https://openrouter.ai/api/v1",
                "api_key_env": "OPENROUTER_API_KEY",
                "model": "openrouter/free",
                "free_tier_only": True,
            },
            {
                "name": "openai",
                "base_url": "https://api.openai.com/v1",
                "api_key_env": "OPENAI_API_KEY",
                "model": "gpt-4o-mini",
                "free_tier_only": False,
            },
        ]
        env = {
            "NEXUS_MODELS": json.dumps(models),
            "OPENROUTER_API_KEY": "or-test-key",
            # OPENAI_API_KEY intentionally absent
        }
        with patch.dict(os.environ, env, clear=False):
            # remove openai key if present
            os.environ.pop("OPENAI_API_KEY", None)
            core = NexusCore.from_env()
        self.assertEqual([p.name for p in core.providers], ["openrouter-free"])
        self.assertEqual(len(core.skipped), 1)
        self.assertEqual(core.skipped[0]["reason"], "missing_api_key")
        self.assertEqual(core.skipped[0]["api_key_env"], "OPENAI_API_KEY")
        self.assertNotIn("or-test-key", json.dumps(core.skipped))

    def test_from_env_raises_when_all_keys_missing(self):
        models = [
            {
                "name": "openai",
                "base_url": "https://api.openai.com/v1",
                "api_key_env": "OPENAI_API_KEY_ABSENT_XYZ",
                "model": "gpt-4o-mini",
                "free_tier_only": False,
            }
        ]
        with patch.dict(
            os.environ,
            {"NEXUS_MODELS": json.dumps(models)},
            clear=False,
        ):
            os.environ.pop("OPENAI_API_KEY_ABSENT_XYZ", None)
            with self.assertRaises(ValueError):
                NexusCore.from_env()

    def test_unknown_preferred_model_raises(self):
        core = NexusCore(
            [
                ProviderConfig(
                    "only",
                    "https://api.groq.com/openai/v1",
                    "key",
                    "openai/gpt-oss-20b",
                    free_tier_only=True,
                )
            ]
        )

        async def run():
            with self.assertRaises(NexusCoreError):
                await core.answer("hej", preferred_model="does-not-exist")

        asyncio.run(run())

    def test_one_provider_failure_other_succeeds_on_deep_query(self):
        core = NexusCore(
            [
                ProviderConfig(
                    "one",
                    "https://api.groq.com/openai/v1",
                    "key",
                    "openai/gpt-oss-20b",
                ),
                ProviderConfig(
                    "two",
                    "https://api.groq.com/openai/v1",
                    "key",
                    "openai/gpt-oss-20b",
                ),
            ]
        )

        def fake_chat(provider, messages, max_tokens):
            system = messages[0]["content"].lower()
            if "połączyć odpowiedzi kilku modeli" in system:
                return "Synteza OK"
            if provider.name == "one":
                raise NexusCoreError("one down")
            return "Odpowiedź two"

        core._chat_completion = fake_chat
        result = asyncio.run(
            core.answer("Porównaj szczegółowo zalety i wady dwóch rozwiązań.")
        )
        self.assertEqual(result["answer"], "Odpowiedź two")
        self.assertEqual(result["models_used"], ["two"])
        self.assertTrue(any(e["model"] == "one" for e in result["errors"]))


if __name__ == "__main__":
    unittest.main()
