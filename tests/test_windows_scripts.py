"""Presence and safety checks for Windows helper scripts (no PowerShell execution)."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "scripts" / "windows"


class WindowsScriptsTests(unittest.TestCase):
    def test_helper_scripts_exist(self):
        for name in ("check-env.ps1", "start-backend.ps1", "run-personality-test.ps1"):
            path = WIN / name
            self.assertTrue(path.is_file(), f"missing {path}")
            text = path.read_text(encoding="utf-8")
            self.assertGreater(len(text), 200)

    def test_run_script_targets_localhost_only(self):
        text = (WIN / "run-personality-test.ps1").read_text(encoding="utf-8")
        self.assertIn("http://127.0.0.1:8765", text)
        self.assertNotIn("onrender.com", text)
        # Must not enable remote by default
        self.assertNotIn("NEXUS_TEST_ALLOW_REMOTE=1", text.replace(" ", ""))

    def test_start_backend_uses_secure_string_prompt(self):
        text = (WIN / "start-backend.ps1").read_text(encoding="utf-8")
        self.assertIn("Read-Host", text)
        self.assertIn("SecureString", text)
        self.assertIn("127.0.0.1", text)
        self.assertIn("8765", text)

    def test_check_env_does_not_echo_secret_values(self):
        text = (WIN / "check-env.ps1").read_text(encoding="utf-8")
        # Should test presence, not Write-Host the key value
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
