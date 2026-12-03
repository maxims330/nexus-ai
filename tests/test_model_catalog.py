import json
import unittest
from pathlib import Path

from nexus_core.model_catalog import get_catalog, annotate_availability


class ModelCatalogTests(unittest.TestCase):
    def test_annotate_marks_only_configured(self):
        cat = get_catalog()
        annotated = annotate_availability(cat, ["openrouter/free"])
        available = [x for x in annotated if x["available"]]
        self.assertEqual(len(available), 1)
        self.assertEqual(available[0]["model"], "openrouter/free")
        for item in annotated:
            if not item["available"]:
                self.assertEqual(item["status"], "not_configured")

    def test_catalog_only_contains_zero_price_openrouter_models(self):
        providers = {item["provider"] for item in get_catalog()}
        self.assertEqual(providers, {"openrouter"})
        self.assertNotIn("groq", providers)
        self.assertNotIn("cloudflare", providers)
        models = {item["model"] for item in get_catalog()}
        self.assertIn("openrouter/free", models)
        self.assertIn("google/gemma-4-26b-a4b-it:free", models)
        self.assertIn("google/gemma-4-31b-it:free", models)
        self.assertIn("nvidia/nemotron-3.5-super-vl:free", models)
    def test_render_config_contains_only_free_vision_models(self):
        root = Path(__file__).resolve().parents[1]
        lines = (root / "render.yaml").read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if "key: NEXUS_FREE_MODELS" in line)
        raw = lines[index + 1].split("value:", 1)[1].strip().strip("'")
        providers = json.loads(raw)
        self.assertEqual(len(providers), 4)
        self.assertTrue(all(item["free_tier_only"] for item in providers))
        self.assertTrue(all(item["supports_vision"] for item in providers))
        self.assertTrue(all(item["base_url"] == "https://openrouter.ai/api/v1" for item in providers))
        env_keys = [line for line in lines if "key: GROQ_API_KEY" in line or "key: CLOUDFLARE_API_TOKEN" in line]
        self.assertEqual(env_keys, [])
    def test_empty_configured(self):
        annotated = annotate_availability(get_catalog(), [])
        self.assertTrue(all(not x["available"] for x in annotated))
