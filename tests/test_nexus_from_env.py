import json
import os
import unittest
from unittest.mock import patch

from nexus_core.engine import NexusCore


class NexusFromEnvTests(unittest.TestCase):
    def test_from_env_loads_named_api_keys(self):
        models = [
            {
                "name": "groq-oss-20b",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
            }
        ]
        env = {
            "NEXUS_FREE_MODELS": json.dumps(models),
            "GROQ_API_KEY": "test-key",
            "NEXUS_JUDGE_PROVIDER": "groq-oss-20b",
        }
        with patch.dict(os.environ, env, clear=False):
            core = NexusCore.from_env()
        self.assertEqual(core.providers[0].api_key, "test-key")
        self.assertEqual(core.judge_provider, "groq-oss-20b")
        self.assertEqual(core.soft_deadline_seconds, 12)
        self.assertEqual(core.min_answers_before_synthesis, 1)
        self.assertEqual(core.race_size, 2)
        self.assertEqual(core.extra_answer_wait_seconds, 0)
        self.assertEqual(core.hedge_delay_seconds, 1.2)
        self.assertEqual(core.cache_ttl_seconds, 90)
        self.assertEqual(core.max_tokens, 4096)

    def test_from_env_reads_soft_deadline_knobs(self):
        models = [
            {
                "name": "groq-oss-20b",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
            }
        ]
        env = {
            "NEXUS_FREE_MODELS": json.dumps(models),
            "GROQ_API_KEY": "test-key",
            "NEXUS_SOFT_DEADLINE_SECONDS": "9",
            "NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS": "3",
            "NEXUS_RACE_SIZE": "3",
            "NEXUS_EXTRA_ANSWER_WAIT_SECONDS": "1",
            "NEXUS_PROVIDER_COOLDOWN_SECONDS": "90",
            "NEXUS_HEDGE_DELAY_SECONDS": "0.8",
            "NEXUS_ANSWER_CACHE_TTL_SECONDS": "30",
            "NEXUS_MAX_TOKENS": "2048",
        }
        with patch.dict(os.environ, env, clear=False):
            core = NexusCore.from_env()
        self.assertEqual(core.soft_deadline_seconds, 9)
        self.assertEqual(core.min_answers_before_synthesis, 3)
        self.assertEqual(core.race_size, 3)
        self.assertEqual(core.extra_answer_wait_seconds, 1)
        self.assertEqual(core.cooldown_seconds, 90)
        self.assertEqual(core.hedge_delay_seconds, 0.8)
        self.assertEqual(core.cache_ttl_seconds, 30)
        self.assertEqual(core.max_tokens, 2048)

    def test_from_env_rejects_invalid_max_tokens(self):
        models = [
            {
                "name": "groq-oss-20b",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
            }
        ]
        env = {
            "NEXUS_FREE_MODELS": json.dumps(models),
            "GROQ_API_KEY": "test-key",
            "NEXUS_MAX_TOKENS": "100",
        }
        with patch.dict(os.environ, env, clear=False):
            with self.assertRaises(ValueError):
                NexusCore.from_env()

    def test_from_env_rejects_invalid_json(self):
        with patch.dict(os.environ, {"NEXUS_FREE_MODELS": "{bad"}, clear=False):
            with self.assertRaises(ValueError):
                NexusCore.from_env()

    def test_from_env_skips_bad_entries_and_keeps_valid(self):
        """Half-finished Cloudflare config must not brick working Groq models."""
        models = [
            {
                "name": "groq-oss-20b",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
                "timeout_seconds": 20,
            },
            {
                "name": "cloudflare-glm",
                "base_url": (
                    "https://api.cloudflare.com/client/v4/accounts/"
                    "YOUR_ACCOUNT_ID/ai/v1"
                ),
                "api_key_env": "CLOUDFLARE_API_TOKEN",
                "model": "@cf/zai-org/glm-4.7-flash",
                "free_tier_only": True,
                "timeout_seconds": 30,
            },
            {
                "name": "broken-timeout",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
                "timeout_seconds": 35.5,
            },
            {
                "name": "missing-key-env",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
                "timeout_seconds": 20,
            },
        ]
        env = {
            "NEXUS_FREE_MODELS": json.dumps(models),
            "GROQ_API_KEY": "test-key",
            "CLOUDFLARE_API_TOKEN": "cf-token",
            "NEXUS_JUDGE_PROVIDER": "cloudflare-glm",
        }
        with patch.dict(os.environ, env, clear=False):
            core = NexusCore.from_env()
        self.assertEqual([p.name for p in core.providers], ["groq-oss-20b"])
        # Judge pointing at a skipped provider is cleared, not fatal.
        self.assertIsNone(core.judge_provider)

    def test_from_env_skips_malformed_provider_urls_without_bricking_valid_models(self):
        malformed_urls = [
            "https://",
            "https:///v1",
            "https://:443/v1",
            "https://[",
            "https://api.groq.com:99999/openai/v1",
        ]
        models = [
            {
                "name": "broken-{}".format(index),
                "base_url": url,
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
                "timeout_seconds": 20,
            }
            for index, url in enumerate(malformed_urls)
        ]
        models.append({
            "name": "groq-valid",
            "base_url": "https://api.groq.com/openai/v1",
            "api_key_env": "GROQ_API_KEY",
            "model": "openai/gpt-oss-20b",
            "free_tier_only": True,
            "timeout_seconds": 20,
        })
        with patch.dict(
            os.environ,
            {
                "NEXUS_FREE_MODELS": json.dumps(models),
                "GROQ_API_KEY": "test-key",
            },
            clear=False,
        ):
            core = NexusCore.from_env()
        self.assertEqual([provider.name for provider in core.providers], ["groq-valid"])

    def test_from_env_rejects_when_no_valid_providers_remain(self):
        models = [{
            "name": "cloudflare-glm",
            "base_url": (
                "https://api.cloudflare.com/client/v4/accounts/"
                "YOUR_ACCOUNT_ID/ai/v1"
            ),
            "api_key_env": "CLOUDFLARE_API_TOKEN",
            "model": "@cf/zai-org/glm-4.7-flash",
            "free_tier_only": True,
            "timeout_seconds": 30,
        }]
        with patch.dict(
            os.environ,
            {
                "NEXUS_FREE_MODELS": json.dumps(models),
                "CLOUDFLARE_API_TOKEN": "cf-token",
            },
            clear=False,
        ):
            with self.assertRaises(ValueError):
                NexusCore.from_env()


    def test_from_env_reports_skipped_providers_without_exposing_secrets(self):
        models = [
            {
                "name": "groq-valid",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
            },
            {
                "name": "bad-provider",
                "base_url": "http://example.invalid/v1",
                "api_key_env": "BROKEN_PROVIDER_KEY",
                "model": "not-allowed",
                "free_tier_only": True,
            },
            {
                "name": "missing-key",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "MISSING_PROVIDER_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
            },
        ]
        secret_marker = "DO_NOT_LEAK_THIS_SECRET"
        with patch.dict(
            os.environ,
            {
                "NEXUS_FREE_MODELS": json.dumps(models),
                "GROQ_API_KEY": "test-key",
                "BROKEN_PROVIDER_KEY": secret_marker,
                "MISSING_PROVIDER_KEY": "",
            },
            clear=False,
        ):
            core = NexusCore.from_env()

        self.assertEqual([provider.name for provider in core.providers], ["groq-valid"])
        self.assertEqual(len(core.config_warnings), 2)
        warning_text = json.dumps(core.config_warnings)
        self.assertIn("bad-provider", warning_text)
        self.assertIn("missing-key", warning_text)
        self.assertNotIn(secret_marker, warning_text)
        self.assertNotIn("test-key", warning_text)


if __name__ == "__main__":
    unittest.main()
