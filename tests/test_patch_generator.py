import unittest

from nexus_ghost.patch_generator import validate_unified_diff, generate_patch_for_plan, describe_limitation


class PatchGeneratorTests(unittest.TestCase):
    def test_rejects_unsafe_path(self):
        patch = """diff --git a/../etc/passwd b/../etc/passwd
--- a/../etc/passwd
+++ b/../etc/passwd
@@ -1 +1 @@
-old
+new
"""
        ok, reason = validate_unified_diff(patch)
        self.assertFalse(ok)
        self.assertIn("unsafe", reason)

    def test_rejects_empty(self):
        ok, reason = validate_unified_diff("")
        self.assertFalse(ok)

    def test_accepts_safe_path(self):
        patch = """diff --git a/nexus_ui/foo.py b/nexus_ui/foo.py
--- a/nexus_ui/foo.py
+++ b/nexus_ui/foo.py
@@ -1 +1 @@
-old
+new
"""
        ok, reason = validate_unified_diff(patch)
        self.assertTrue(ok)

    def test_generate_without_core_returns_none(self):
        import asyncio
        result = asyncio.new_event_loop().run_until_complete(generate_patch_for_plan({}, {}))
        self.assertIsNone(result)
        self.assertIn("model", describe_limitation().lower())

    def test_note_photo_removed(self):
        src = open("nexus_ui/app.py", encoding="utf-8").read()
        self.assertNotIn("note_photo", src)
        self.assertNotIn("zdjecie.jpg", src)

    def test_feature_patch_prompt_requests_real_implementation(self):
        import asyncio

        class FakeCore:
            prompt = None

            async def answer(self, prompt, preferred_model="auto"):
                self.prompt = prompt
                return {
                    "answer": """diff --git a/nexus_ui/feature.py b/nexus_ui/feature.py
--- /dev/null
+++ b/nexus_ui/feature.py
@@ -0,0 +1 @@
+def feature():
+    return True
"""
                }

        core = FakeCore()
        result = asyncio.run(
            generate_patch_for_plan(
                {"request_type": "feature", "message_excerpt": "Dodaj funkcję eksportu"},
                {"source_context": {}},
                core=core,
            )
        )
        self.assertIsNotNone(result)
        self.assertIn("Zaimplementuj opisaną nową funkcję", core.prompt)
        self.assertIn("testy regresyjne", core.prompt)
        self.assertTrue(result.endswith("\n"))
