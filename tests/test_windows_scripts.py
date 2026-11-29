"""Presence, safety, and Python 3.11 guard checks for Windows helpers."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "scripts" / "windows"


class WindowsScriptsTests(unittest.TestCase):
    def _read(self, name: str) -> str:
        path = WIN / name
        self.assertTrue(path.is_file(), f"missing {path}")
        return path.read_text(encoding="utf-8")

    def test_helper_scripts_exist(self):
        for name in (
            "Resolve-NexusPython.ps1",
            "check-env.ps1",
            "start-backend.ps1",
            "run-personality-test.ps1",
        ):
            text = self._read(name)
            self.assertGreater(len(text), 100)

    def test_all_scripts_use_shared_python_resolver(self):
        resolver = self._read("Resolve-NexusPython.ps1")
        self.assertIn("Get-NexusPythonCommand", resolver)
        self.assertIn("3.11", resolver)
        for name in ("check-env.ps1", "start-backend.ps1", "run-personality-test.ps1"):
            text = self._read(name)
            self.assertIn("Resolve-NexusPython.ps1", text)
            self.assertIn("Get-NexusPythonCommand", text)

    def test_python_guard_requires_311_not_any_3x(self):
        resolver = self._read("Resolve-NexusPython.ps1")
        # Must match 3.11 specifically
        self.assertIn("Python 3.11", resolver)
        self.assertRegex(resolver, r"3\.11")
        # Must NOT use the old permissive "minor >= 10" rule that accepts 3.15
        self.assertNotRegex(resolver, r"-ge\s*10")
        self.assertNotRegex(resolver, r">=\s*10")
        # Must not prefer bare "py -3" as a candidate that accepts newest 3.x
        self.assertNotIn('"py -3"', resolver)
        self.assertNotIn("'py -3'", resolver)

    def test_python_guard_documents_rejection_of_newer_versions(self):
        resolver = self._read("Resolve-NexusPython.ps1")
        text = resolver + self._read("check-env.ps1")
        # Readable requirement messaging
        combined = text.lower()
        self.assertTrue(
            "3.15" in combined or "nowszych wersji" in combined or "3.12" in combined,
            "expected explicit note that newer Python lines are not auto-selected",
        )

    def test_no_script_auto_selects_python_315_pattern(self):
        """Regression: old loops accepted any minor >= 10 (would pick 3.15)."""
        for name in ("check-env.ps1", "start-backend.ps1", "run-personality-test.ps1"):
            text = self._read(name)
            self.assertNotRegex(
                text,
                r"\[int\]\$Matches\[1\]\s*-ge\s*10",
                f"{name} still has permissive minor>=10 fallback",
            )
            # Inline candidate lists must not fall back to generic py -3
            if "foreach ($candidate in" in text or "foreach ($candidate in" in text.replace(" ", ""):
                pass
            self.assertNotIn("@(\"py -3.11\", \"py -3\", \"python\")", text)

    def test_run_script_targets_localhost_only(self):
        text = self._read("run-personality-test.ps1")
        self.assertIn("http://127.0.0.1:8765", text)
        self.assertNotIn("onrender.com", text)
        self.assertNotIn("NEXUS_TEST_ALLOW_REMOTE=1", text.replace(" ", ""))

    def test_start_backend_uses_secure_string_prompt(self):
        text = self._read("start-backend.ps1")
        self.assertIn("Read-Host", text)
        self.assertIn("SecureString", text)
        self.assertIn("127.0.0.1", text)
        self.assertIn("8765", text)
        self.assertIn("SecureStringToBSTR", text)
        self.assertIn("ZeroFreeBSTR", text)
        # Key must not be written to a file
        self.assertNotRegex(text, r"Set-Content.*API_KEY", re.I)
        self.assertNotIn(".env", text)

    def test_start_backend_provider_json_matches_engine_allowlist(self):
        text = self._read("start-backend.ps1")
        self.assertIn("openrouter/free", text)
        self.assertIn("https://openrouter.ai/api/v1", text)
        self.assertIn("OPENROUTER_API_KEY", text)
        self.assertIn("openai/gpt-oss-20b", text)
        self.assertIn("https://api.groq.com/openai/v1", text)
        self.assertIn("GROQ_API_KEY", text)
        self.assertIn("free_tier_only", text)
        self.assertIn("api_key_env", text)

    def test_check_env_does_not_echo_secret_values(self):
        text = self._read("check-env.ps1")
        self.assertIn("OPENROUTER_API_KEY", text)
        self.assertIn("Test-EnvPresent", text)
        lowered = text.lower()
        self.assertNotIn("write-host $env:openrouter_api_key", lowered)
        self.assertNotIn("write-host $env:groq_api_key", lowered)

    def test_readme_points_to_windows_scripts(self):
        readme = (ROOT / "scripts" / "README_PERSONALITY_TEST.md").read_text(encoding="utf-8")
        self.assertIn("check-env.ps1", readme)
        self.assertIn("start-backend.ps1", readme)
        self.assertIn("run-personality-test.ps1", readme)
        self.assertIn("Add python.exe to PATH", readme)


if __name__ == "__main__":
    unittest.main()
