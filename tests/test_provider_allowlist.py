import unittest

from nexus_core.engine import ProviderConfig


class ProviderAllowlistTests(unittest.TestCase):
    def test_openrouter_free_provider_is_allowed(self):
        ProviderConfig(
            name="openrouter",
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key",
            model="openrouter/free",
        ).validate()

    def test_groq_free_provider_is_allowed(self):
        ProviderConfig(
            name="groq",
            base_url="https://api.groq.com/openai/v1",
            api_key="test-key",
            model="openai/gpt-oss-120b",
        ).validate()

    def test_cloudflare_free_provider_is_allowed(self):
        ProviderConfig(
            name="cloudflare",
            base_url="https://api.cloudflare.com/client/v4/accounts/0123456789abcdef0123456789abcdef/ai/v1",
            api_key="test-key",
            model="@cf/openai/gpt-oss-120b",
        ).validate()

    def test_unknown_host_is_rejected(self):
        provider = ProviderConfig(
            name="unknown",
            base_url="https://example.com/v1",
            api_key="test-key",
            model="some-model",
        )
        with self.assertRaisesRegex(ValueError, "allowlist"):
            provider.validate()


if __name__ == "__main__":
    unittest.main()
