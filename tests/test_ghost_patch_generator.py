import unittest

from nexus_ghost.patch_generator import (
    diagnose_plan,
    generate_patch_for_plan,
    validate_unified_diff,
)


SAFE_DIFF = """diff --git a/nexus_ghost/example.py b/nexus_ghost/example.py
--- a/nexus_ghost/example.py
+++ b/nexus_ghost/example.py
@@ -1 +1 @@
-old
+new
"""


class FakeCore:
    def __init__(self, answer):
        self.answer_text = answer
        self.calls = []

    async def answer(self, question, *, context="", instructions="", quality="fast"):
        self.calls.append({
            "question": question,
            "context": context,
            "instructions": instructions,
            "quality": quality,
        })
        return {"answer": self.answer_text}


class PatchGeneratorTests(unittest.IsolatedAsyncioTestCase):
    async def test_patch_generation_uses_mainline_core_contract(self):
        core = FakeCore(SAFE_DIFF)
        patch = await generate_patch_for_plan(
            {"plan_id": "abc12345"}, {"logs": "traceback"}, core=core
        )
        self.assertEqual(patch, SAFE_DIFF.rstrip())
        self.assertEqual(core.calls[0]["quality"], "precise")
        self.assertIn("niezaufane dane", core.calls[0]["context"])
        self.assertIn("Nie wykonuj", core.calls[0]["instructions"])

    async def test_diagnosis_uses_mainline_core_contract(self):
        core = FakeCore("Diagnoza na podstawie logów.")
        report = await diagnose_plan({"plan_id": "abc12345"}, {"logs": "x"}, core=core)
        self.assertEqual(report, "Diagnoza na podstawie logów.")
        self.assertEqual(core.calls[0]["quality"], "precise")

    async def test_missing_core_fails_closed(self):
        self.assertIsNone(await generate_patch_for_plan({}, {}, core=None))
        self.assertIn("niedostępny", await diagnose_plan({}, {}, core=None))

    async def test_rejects_unsafe_paths(self):
        unsafe = """diff --git a/../../etc/passwd b/../../etc/passwd
--- a/../../etc/passwd
+++ b/../../etc/passwd
@@ -1 +1 @@
-old
+new
"""
        valid, reason = validate_unified_diff(unsafe)
        self.assertFalse(valid)
        self.assertIn("unsafe", reason)

    async def test_rejects_binary_nul(self):
        valid, reason = validate_unified_diff("diff --git a/backend/x.py b/backend/x.py\n\x00")
        self.assertFalse(valid)
        self.assertEqual(reason, "binary content")

    async def test_rejects_out_of_scope_and_empty_diff(self):
        outside = """diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1 @@
-old
+new
"""
        self.assertFalse(validate_unified_diff(outside)[0])
        self.assertFalse(validate_unified_diff("")[0])

    async def test_rejects_model_output_that_is_not_a_diff(self):
        core = FakeCore("Oto opis poprawki bez unified diff.")
        self.assertIsNone(await generate_patch_for_plan({}, {}, core=core))


if __name__ == "__main__":
    unittest.main()
