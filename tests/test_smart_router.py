"""Smart Router regression tests. Run with unittest discovery; no pytest dependency."""
import time
import unittest
from unittest.mock import patch

from nexus_core.engine import NexusCore, NexusCoreError, ProviderConfig
from nexus_core.smart_router import SmartRouter


def make_provider(name, host, model, vision=False):
    if host == "api.cloudflare.com":
        base_url = (
            "https://api.cloudflare.com/client/v4/accounts/"
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/ai/v1"
        )
    else:
        base_url = "https://" + host + "/v1"
    return ProviderConfig(
        name=name,
        base_url=base_url,
        api_key="unit-test-key",
        model=model,
        free_tier_only=True,
        supports_vision=vision,
    )


class SmartRouterTests(unittest.TestCase):
    def setUp(self):
        self.providers = [
            make_provider("or-primary", "openrouter.ai", "openrouter/free"),
            make_provider(
                "or-secondary", "openrouter.ai",
                "google/gemma-4-26b-a4b-it:free",
            ),
            make_provider("groq-backup", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        self.router = SmartRouter(self.providers)

    def test_groups_reflect_shared_provider_quotas(self):
        self.assertEqual(
            self.router.independent_groups_available(),
            {"openrouter", "groq"},
        )

    def test_selection_prefers_distinct_groups_before_same_group_models(self):
        selected = self.router.select_for_request(max_attempts=2)
        self.assertEqual(
            [self.router.health[p.name].independent_group for p in selected],
            ["openrouter", "groq"],
        )

    def test_preferred_model_stays_first_but_backup_is_independent(self):
        selected = self.router.select_for_request(
            preferred="google/gemma-4-26b-a4b-it:free",
            max_attempts=2,
        )
        self.assertEqual(selected[0].name, "or-secondary")
        self.assertEqual(selected[1].name, "groq-backup")

    def test_cooldown_and_exponential_backoff(self):
        self.router.record_result("or-primary", False, "HTTP 429", now=100.0)
        self.assertNotIn(
            "or-primary",
            [p.name for p in self.router.available_providers(now=129.0)],
        )
        self.assertIn(
            "or-primary",
            [p.name for p in self.router.available_providers(now=130.0)],
        )
        self.router.record_result("or-primary", False, "HTTP 429", now=200.0)
        self.assertNotIn(
            "or-primary",
            [p.name for p in self.router.available_providers(now=259.0)],
        )
        self.assertIn(
            "or-primary",
            [p.name for p in self.router.available_providers(now=260.0)],
        )

    def test_rate_limit_cools_every_model_in_the_shared_provider_group(self):
        self.router.record_result("or-primary", False, "HTTP 429: rate limited", now=100.0)
        available = [p.name for p in self.router.available_providers(now=100.0)]
        self.assertNotIn("or-primary", available)
        self.assertNotIn("or-secondary", available)
        self.assertIn("groq-backup", available)

    def test_router_diagnostics_redact_bearer_tokens(self):
        self.router.record_result(
            "or-primary",
            False,
            "HTTP 500: Authorization: Bearer secret-value-123456",
            now=100.0,
        )
        message = self.router.status_summary()["or-primary"]["last_error"]
        self.assertIn("[REDACTED]", message)
        self.assertNotIn("secret-value-123456", message)

    def test_server_error_does_not_cool_other_models_in_the_group(self):
        self.router.record_result("or-primary", False, "HTTP 500: upstream error", now=100.0)
        available = [p.name for p in self.router.available_providers(now=100.0)]
        self.assertNotIn("or-primary", available)
        self.assertIn("or-secondary", available)
        self.assertIn("groq-backup", available)

    def test_vision_filter_is_respected(self):
        vision_only = [
            make_provider("vision", "openrouter.ai", "openrouter/free", vision=True),
            make_provider("text", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        router = SmartRouter(vision_only)
        self.assertEqual(
            [p.name for p in router.select_for_request(require_vision=True)],
            ["vision"],
        )


class NexusCoreRouterIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_auto_fallback_uses_router_and_records_results(self):
        providers = [
            make_provider("primary", "openrouter.ai", "openrouter/free"),
            make_provider("backup", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        core = NexusCore(providers)

        def fake_completion(provider, messages, max_tokens):
            if provider.name == "primary":
                raise NexusCoreError("primary returned HTTP 429: rate limited")
            return "backup answer"

        with patch.object(NexusCore, "_chat_completion", side_effect=fake_completion):
            result = await core.answer("hello")

        self.assertEqual(result["answer"], "backup answer")
        self.assertEqual(result["models_used"], ["backup"])
        status = core.router.status_summary()
        self.assertFalse(status["primary"]["available"])
        self.assertEqual(status["primary"]["consecutive_failures"], 1)
        self.assertTrue(status["backup"]["available"])
        self.assertEqual(status["backup"]["consecutive_failures"], 0)

    async def test_all_auto_providers_fail_and_each_failure_is_recorded(self):
        providers = [
            make_provider("primary", "openrouter.ai", "openrouter/free"),
            make_provider("backup", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        core = NexusCore(providers)

        def always_fail(provider, messages, max_tokens):
            raise NexusCoreError(provider.name + " returned HTTP 500")

        with patch.object(NexusCore, "_chat_completion", side_effect=always_fail):
            with self.assertRaises(NexusCoreError):
                await core.answer("hello")

        status = core.router.status_summary()
        self.assertFalse(status["primary"]["available"])
        self.assertFalse(status["backup"]["available"])
        self.assertEqual(status["primary"]["consecutive_failures"], 1)
        self.assertEqual(status["backup"]["consecutive_failures"], 1)

    async def test_explicit_model_selection_does_not_silently_switch_provider(self):
        providers = [
            make_provider("primary", "openrouter.ai", "openrouter/free"),
            make_provider("backup", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        core = NexusCore(providers)

        def fail_primary(provider, messages, max_tokens):
            raise NexusCoreError("selected model failed")

        with patch.object(NexusCore, "_chat_completion", side_effect=fail_primary) as mocked:
            with self.assertRaises(NexusCoreError):
                await core.answer("hello", preferred_model="primary")

        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(mocked.call_args.args[0].name, "primary")


    async def test_synthesis_rate_limit_is_recorded_against_judge_provider_group(self):
        providers = [
            make_provider("or-primary", "openrouter.ai", "openrouter/free"),
            make_provider(
                "or-secondary", "openrouter.ai",
                "google/gemma-4-26b-a4b-it:free",
            ),
            make_provider("groq-backup", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        core = NexusCore(providers, judge_provider="or-primary")
        calls = {"or-primary": 0}

        def fake_completion(provider, messages, max_tokens):
            if provider.name == "or-primary":
                calls["or-primary"] += 1
                if calls["or-primary"] > 1:
                    raise NexusCoreError("or-primary returned HTTP 429: rate limited")
            return provider.name + " worker answer"

        with patch.object(NexusCore, "_chat_completion", side_effect=fake_completion):
            result = await core.answer("Przeanalizuj dokładnie ten problem.")

        self.assertIsNone(result["synthesis_model"])
        self.assertEqual(result["answer"], "or-primary worker answer")
        status = core.router.status_summary()
        self.assertFalse(status["or-primary"]["available"])
        self.assertFalse(status["or-secondary"]["available"])
        self.assertEqual(status["or-primary"]["consecutive_failures"], 1)
        self.assertEqual(status["or-secondary"]["consecutive_failures"], 1)
        self.assertTrue(status["groq-backup"]["available"])

    async def test_partial_success_redacts_provider_secrets_from_returned_errors(self):
        providers = [
            make_provider("primary", "openrouter.ai", "openrouter/free"),
            make_provider("backup", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        core = NexusCore(providers)

        def fake_completion(provider, messages, max_tokens):
            if provider.name == "primary":
                raise NexusCoreError(
                    "HTTP 500 Authorization: Bearer sk-super-secret-123456789"
                )
            return "backup answer"

        with patch.object(NexusCore, "_chat_completion", side_effect=fake_completion):
            result = await core.answer("hello")

        self.assertEqual(result["answer"], "backup answer")
        self.assertEqual(len(result["errors"]), 1)
        error = result["errors"][0]["error"]
        self.assertIn("[REDACTED]", error)
        self.assertNotIn("sk-super-secret-123456789", error)


if __name__ == "__main__":
    unittest.main()
