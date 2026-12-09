import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from nexus_ghost.patch_generator import generate_patch_for_plan, validate_unified_diff


class CoreIntegrationTests(unittest.TestCase):
    def test_async_generate_with_mocked_core_returns_valid_patch(self):
        valid_patch = """diff --git a/phone/safe_json.py b/phone/safe_json.py
--- a/phone/safe_json.py
+++ b/phone/safe_json.py
@@ -1 +1 @@
-old
+new
"""
        core = MagicMock()
        core.answer = AsyncMock(return_value={"answer": valid_patch})
        result = asyncio.new_event_loop().run_until_complete(
            generate_patch_for_plan({"message_excerpt": "napraw"}, {}, core=core)
        )
        self.assertEqual(result, valid_patch)
        ok, _ = validate_unified_diff(result)
        self.assertTrue(ok)

    def test_async_generate_rejects_nexus_ui_design_paths(self):
        ui_patch = """diff --git a/nexus_ui/foo.py b/nexus_ui/foo.py
--- a/nexus_ui/foo.py
+++ b/nexus_ui/foo.py
@@ -1 +1 @@
-old
+new
"""
        core = MagicMock()
        core.answer = AsyncMock(return_value={"answer": ui_patch})
        result = asyncio.new_event_loop().run_until_complete(
            generate_patch_for_plan({"message_excerpt": "napraw"}, {}, core=core)
        )
        self.assertIsNone(result)
        self.assertFalse(validate_unified_diff(ui_patch)[0])

    def test_async_generate_rejects_unsafe_from_core(self):
        bad_patch = """diff --git a/../secret b/../secret
--- a/../secret
+++ b/../secret
@@ -1 +1 @@
-old
+new
"""
        core = MagicMock()
        core.answer = AsyncMock(return_value={"answer": bad_patch})
        result = asyncio.new_event_loop().run_until_complete(
            generate_patch_for_plan({}, {}, core=core)
        )
        self.assertIsNone(result)

    def test_rejects_unsafe_old_file_path(self):
        bad_patch = """diff --git a/nexus_ui/safe.py b/nexus_ui/safe.py
--- a/../../outside.py
+++ b/nexus_ui/safe.py
@@ -1 +1 @@
-old
+new
"""
        self.assertFalse(validate_unified_diff(bad_patch)[0])

    def test_rejects_traversal_in_git_diff_header(self):
        bad_patch = """diff --git a/../../outside.py b/nexus_ui/safe.py
--- a/nexus_ui/safe.py
+++ b/nexus_ui/safe.py
@@ -1 +1 @@
-old
+new
"""
        self.assertFalse(validate_unified_diff(bad_patch)[0])

    def test_no_core_returns_none(self):
        result = asyncio.new_event_loop().run_until_complete(
            generate_patch_for_plan({}, {})
        )
        self.assertIsNone(result)
