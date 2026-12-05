import asyncio
import unittest

from nexus_core.engine import NexusCore, NexusCoreError, ProviderConfig


class NexusCoreTests(unittest.TestCase):
    def provider(self, name="test"):
        return ProviderConfig(
            name=name,
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key",
            model="openrouter/free",
            free_tier_only=True,
        )


    def test_rejects_unlisted_groq_model_even_when_marked_free_tier(self):
        groq = ProviderConfig(
            "groq", "https://api.groq.com/openai/v1", "key",
            "model-not-on-nexus-free-allowlist", free_tier_only=True,
        )
        with self.assertRaisesRegex(ValueError, "allowlist"):
            NexusCore([groq])

    def test_rejects_unapproved_host(self):
        bad = ProviderConfig("bad", "https://example.com/v1", "key", "model")
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_paid_gemini_endpoint(self):
        gemini = ProviderConfig(
            "gemini",
            "https://generativelanguage.googleapis.com/v1beta/openai",
            "key",
            "gemini-2.0-flash",
            free_tier_only=False,
        )
        with self.assertRaises(ValueError):
            NexusCore([gemini])
    def test_rejects_insecure_http_endpoint(self):
        bad = ProviderConfig(
            "insecure", "http://openrouter.ai/api/v1", "key", "model"
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_non_free_openrouter_model(self):
        bad = ProviderConfig(
            "router", "https://openrouter.ai/api/v1", "key", "some/model"
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])



    def test_rejects_quota_based_cloudflare_free_tier(self):
        cloudflare = ProviderConfig(
            "cloudflare",
            "https://api.cloudflare.com/client/v4/accounts/0123456789abcdef0123456789abcdef/ai/v1",
            "token",
            "@cf/zai-org/glm-4.7-flash",
            free_tier_only=True,
        )
        with self.assertRaises(ValueError):
            NexusCore([cloudflare])
    def test_rejects_placeholder_cloudflare_account_id(self):
        bad = ProviderConfig(
            "cloudflare",
            "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1",
            "token",
            "@cf/zai-org/glm-4.7-flash",
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_malformed_cloudflare_account_id(self):
        bad = ProviderConfig(
            "cloudflare",
            "https://api.cloudflare.com/client/v4/accounts/account123/ai/v1",
            "token",
            "@cf/zai-org/glm-4.7-flash",
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])

    def test_rejects_cloudflare_model_outside_free_allowlist(self):
        paid = ProviderConfig(
            "cloudflare-paid",
            "https://api.cloudflare.com/client/v4/accounts/0123456789abcdef0123456789abcdef/ai/v1",
            "token",
            "@cf/moonshotai/kimi-k2.6",
        )
        with self.assertRaises(ValueError):
            NexusCore([paid])

    def test_rejects_provider_not_marked_free_on_free_host(self):
        bad = ProviderConfig(
            "openrouter", "https://openrouter.ai/api/v1", "key", "openrouter/free",
            free_tier_only=False,
        )
        with self.assertRaises(ValueError):
            NexusCore([bad])


    def test_system_prompt_is_instructions_without_duplicate_wrapper(self):
        core = NexusCore([self.provider("one")])
        captured = []

        def fake_chat(provider, messages, max_tokens):
            captured.append(messages[0]["content"])
            return "OK"

        core._chat_completion = fake_chat
        asyncio.run(core.answer(
            "Testuję twoją funkcjonalność",
            instructions="Jesteś NEXUS.\nNie wymieniasz swoich funkcji.",
        ))
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0], "Jesteś NEXUS.\nNie wymieniasz swoich funkcji.")
        self.assertNotIn("Instrukcje dotyczące stylu i roli asystenta", captured[0])

    def test_quick_social_message_uses_one_model_without_synthesis(self):
        core = NexusCore([self.provider("one"), self.provider("two")])
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            return "Cześć! Wszystko dobrze."

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Co tam?"))

        self.assertEqual(result["answer"], "Cześć! Wszystko dobrze.")
        self.assertEqual(calls, ["one"])
        self.assertEqual(result["models_used"], ["one"])
        self.assertIsNone(result["synthesis_model"])

    def test_ordinary_question_uses_one_model_without_synthesis(self):
        core = NexusCore([self.provider("one"), self.provider("two")])
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            return "Bo zwykła rozmowa nie potrzebuje panelu modeli."

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Dlaczego niebo jest niebieskie?"))

        self.assertEqual(calls, ["one"])
        self.assertEqual(result["models_used"], ["one"])
        self.assertIsNone(result["synthesis_model"])


    def test_quick_path_pairs_results_only_with_selected_providers(self):
        core = NexusCore([self.provider("alpha"), self.provider("beta"), self.provider("gamma")])
        seen = []

        def fake_chat(provider, messages, max_tokens):
            seen.append(provider.name)
            return "odpowiedź od " + provider.name

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("ok"))

        self.assertEqual(seen, ["alpha"])
        self.assertEqual(result["models_used"], ["alpha"])
        self.assertEqual(result["answer"], "odpowiedź od alpha")
        self.assertEqual(len(result["model_answers"]), 1)
        self.assertEqual(result["errors"], [])



    def test_selected_model_uses_only_that_provider(self):
        core = NexusCore([self.provider("one"), self.provider("two")])
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append((provider.name, max_tokens))
            return "Odpowiedź wybranego modelu"

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer(
            "Porównaj szczegółowo dwa rozwiązania.",
            preferred_model="two",
            response_length="detailed",
        ))

        self.assertEqual(calls, [("two", 2000)])
        self.assertEqual(result["models_used"], ["two"])
        self.assertEqual(result["answer"], "Odpowiedź wybranego modelu")
        self.assertIsNone(result["synthesis_model"])

    def test_short_response_uses_lower_token_budget(self):
        core = NexusCore([self.provider("one")])
        seen = []

        def fake_chat(provider, messages, max_tokens):
            seen.append(max_tokens)
            return "Krótko."

        core._chat_completion = fake_chat
        asyncio.run(core.answer("Wyjaśnij prosto.", response_length="short"))
        self.assertEqual(seen, [450])


    def test_quick_chat_fails_over_when_primary_provider_is_down(self):
        core = NexusCore([self.provider("primary"), self.provider("backup")])
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            if provider.name == "primary":
                raise NexusCoreError("primary unavailable")
            return "Odpowiedź zapasowego modelu"

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Hej"))

        self.assertEqual(calls, ["primary", "backup"])
        self.assertEqual(result["answer"], "Odpowiedź zapasowego modelu")
        self.assertEqual(result["models_used"], ["backup"])
        self.assertEqual(result["errors"][0]["model"], "primary")

    def test_image_request_uses_only_vision_capable_provider(self):
        primary = self.provider("text-only")
        vision = ProviderConfig(
            name="vision",
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key",
            model="google/gemma-4-26b-a4b-it:free",
            free_tier_only=True,
            supports_vision=True,
        )
        core = NexusCore([primary, vision])
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            return "Na obrazie jest kot."

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer(
            "Co jest na zdjęciu?",
            user_content_override=[{"type": "text", "text": "Opisz obraz"}],
        ))

        self.assertEqual(calls, ["vision"])
        self.assertEqual(result["models_used"], ["vision"])

    def test_image_request_rejects_selected_non_vision_model(self):
        core = NexusCore([self.provider("text-only")])
        with self.assertRaises(NexusCoreError):
            asyncio.run(core.answer(
                "Co jest na zdjęciu?",
                preferred_model="text-only",
                user_content_override=[{"type": "text", "text": "Opisz obraz"}],
            ))


    def test_multi_brain_does_not_duplicate_calls_to_same_gateway(self):
        core = NexusCore([self.provider("one"), self.provider("two")])
        calls = []

        def fake_chat(provider, messages, max_tokens):
            calls.append(provider.name)
            return "Odpowiedź " + provider.name

        core._chat_completion = fake_chat
        result = asyncio.run(core.answer("Hej", multi_brain=True))

        self.assertEqual(calls, ["one"])
        self.assertEqual(result["models_used"], ["one"])
        self.assertIsNone(result["synthesis_model"])

    def test_empty_question_rejected(self):
        core = NexusCore([self.provider()])
        with self.assertRaises(ValueError):
            asyncio.run(core.answer("  "))


if __name__ == "__main__":
    unittest.main()
