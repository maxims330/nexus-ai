import unittest

from nexus_core.engine import ProviderConfig


class MultiProviderAllowlistTests(unittest.TestCase):
    def test_groq_free_model_is_allowed(self):
        ProviderConfig(
            name="groq-free",
            base_url="https://api.groq.com/openai/v1",
            api_key="test-key",
            model="openai/gpt-oss-120b",
            free_tier_only=True,
        ).validate()

    def test_cloudflare_free_model_requires_account_scoped_ai_url(self):
        ProviderConfig(
            name="cloudflare-free",
            base_url="https://api.cloudflare.com/client/v4/accounts/"
            + "0123456789abcdef0123456789abcdef/ai/v1",
            api_key="test-key",
            model="@cf/zai-org/glm-4.7-flash",
            free_tier_only=True,
        ).validate()

    def test_unknown_groq_model_is_rejected(self):
        provider = ProviderConfig(
            name="groq-unknown",
            base_url="https://api.groq.com/openai/v1",
            api_key="test-key",
            model="some/paid-model",
            free_tier_only=True,
        )
        with self.assertRaisesRegex(ValueError, "Groq model"):
            provider.validate()

    def test_cloudflare_url_without_valid_account_id_is_rejected(self):
        provider = ProviderConfig(
            name="cloudflare-invalid",
            base_url="https://api.cloudflare.com/client/v4/accounts/not-an-id/ai/v1",
            api_key="test-key",
            model="@cf/zai-org/glm-4.7-flash",
            free_tier_only=True,
        )
        with self.assertRaisesRegex(ValueError, "account ID"):
            provider.validate()

    def test_non_allowlisted_host_is_rejected(self):
        provider = ProviderConfig(
            name="unknown",
            base_url="https://example.com/v1",
            api_key="test-key",
            model="example/model",
            free_tier_only=True,
        )
        with self.assertRaisesRegex(ValueError, "allowlist"):
            provider.validate()


if __name__ == "__main__":
    unittest.main()
