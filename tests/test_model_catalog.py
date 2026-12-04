import json
import unittest
from pathlib import Path

from nexus_core.model_catalog import get_catalog, annotate_availability


class ModelCatalogTests(unittest.TestCase):
    def test_annotate_marks_only_configured(self):
        cat = get_catalog()
        annotated = annotate_availability(cat, ["openrouter/free"])
        available = [item for item in annotated if item["available"]]
        self.assertEqual(len(available), 1)
        self.assertEqual(available[0]["model"], "openrouter/free")
        for item in annotated:
            if not item["available"]:
                self.assertEqual(item["status"], "not_configured")

    def test_catalog_retains_independent_free_providers(self):
        providers = {item["provider"] for item in get_catalog()}
        self.assertEqual(providers, {"groq", "cloudflare", "openrouter"})

    def test_catalog_entries_are_explicitly_free(self):
        self.assertTrue(all(item["free_confirmed"] == "yes" for item in get_catalog()))

    def test_render_config_contains_only_free_model_entries(self):
        root = Path(__file__).resolve().parents[1]
        lines = (root / "render.yaml").read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if "key: NEXUS_FREE_MODELS" in line)
        raw = lines[index + 1].split("value:", 1)[1].strip().strip("'")
        providers = json.loads(raw)
        self.assertTrue(providers)
        self.assertTrue(all(item["free_tier_only"] for item in providers))
        self.assertTrue(all(item["api_key_env"] for item in providers))
        self.assertTrue(all(item["base_url"].startswith("https://") for item in providers))

    def test_empty_configured(self):
        annotated = annotate_availability(get_catalog(), [])
        self.assertTrue(all(not item["available"] for item in annotated))


if __name__ == "__main__":
    unittest.main()
