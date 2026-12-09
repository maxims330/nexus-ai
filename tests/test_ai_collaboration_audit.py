"""Regression tests for the collaboration audit and status generator."""

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


AUDIT = _load("ai_audit_changes", "scripts/ai_audit_changes.py")
STATUS = _load("generate_ai_repo_status", "scripts/generate_ai_repo_status.py")


class AuditScanTests(unittest.TestCase):
    def test_secret_is_critical_and_blocks(self):
        secret = "sk-" + ("a" * 24)
        diff = (
            "diff --git a/backend/app.py b/backend/app.py\n"
            "+++ b/backend/app.py\n"
            "@@ -1,0 +1,1 @@\n"
            f"+API_KEY = \"{secret}\"\n"
        )
        findings = AUDIT.scan(diff)
        self.assertTrue(any(item["severity"] == "CRITICAL" for item in findings))
        self.assertEqual(AUDIT.report(findings), 1)

    def test_removed_auth_is_high(self):
        diff = """diff --git a/backend/dev_api.py b/backend/dev_api.py
+++ b/backend/dev_api.py
@@ -1,1 +0,0 @@
-Depends(enforce_api_key)
"""
        findings = AUDIT.scan(diff)
        self.assertTrue(any(item["severity"] == "HIGH" for item in findings))

    def test_medium_placeholder_does_not_fail_but_is_reported(self):
        diff = """diff --git a/backend/app.py b/backend/app.py
+++ b/backend/app.py
@@ -1,0 +1,1 @@
+def later():  # TODO implement
"""
        findings = AUDIT.scan(diff)
        self.assertTrue(any(item["issue"] == "Unfinished marker" for item in findings))
        self.assertEqual(AUDIT.report(findings), 0)

    def test_missing_diff_is_not_success(self):
        self.assertEqual(AUDIT.report([], error="git diff failed"), 3)

    def test_fake_secret_in_tests_is_not_critical(self):
        diff = """diff --git a/tests/test_x.py b/tests/test_x.py
+++ b/tests/test_x.py
@@ -1,0 +1,1 @@
+KEY = "sk-this-is-a-fake-example-value"
"""
        findings = AUDIT.scan(diff)
        self.assertFalse(any(item["severity"] == "CRITICAL" for item in findings))


class AuditGitTests(unittest.TestCase):
    def test_missing_base_ref_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.check_call(["git", "init"], cwd=repo)
            subprocess.check_call(["git", "config", "user.email", "t@example.com"], cwd=repo)
            subprocess.check_call(["git", "config", "user.name", "t"], cwd=repo)
            (repo / "README.md").write_text("hello\n", encoding="utf-8")
            subprocess.check_call(["git", "add", "README.md"], cwd=repo)
            subprocess.check_call(["git", "commit", "-m", "init"], cwd=repo)
            original = AUDIT.ROOT
            previous = os.environ.get("AI_AUDIT_BASE")
            try:
                AUDIT.ROOT = repo
                os.environ["AI_AUDIT_BASE"] = "does-not-exist"
                code = AUDIT.main()
            finally:
                AUDIT.ROOT = original
                if previous is None:
                    os.environ.pop("AI_AUDIT_BASE", None)
                else:
                    os.environ["AI_AUDIT_BASE"] = previous
        self.assertEqual(code, 3)


class StatusGeneratorTests(unittest.TestCase):
    def test_no_token_is_not_reported_as_no_pull_requests(self):
        original = STATUS.TOKEN
        try:
            STATUS.TOKEN = ""
            lines = STATUS.pull_requests()
        finally:
            STATUS.TOKEN = original
        text = "\n".join(lines)
        self.assertIn("UNKNOWN", text)
        self.assertNotIn("no open pull requests", text.lower())

    def test_api_error_is_not_a_pass(self):
        original = STATUS.gh_api
        try:
            STATUS.gh_api = lambda path: ("ERROR", None, "HTTP 500")
            text = "\n".join(STATUS.actions())
        finally:
            STATUS.gh_api = original
        self.assertIn("ERROR", text)
        self.assertNotIn("PASSED", text)


if __name__ == "__main__":
    unittest.main()
