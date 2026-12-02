import unittest

from nexus_core.model_catalog import get_catalog, annotate_availability


class ModelCatalogTests(unittest.TestCase):
    def test_annotate_marks_only_configured(self):
        cat = get_catalog()
        annotated = annotate_availability(cat, ["openai/gpt-oss-20b"])
        available = [x for x in annotated if x["available"]]
        self.assertEqual(len(available), 1)
        self.assertEqual(available[0]["model"], "openai/gpt-oss-20b")
        for item in annotated:
            if not item["available"]:
                self.assertEqual(item["status"], "not_configured")

    def test_empty_configured(self):
        annotated = annotate_availability(get_catalog(), [])
        self.assertTrue(all(not x["available"] for x in annotated))
