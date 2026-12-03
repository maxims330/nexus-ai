"""Presence, safety, syntax balance, and Python 3.11 guard checks for Windows helpers."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = ROOT / "scripts" / "windows"


def _brace_balance(text: str) -> int:
    """Net { vs } outside single-quoted here-strings (@' ... '@)."""
    depth = 0
    i = 0
    n = len(text)
    in_here = False
    while i < n:
        if not in_here and text.startswith("@'", i):
            in_here = True
            i += 2
            continue
        if in_here and text.startswith("'@", i):
            in_here = False
            i += 2
            continue
        if not in_here:
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth < 0:
                    return depth
        i += 1
    return depth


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
        self.assertIn("Python 3.11", resolver)
        self.assertRegex(resolver, r"3\.11")
        self.assertNotRegex(resolver, r"-ge\s*10")
        self.assertNotRegex(resolver, r">=\s*10")
        self.assertNotIn('"py -3"', resolver)
        self.assertNotIn("'py -3'", resolver)

    def test_python_guard_documents_rejection_of_newer_versions(self):
        resolver = self._read("Resolve-NexusPython.ps1")
        text = resolver + self._read("check-env.ps1")
        combined = text.lower()
        self.assertTrue(
            "3.15" in combined or "nowszych wersji" in combined or "3.12" in combined,
            "expected explicit note that newer Python lines are not auto-selected",
        )

    def test_no_script_auto_selects_python_315_pattern(self):
        for name in ("check-env.ps1", "start-backend.ps1", "run-personality-test.ps1"):
            text = self._read(name)
            self.assertNotRegex(
                text,
                r"\[int\]\$Matches\[1\]\s*-ge\s*10",
                f"{name} still has permissive minor>=10 fallback",
            )
            self.assertNotIn('@("py -3.11", "py -3", "python")', text)

    def test_powershell_brace_balance(self):
        for name in (
            "Resolve-NexusPython.ps1",
            "check-env.ps1",
            "start-backend.ps1",
            "run-personality-test.ps1",
        ):
            text = self._read(name)
            balance = _brace_balance(text)
            self.assertEqual(
                balance,
                0,
                f"{name}: unbalanced braces (net depth={balance})",
            )

    def test_no_empty_catch_blocks(self):
        for name in ("check-env.ps1", "start-backend.ps1", "run-personality-test.ps1"):
            text = self._read(name)
            self.assertIsNone(
                re.search(r"catch\s*\{\s*\}", text),
                f"{name} still has empty catch {{ }} block",
            )

    def test_start_backend_uses_convertto_json_not_hand_json(self):
        """PS 5.1 broke on hand-written JSON with nested quotes in $env assignment."""
        text = self._read("start-backend.ps1")
        self.assertIn("ConvertTo-Json", text)
        self.assertIn("ConvertTo-NexusModelsJson", text)
        # Must not assign a single-quoted JSON array literal with nested quotes
        self.assertNotRegex(
            text,
            r"\$env:NEXUS_FREE_MODELS\s*=\s*'\[",
            "hand-quoted NEXUS_FREE_MODELS JSON is not PS 5.1-safe",
        )

    def test_start_backend_is_ascii_only(self):
        """UTF-8 without BOM + Polish diacritics confuses Windows PowerShell 5.1."""
        raw = (WIN / "start-backend.ps1").read_bytes()
        non_ascii = [b for b in raw if b > 127]
        self.assertEqual(
            non_ascii,
            [],
            f"start-backend.ps1 must be ASCII-only for PS 5.1; found {len(non_ascii)} non-ASCII bytes",
        )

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
        self.assertIn("RandomNumberGenerator", text)
        self.assertIn("$env:NEXUS_CLIENT_TOKEN", text)
        self.assertNotRegex(text, r"Set-Content.*API_KEY", re.I)
        self.assertNotIn(".env", text)

    def test_personality_tester_prompts_for_client_token(self):
        text = self._read("run-personality-test.ps1")
        self.assertIn("client_auth_configured", text)
        self.assertIn("Read-Host", text)
        self.assertIn("NEXUS_CLIENT_TOKEN", text)
        self.assertIn("SecureStringToBSTR", text)

    def test_start_backend_provider_json_matches_engine_allowlist(self):
        text = self._read("start-backend.ps1")
        self.assertIn("openrouter/free", text)
        self.assertIn("https://openrouter.ai/api/v1", text)
        self.assertIn("OPENROUTER_API_KEY", text)
        self.assertIn("openrouter/free", text)
        self.assertIn("https://openrouter.ai/api/v1", text)
        self.assertIn("OPENROUTER_API_KEY", text)
        self.assertIn("supports_vision", text)
        self.assertNotIn("api.groq.com", text)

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
