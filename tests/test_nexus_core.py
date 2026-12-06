import asyncio
import io
import unittest
import urllib.error
from unittest.mock import patch

from nexus_core.engine import NexusCore, NexusCoreError, ProviderConfig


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

    def test_keeps_most_substantive_answer_when_synthesis_fails(self):
        # Force synthesis path even when local scores diverge.
        core = NexusCore(
            [self.provider("one"), self.provider("two")],
            skip_synthesis_when_clear=False,
        )

        def fake_chat(provider, messages, max_tokens):
            if "modułem syntezy" in messages[0]["content"].lower():
                raise NexusCoreError("judge rate limited")
            if provider.name == "one":
                return "krótko"
            return (
                "To jest wyraźnie dłuższa i bardziej kompletna odpowiedź modelu two "
                "na pytanie testowe użytkownika."
            )

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Pytanie testowe"))
        self.assertIn("dłuższa", result["answer"])
        self.assertIsNone(result["synthesis_model"])
        self.assertEqual(result["selection_method"], "score_fallback")
        self.assertEqual(result["errors"][-1]["model"], "nexus-synthesis")
        self.assertEqual(result["errors"][-1]["fallback_model"], "two")

    def test_skips_synthesis_when_local_score_has_clear_winner(self):
        core = NexusCore(
            [self.provider("one"), self.provider("two")],
            skip_synthesis_when_clear=True,
        )
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            if "modułem syntezy" in messages[0]["content"].lower():
                return "SYNTEZA"
            if provider.name == "two":
                return (
                    "NEXUS zapisuje historię rozmowy lokalnie i przekazuje ograniczony "
                    "kontekst do backendu przy każdym pytaniu użytkownika."
                )
            return "ok"

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Jak działa historia w NEXUS?"))
        self.assertEqual(result["selection_method"], "local_score")
        self.assertEqual(result["selection_model"], "two")
        self.assertNotIn("SYNTEZA", result["answer"])
        self.assertEqual(len(calls), 2)

    def test_empty_question_rejected(self):
        core = NexusCore([self.provider()])
        with self.assertRaises(ValueError):
            asyncio.run(core.answer("  "))

    def test_chat_completion_retries_transient_http_errors(self):
        core = NexusCore([self.provider("groq")])
        attempts = {"count": 0}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return (
                    b'{"choices":[{"message":{"content":"Po ponowieniu"}}]}'
                )

        def fake_urlopen(request, timeout=0):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise urllib.error.HTTPError(
                    url="https://api.groq.com/openai/v1/chat/completions",
                    code=429,
                    msg="Too Many Requests",
                    hdrs=None,
                    fp=io.BytesIO(b"rate limited"),
                )
            return FakeResponse()

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            answer = core._chat_completion(
                core.providers[0],
                [{"role": "user", "content": "ping"}],
                64,
            )
        self.assertEqual(answer, "Po ponowieniu")
        self.assertEqual(attempts["count"], 2)


if __name__ == "__main__":
    unittest.main()
