import asyncio
import json
import os
import unittest
from unittest.mock import patch

from nexus_core.engine import NexusCore, NexusCoreError, ProviderConfig


class MultiProviderTests(unittest.TestCase):
    def test_rejects_paid_provider_hosts(self):
        configs = [
            ProviderConfig("openai", "https://api.openai.com/v1", "key", "gpt-4o-mini", free_tier_only=False),
            ProviderConfig("grok", "https://api.x.ai/v1", "key", "grok-2-latest", free_tier_only=False),
            ProviderConfig("gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "key", "gemini-2.0-flash", free_tier_only=False, supports_vision=True),
        ]
        for config in configs:
            with self.subTest(provider=config.name):
                with self.assertRaises(ValueError):
                    NexusCore([config])



    def test_accepts_only_explicitly_allowlisted_groq_free_model(self):
        provider = ProviderConfig(
            "groq-free", "https://api.groq.com/openai/v1", "test-key",
            "openai/gpt-oss-120b", free_tier_only=True,
        )
        core = NexusCore([provider])
        self.assertEqual(core.providers[0].model, "openai/gpt-oss-120b")

    def test_rejects_unlisted_groq_model_even_when_marked_free_tier(self):
        provider = ProviderConfig(
            "groq-free", "https://api.groq.com/openai/v1", "test-key",
            "model-not-on-nexus-free-allowlist", free_tier_only=True,
        )
        with self.assertRaisesRegex(ValueError, "allowlist"):
            NexusCore([provider])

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
                    "https://openrouter.ai/api/v1",
                    "key",
                    "openrouter/free",
                    free_tier_only=True,
                )
            ]
        )

        async def run():
            with self.assertRaises(NexusCoreError):
                await core.answer("hej", preferred_model="does-not-exist")

        asyncio.run(run())



if __name__ == "__main__":
    unittest.main()
