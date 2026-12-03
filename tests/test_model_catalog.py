import unittest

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
    def test_empty_configured(self):
        annotated = annotate_availability(get_catalog(), [])
        self.assertTrue(all(not x["available"] for x in annotated))
