import asyncio
import io
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from nexus_core.engine import (
    NexusCore,
    NexusCoreError,
    ProviderConfig,
    _USER_AGENT,
    _clear_health_for_tests,
    _is_available,
    _mark_rate_limited,
    _open,
)


class NexusCoreTests(unittest.TestCase):
    def setUp(self):
        _clear_health_for_tests()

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

    def test_rejects_placeholder_cloudflare_account_id(self):
        bad = ProviderConfig(
            "cloudflare",
            "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1",
            "token",
            "@cf/zai-org/glm-4.7-flash",
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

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
        # hedge_delay=0 starts backups immediately so both models race.
        core = NexusCore(
            [self.provider("one"), self.provider("two")],
            hedge_delay_seconds=0,
            extra_answer_wait_seconds=0,
            min_answers_before_synthesis=2,
            cache_ttl_seconds=0,
        )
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

    def test_keeps_first_model_answer_when_synthesis_fails(self):
        core = NexusCore(
            [self.provider("one"), self.provider("two")],
            hedge_delay_seconds=0,
            min_answers_before_synthesis=2,
            cache_ttl_seconds=0,
        )

        def fake_chat(provider, messages, max_tokens):
            if "modułem syntezy" in messages[0]["content"].lower():
                raise NexusCoreError("judge rate limited")
            return "Odpowiedź " + provider.name

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Pytanie testowe"))
        self.assertEqual(result["answer"], "Odpowiedź one")
        self.assertIsNone(result["synthesis_model"])
        self.assertEqual(result["errors"][-1]["model"], "nexus-synthesis")
        self.assertEqual(result["errors"][-1]["fallback_model"], "one")

    def test_hedge_skips_backup_when_primary_is_fast(self):
        import time as time_mod

        core = NexusCore(
            [self.provider("fast"), self.provider("slow")],
            hedge_delay_seconds=1.5,
            soft_deadline_seconds=5,
            extra_answer_wait_seconds=0,
            race_size=2,
            cache_ttl_seconds=0,
        )
        called = []

        def fake_chat(provider, messages, max_tokens):
            called.append(provider.name)
            if provider.name == "slow":
                time_mod.sleep(3)
                return "Za późno"
            return "Szybka odpowiedź"

        core._chat_completion = fake_chat
        started = time_mod.monotonic()
        result = asyncio.run(core.answer("Pytanie testowe"))
        elapsed = time_mod.monotonic() - started
        self.assertEqual(result["answer"], "Szybka odpowiedź")
        self.assertEqual(result["models_used"], ["fast"])
        self.assertEqual(result["mode"], "hedged_fast")
        self.assertEqual(called, ["fast"])
        self.assertGreaterEqual(result["hedge_not_needed"], 1)
        self.assertLess(elapsed, 1.2)

    def test_single_answer_skips_judge_for_speed(self):
        core = NexusCore(
            [self.provider("only")],
            race_size=1,
            extra_answer_wait_seconds=0,
            cache_ttl_seconds=0,
        )
        calls = {"n": 0}

        def fake_chat(provider, messages, max_tokens):
            calls["n"] += 1
            if "modułem syntezy" in messages[0]["content"].lower():
                raise AssertionError("judge should be skipped")
            return "Jedyna odpowiedź"

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Pytanie"))
        self.assertEqual(result["answer"], "Jedyna odpowiedź")
        self.assertIsNone(result["synthesis_model"])
        self.assertEqual(result["mode"], "hedged_fast")
        self.assertEqual(calls["n"], 1)

    def test_answer_cache_avoids_second_provider_call(self):
        core = NexusCore(
            [self.provider("only")],
            race_size=1,
            cache_ttl_seconds=60,
        )
        calls = {"n": 0}

        def fake_chat(provider, messages, max_tokens):
            calls["n"] += 1
            return "Cacheable"

        core._chat_completion = fake_chat
        first = asyncio.run(core.answer("To samo"))
        second = asyncio.run(core.answer("To samo"))
        self.assertEqual(first["answer"], "Cacheable")
        self.assertEqual(second["mode"], "cache_hit")
        self.assertEqual(calls["n"], 1)

    def test_race_size_limits_how_many_models_are_called(self):
        providers = [self.provider("a"), self.provider("b"), self.provider("c")]
        core = NexusCore(
            providers,
            race_size=2,
            hedge_delay_seconds=0,
            extra_answer_wait_seconds=0,
            min_answers_before_synthesis=2,
            cache_ttl_seconds=0,
        )

        def fake_chat(provider, messages, max_tokens):
            if "modułem syntezy" in messages[0]["content"].lower():
                return "Synteza"
            return "Odpowiedź " + provider.name

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Pytanie"))
        self.assertLessEqual(len(set(result["raced_models"])), 2)
        self.assertEqual(len(set(result["raced_models"])), 2)
        self.assertTrue(set(result["models_used"]).issubset(set(result["raced_models"])))

    def test_rate_limit_cools_provider_and_backup_wave_runs(self):
        core = NexusCore(
            [self.provider("hot"), self.provider("backup")],
            race_size=1,
            extra_answer_wait_seconds=0,
            cooldown_seconds=30,
            cache_ttl_seconds=0,
        )
        _mark_rate_limited("hot", 30)
        self.assertFalse(_is_available("hot"))

        def fake_chat(provider, messages, max_tokens):
            if provider.name == "hot":
                raise NexusCoreError("hot returned HTTP 429")
            if "modułem syntezy" in messages[0]["content"].lower():
                raise AssertionError("single backup answer should skip judge")
            return "Z backupu"

        core._chat_completion = fake_chat
        # Force selection to try hot first via cooldown — available pool is backup only.
        result = asyncio.run(core.answer("Pytanie"))
        self.assertEqual(result["answer"], "Z backupu")
        self.assertEqual(result["models_used"], ["backup"])

    def test_http_429_marks_cooldown_without_retry(self):
        core = NexusCore([self.provider("groq")], cooldown_seconds=45)
        attempts = {"count": 0}

        def fake_open(request, timeout):
            attempts["count"] += 1
            raise urllib.error.HTTPError(
                url="https://api.groq.com/openai/v1/chat/completions",
                code=429,
                msg="Too Many Requests",
                hdrs=None,
                fp=io.BytesIO(b"rate limited"),
            )

        with patch("nexus_core.engine._open", side_effect=fake_open), \
                patch("nexus_core.engine.time.sleep") as sleep:
            with self.assertRaises(NexusCoreError) as error:
                core._chat_completion(
                    core.providers[0],
                    [{"role": "user", "content": "ping"}],
                    64,
                )
        self.assertIn("429", str(error.exception))
        self.assertEqual(attempts["count"], 1)
        sleep.assert_not_called()
        self.assertFalse(_is_available("groq"))


    def test_chat_completion_sends_non_urllib_user_agent(self):
        """Groq's Cloudflare edge rejects the default Python-urllib User-Agent."""
        core = NexusCore([self.provider("groq")])
        captured = {}

        class DummyResponse:
            def read(self, n=-1):
                return b'{"choices":[{"message":{"content":"ok"}}]}'

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_open(request, timeout):
            captured["ua"] = request.get_header("User-agent")
            return DummyResponse()

        with patch("nexus_core.engine._open", side_effect=fake_open):
            text = core._chat_completion(
                core.providers[0],
                [{"role": "user", "content": "ping"}],
                64,
            )
        self.assertEqual(text, "ok")
        self.assertEqual(captured.get("ua"), _USER_AGENT)
        self.assertFalse(captured["ua"].startswith("Python-urllib"))


    def test_accepts_all_six_verified_free_model_ids(self):
        providers = [
            ProviderConfig(
                "groq-oss-120b", "https://api.groq.com/openai/v1", "k",
                "openai/gpt-oss-120b",
            ),
            ProviderConfig(
                "groq-oss-20b", "https://api.groq.com/openai/v1", "k",
                "openai/gpt-oss-20b",
            ),
            ProviderConfig(
                "groq-qwen", "https://api.groq.com/openai/v1", "k",
                "qwen/qwen3.8-27b",
            ),
            ProviderConfig(
                "cloudflare-glm",
                "https://api.cloudflare.com/client/v4/accounts/abc123/ai/v1",
                "k", "@cf/zai-org/glm-4.7-flash",
            ),
            ProviderConfig(
                "cloudflare-gemma",
                "https://api.cloudflare.com/client/v4/accounts/abc123/ai/v1",
                "k", "@cf/google/gemma-4-26b-a4b-it",
            ),
            ProviderConfig(
                "cloudflare-mistral",
                "https://api.cloudflare.com/client/v4/accounts/abc123/ai/v1",
                "k", "@cf/mistralai/mistral-small-3.1-24b-instruct",
            ),
        ]
        core = NexusCore(providers, judge_provider="groq-oss-120b")
        self.assertEqual(len(core.providers), 6)

    def test_accepts_openrouter_free_models(self):
        providers = [
            ProviderConfig(
                "openrouter-free",
                "https://openrouter.ai/api/v1",
                "k",
                "openrouter/free",
            ),
            ProviderConfig(
                "openrouter-llama",
                "https://openrouter.ai/api/v1",
                "k",
                "meta-llama/llama-3.3-70b-instruct:free",
            ),
        ]
        core = NexusCore(providers)
        self.assertEqual(len(core.providers), 2)

    def test_precise_race_keeps_fastest_subset_deterministic(self):
        providers = [
            ProviderConfig(
                "groq-fast", "https://api.groq.com/openai/v1", "key",
                "openai/gpt-oss-20b", True, timeout_seconds=20,
            ),
            ProviderConfig(
                "groq-slow", "https://api.groq.com/openai/v1", "key",
                "qwen/qwen3.8-27b", True, timeout_seconds=25,
            ),
            ProviderConfig(
                "cloudflare", "https://api.cloudflare.com/client/v4/accounts/test/ai/v1", "key",
                "@cf/zai-org/glm-4.7-flash", True, timeout_seconds=30,
            ),
            ProviderConfig(
                "openrouter", "https://openrouter.ai/api/v1", "key",
                "openrouter/free", True, timeout_seconds=40,
            ),
        ]
        core = NexusCore(providers, race_size=2)
        first = [p.name for p in core._select_race_providers(3, rotate_backups=False)]
        second = [p.name for p in core._select_race_providers(3, rotate_backups=False)]
        self.assertEqual(first, ["groq-fast", "groq-slow", "cloudflare"])
        self.assertEqual(second, first)
        self.assertNotEqual(
            [p.name for p in core._select_race_providers(3, rotate_backups=True)],
            [p.name for p in core._select_race_providers(3, rotate_backups=True)],
        )

    def test_precise_deadline_reserves_two_provider_timeout_windows(self):
        knobs = NexusCore._quality_knobs("precise", provider_count=9)
        timeout = ProviderConfig(
            "slow", "https://api.groq.com/openai/v1", "k", "m"
        ).timeout_seconds
        self.assertEqual(knobs["min_answers"], 2)
        self.assertEqual(knobs["soft_deadline"], 80)
        self.assertGreaterEqual(knobs["soft_deadline"], timeout * 2)

    def test_precise_waits_for_required_answers_beyond_first_answer_grace(self):
        import time

        providers = [self.provider("fast"), self.provider("slow")]
        core = NexusCore(providers, race_size=2, cache_ttl_seconds=0)

        def fake_chat(provider, messages, max_tokens):
            if provider.name == "slow":
                time.sleep(0.2)
            return "Odpowiedź " + provider.name

        core._chat_completion = fake_chat
        answers, errors = core._collect_from_providers(
            providers,
            [{"role": "user", "content": "test"}],
            min_answers=2,
            extra_wait=0.05,
            hedge_delay=0,
            soft_deadline=1,
        )
        self.assertEqual({item["model"] for item in answers}, {"fast", "slow"})
        self.assertEqual(errors, [])

    def test_precise_waits_for_slow_parallel_models_after_first_answer(self):
        import time as time_mod

        providers = [
            self.provider("fast"),
            self.provider("slow-one"),
            self.provider("slow-two"),
        ]
        core = NexusCore(providers, race_size=3, cache_ttl_seconds=0)

        def fake_chat(provider, messages, max_tokens):
            delays = {"fast": 0.01, "slow-one": 0.14, "slow-two": 0.18}
            time_mod.sleep(delays[provider.name])
            return "Odpowiedź " + provider.name

        core._chat_completion = fake_chat
        started = time_mod.monotonic()
        answers, errors = core._collect_from_providers(
            providers,
            [{"role": "user", "content": "precise parallel regression"}],
            min_answers=3,
            extra_wait=0.04,
            hedge_delay=0.0,
            soft_deadline=0.8,
        )
        elapsed = time_mod.monotonic() - started
        self.assertEqual({item["model"] for item in answers}, {"fast", "slow-one", "slow-two"})
        self.assertEqual(errors, [])
        self.assertGreaterEqual(elapsed, 0.14)
        self.assertLess(elapsed, 0.8)

    def test_all_providers_in_cooldown_skips_every_provider_call(self):
        core = NexusCore(
            [self.provider("first"), self.provider("second")],
            race_size=2,
            cache_ttl_seconds=0,
        )
        _mark_rate_limited("first", 45)
        _mark_rate_limited("second", 45)
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            return "Nie powinno zostać wywołane"

        core._chat_completion = fake_chat
        with self.assertRaises(NexusCoreError) as error:
            asyncio.run(core.answer("Pytanie"))
        self.assertEqual(calls, [])
        self.assertIn("cooldown active", str(error.exception))

    def test_backup_wave_never_retries_a_provider_already_in_cooldown(self):
        core = NexusCore(
            [self.provider("primary"), self.provider("cooling-backup")],
            race_size=1,
            cache_ttl_seconds=0,
        )
        _mark_rate_limited("cooling-backup", 45)
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            _mark_rate_limited(provider.name, 45)
            raise NexusCoreError(provider.name + " returned HTTP 429")

        core._chat_completion = fake_chat
        with self.assertRaises(NexusCoreError):
            asyncio.run(core.answer("Pytanie"))
        self.assertEqual(calls, ["primary"])
        self.assertFalse(_is_available("primary"))
        self.assertFalse(_is_available("cooling-backup"))

    def test_cancelled_precise_request_does_not_launch_backup_wave(self):
        import threading
        import time as time_mod

        providers = [
            self.provider("first"),
            self.provider("second"),
            self.provider("backup"),
        ]
        core = NexusCore(
            providers,
            race_size=2,
            min_answers_before_synthesis=2,
            cache_ttl_seconds=0,
        )
        core._select_race_providers = lambda _size, **_kwargs: providers[:2]
        calls = []
        cancel_event = threading.Event()

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            if provider.name == "first":
                return "Pierwsza odpowiedź"
            if provider.name == "second":
                time_mod.sleep(0.5)
                return "Spóźniona odpowiedź"
            return "Nie powinno być wywołane"

        core._chat_completion = fake_chat
        timer = threading.Timer(0.04, cancel_event.set)
        timer.start()
        started = time_mod.monotonic()
        try:
            answers, errors, raced = core._collect_parallel_answers_sync(
                [{"role": "user", "content": "cancel quota test"}],
                race_size=2,
                min_answers=2,
                extra_wait=0.01,
                hedge_delay=0,
                soft_deadline=1,
                cancel_event=cancel_event,
            )
        finally:
            timer.cancel()
        elapsed = time_mod.monotonic() - started

        self.assertIn("first", calls)
        self.assertNotIn("backup", calls)
        self.assertEqual({item["model"] for item in answers}, {"first"})
        self.assertLess(elapsed, 0.35)

    def test_precise_partial_first_wave_uses_backup_providers(self):
        providers = [
            self.provider("first"),
            self.provider("second"),
            self.provider("backup"),
            self.provider("backup-extra"),
        ]
        core = NexusCore(
            providers,
            race_size=2,
            min_answers_before_synthesis=2,
            soft_deadline_seconds=2,
            cache_ttl_seconds=0,
        )
        core._select_race_providers = lambda _size, **_kwargs: providers[:2]
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            if provider.name == "second":
                raise NexusCoreError("second provider failed")
            return "Odpowiedź " + provider.name

        core._chat_completion = fake_chat
        answers, errors, raced = core._collect_parallel_answers_sync(
            [{"role": "user", "content": "test"}],
            race_size=2,
            min_answers=2,
            extra_wait=0,
            hedge_delay=0,
            soft_deadline=2,
        )
        self.assertIn("first", {item["model"] for item in answers})
        # Backup selection may pick either spare provider (health/shuffle order).
        backups = {"backup", "backup-extra"}
        self.assertTrue(backups & {item["model"] for item in answers})
        self.assertTrue(backups & set(calls))
        self.assertTrue(backups & set(raced))
        self.assertTrue(any(item["model"] == "second" for item in errors))

    def test_precise_quality_launches_parallel_and_synthesizes(self):
        core = NexusCore(
            [
                self.provider("one"),
                self.provider("two"),
                self.provider("three"),
                self.provider("four"),
                self.provider("five"),
            ],
            race_size=2,
            hedge_delay_seconds=5,
            extra_answer_wait_seconds=0,
            min_answers_before_synthesis=1,
            cache_ttl_seconds=0,
        )
        called = []

        def fake_chat(provider, messages, max_tokens):
            called.append(provider.name)
            if "modułem syntezy" in messages[0]["content"].lower():
                return "Synteza z kilku modeli"
            return "Odpowiedź " + provider.name

        core._chat_completion = fake_chat
        knobs = core._quality_knobs("precise", len(core.providers))
        self.assertEqual(knobs["soft_deadline"], 80)
        self.assertEqual(knobs["min_answers"], 2)
        self.assertEqual(knobs["race_size"], 3)
        result = asyncio.run(core.answer("Pytanie dokładne", quality="precise"))
        self.assertEqual(result["answer"], "Synteza z kilku modeli")
        self.assertEqual(result["mode"], "precise_synthesize")
        self.assertEqual(result["quality"], "precise")
        self.assertGreaterEqual(len(result["models_used"]), 2)
        # Parallel launch: more than one provider called (models + judge).
        self.assertGreaterEqual(len(called), 3)
        self.assertGreaterEqual(len(set(called)), 2)

    def test_precise_and_fast_use_separate_cache_keys(self):
        core = NexusCore(
            [self.provider("only")],
            race_size=1,
            cache_ttl_seconds=60,
        )
        calls = {"n": 0}

        def fake_chat(provider, messages, max_tokens):
            calls["n"] += 1
            return "Odpowiedź " + str(calls["n"])

        core._chat_completion = fake_chat
        fast = asyncio.run(core.answer("To samo", quality="fast"))
        precise = asyncio.run(core.answer("To samo", quality="precise"))
        self.assertEqual(fast["answer"], "Odpowiedź 1")
        self.assertEqual(precise["answer"], "Odpowiedź 2")
        self.assertEqual(calls["n"], 2)

    def test_synthesis_fallback_uses_judge_not_the_longest_answer(self):
        core = NexusCore(
            [self.provider("one"), self.provider("two")],
            judge_provider="two",
            hedge_delay_seconds=0,
            min_answers_before_synthesis=2,
            cache_ttl_seconds=0,
        )

        def fake_chat(provider, messages, max_tokens):
            if "modułem syntezy" in messages[0]["content"].lower():
                raise NexusCoreError("judge rate limited")
            if provider.name == "one":
                return "To jest wyraźnie dłuższa odpowiedź, która nie powinna wygrać samą długością"
            return "krótka odpowiedź sędziego"

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Pytanie testowe"))
        self.assertEqual(result["answer"], "krótka odpowiedź sędziego")
        self.assertEqual(result["errors"][-1]["fallback_model"], "two")

    def test_rejects_query_string_and_excessive_timeout(self):
        with self.assertRaises(ValueError):
            NexusCore([ProviderConfig(
                "groq", "https://api.groq.com/openai/v1?trace=1", "key",
                "openai/gpt-oss-20b",
            )])
        with self.assertRaises(ValueError):
            NexusCore([ProviderConfig(
                "groq", "https://api.groq.com/openai/v1", "key",
                "openai/gpt-oss-20b", timeout_seconds=121,
            )])

    def test_empty_question_rejected(self):
        core = NexusCore([self.provider()])
        with self.assertRaises(ValueError):
            asyncio.run(core.answer("  "))

    def test_chat_completion_retries_transient_http_without_leaking_body(self):
        core = NexusCore([self.provider("groq")])
        attempts = {"count": 0}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, limit=-1):
                return b'{"choices":[{"message":{"content":"Po ponowieniu"}}]}'

        def fake_open(request, timeout):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise urllib.error.HTTPError(
                    url="https://api.groq.com/openai/v1/chat/completions",
                    code=503,
                    msg="Service Unavailable",
                    hdrs=None,
                    fp=io.BytesIO(b"upstream busy gsk_secret_should_not_leak"),
                )
            return FakeResponse()

        with patch("nexus_core.engine._open", side_effect=fake_open), \
                patch("nexus_core.engine.time.sleep") as sleep:
            answer = core._chat_completion(
                core.providers[0],
                [{"role": "user", "content": "ping"}],
                64,
            )
        self.assertEqual(answer, "Po ponowieniu")
        self.assertEqual(attempts["count"], 2)
        sleep.assert_called_once()

    def test_http_error_text_omits_provider_body(self):
        core = NexusCore([self.provider("groq")])

        def fake_open(request, timeout):
            raise urllib.error.HTTPError(
                url="https://api.groq.com/openai/v1/chat/completions",
                code=400,
                msg="Bad Request",
                hdrs=None,
                fp=io.BytesIO(b"account gsk_secret_should_not_leak"),
            )

        with patch("nexus_core.engine._open", side_effect=fake_open):
            with self.assertRaises(NexusCoreError) as error:
                core._chat_completion(
                    core.providers[0],
                    [{"role": "user", "content": "ping"}],
                    64,
                )
        message = str(error.exception)
        self.assertIn("HTTP 400", message)
        self.assertNotIn("gsk_secret_should_not_leak", message)

    def test_system_prompt_allows_long_answers_on_request(self):
        core = NexusCore([self.provider("groq")], race_size=1, cache_ttl_seconds=0)
        seen = []

        def fake_chat(provider, messages, max_tokens):
            seen.append((messages[0]["content"], max_tokens))
            return "Długi esej."

        core._chat_completion = fake_chat
        asyncio.run(core.answer("Napisz esej na 1500 słów"))
        prompt, max_tokens = seen[0]
        self.assertIn("Nie odmawiaj z powodu długości", prompt)
        self.assertGreaterEqual(max_tokens, 4096)

    def test_connection_reset_while_reading_is_retried(self):
        import http.client
        core = NexusCore([self.provider("groq")])
        attempts = {"count": 0}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, limit=-1):
                if attempts["count"] == 1:
                    raise http.client.IncompleteRead(b"partial")
                return '{"choices":[{"message":{"content":"Zażółć gęślą jaźń"}}]}'.encode("utf-8")

        def fake_open(request, timeout):
            attempts["count"] += 1
            return FakeResponse()

        with patch("nexus_core.engine._open", side_effect=fake_open), \
                patch("nexus_core.engine.time.sleep"):
            answer = core._chat_completion(
                core.providers[0], [{"role": "user", "content": "ping"}], 64,
            )
        self.assertEqual(answer, "Zażółć gęślą jaźń")
        self.assertEqual(attempts["count"], 2)

        def reset_open(request, timeout):
            raise ConnectionResetError("reset by gsk_secret_should_not_leak")

        with patch("nexus_core.engine._open", side_effect=reset_open), \
                patch("nexus_core.engine.time.sleep"):
            with self.assertRaises(NexusCoreError) as error:
                core._chat_completion(
                    core.providers[0], [{"role": "user", "content": "ping"}], 64,
                )
        self.assertEqual(str(error.exception), "groq connection failed")

    def test_connection_error_text_omits_exception_detail(self):
        core = NexusCore([self.provider("groq")])

        def fake_open(request, timeout):
            raise urllib.error.URLError("timed out at gsk_secret_should_not_leak")

        with patch("nexus_core.engine._open", side_effect=fake_open), \
                patch("nexus_core.engine.time.sleep"):
            with self.assertRaises(NexusCoreError) as error:
                core._chat_completion(
                    core.providers[0],
                    [{"role": "user", "content": "ping"}],
                    64,
                )
        self.assertEqual(str(error.exception), "groq connection failed")
        self.assertNotIn("gsk_secret", str(error.exception))

    def test_oversized_response_is_rejected(self):
        core = NexusCore([self.provider("groq")])

        class Huge:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, limit=-1):
                return b"x" * (limit if limit and limit > 0 else 20)

        with patch("nexus_core.engine._open", return_value=Huge()):
            with self.assertRaises(NexusCoreError) as error:
                core._chat_completion(
                    core.providers[0],
                    [{"role": "user", "content": "ping"}],
                    64,
                )
        self.assertIn("oversized", str(error.exception))

    def test_redirects_are_not_followed(self):
        hits = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                hits.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/stolen")
                self.end_headers()

            def log_message(self, fmt, *args):
                return

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            host, port = server.server_address
            request = urllib.request.Request(
                "http://{}:{}/chat".format(host, port),
                data=b"{}",
                headers={"Authorization": "Bearer secret-key"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as error:
                _open(request, 5)
            self.assertEqual(error.exception.code, 302)
            self.assertEqual(hits, ["/chat"])
        finally:
            server.shutdown()
            server.server_close()


    def test_soft_deadline_returns_without_waiting_for_blocked_provider(self):
        import time as time_mod

        core = NexusCore(
            [self.provider("a-primary"), self.provider("b-backup")],
            race_size=1,
            hedge_delay_seconds=5,
            cache_ttl_seconds=0,
        )
        called = []

        def fake_chat(provider, messages, max_tokens):
            called.append(provider.name)
            time_mod.sleep(0.6)
            return "Za późno"

        core._chat_completion = fake_chat
        started = time_mod.monotonic()
        answers, errors, raced = core._collect_parallel_answers_sync(
            [{"role": "user", "content": "deadline test"}],
            race_size=1,
            soft_deadline=0.15,
            hedge_delay=5,
        )
        elapsed = time_mod.monotonic() - started

        self.assertEqual(answers, [])
        self.assertEqual(raced, ["a-primary"])
        self.assertEqual(called, ["a-primary"])
        self.assertTrue(any("soft-deadline skip" in item["error"] for item in errors))
        self.assertLess(elapsed, 0.4)

    def test_backup_wave_uses_remaining_request_deadline_budget(self):
        import time as time_mod

        core = NexusCore(
            [self.provider("a-primary"), self.provider("b-backup")],
            race_size=1,
            hedge_delay_seconds=5,
            cache_ttl_seconds=0,
        )
        called = []

        def fake_chat(provider, messages, max_tokens):
            called.append(provider.name)
            if provider.name == "a-primary":
                time_mod.sleep(0.12)
                raise NexusCoreError("primary unavailable")
            time_mod.sleep(0.6)
            return "Za późno z backupu"

        core._chat_completion = fake_chat
        started = time_mod.monotonic()
        answers, errors, raced = core._collect_parallel_answers_sync(
            [{"role": "user", "content": "shared budget test"}],
            race_size=1,
            soft_deadline=0.22,
            hedge_delay=5,
        )
        elapsed = time_mod.monotonic() - started

        self.assertEqual(answers, [])
        self.assertEqual(raced, ["a-primary", "b-backup"])
        self.assertEqual(called, ["a-primary", "b-backup"])
        self.assertTrue(any("soft-deadline skip" in item["error"] for item in errors))
        self.assertLess(elapsed, 0.42)


if __name__ == "__main__":
    unittest.main()
