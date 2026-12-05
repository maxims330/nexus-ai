"""Kontrola kompletnosci paczki Android PRZED buildem.

Nie buduje APK. Sprawdza, ze kazdy modul wymagany przez main.py istnieje
w zrodle, ze nie ma .pyc/__pycache__/.env i ze buildozer.spec nie wyklucza
katalogu, ktory jest potrzebny klientowi.
"""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "main.py",
    "buildozer.spec",
    "nexus_ui/__init__.py",
    "nexus_ui/app.py",
    "nexus_ui/app_base.py",
    "nexus_ui/runtime_fixes.py",
    "nexus_ui/attachment_actions.py",
    "nexus_ui/settings_actions.py",
    "nexus_ui/storage.py",
    "nexus_ui/secure_store.py",
    "nexus_ui/mimeutil.py",
    "nexus_ui/file_payload.py",
    "nexus_ui/attachments.py",
    "nexus_ui/conversations.py",
    "nexus_ui/themes.py",
    "nexus_ui/ghost_session.py",
    "nexus_ui/reply_quality.py",
    "nexus_ui/widgets.py",
]

FORBIDDEN_PATTERNS = [
    re.compile(r".*/__pycache__/.*"),
    re.compile(r".*\.pyc$"),
    re.compile(r".*/\.env$"),
    re.compile(r".*\.env\..*"),
    re.compile(r".*/\.buildozer/.*"),
]


class TestApkCompleteness(unittest.TestCase):
    def test_required_files_present(self):
        missing = [f for f in REQUIRED_FILES if not (ROOT / f).is_file()]
        self.assertEqual(missing, [], f"brakuje w paczce: {missing}")

    def test_no_forbidden_artifacts(self):
        bad = []
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            rel = str(path.relative_to(ROOT))
            for pattern in FORBIDDEN_PATTERNS:
                if pattern.match(rel):
                    bad.append(rel)
                    break
        self.assertEqual(bad, [], f"zabronione pliki w paczce: {bad}")

    def test_main_imports_resolve_to_existing_modules(self):
        """Kazdy import z 'nexus_ui.' w main.py musi miec plik w repo."""
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("nexus_ui"):
                mods.add(node.module.replace(".", "/") + ".py")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("nexus_ui"):
                        mods.add(alias.name.replace(".", "/") + ".py")
        missing = [m for m in sorted(mods) if not (ROOT / m).is_file()]
        self.assertEqual(missing, [], f"main.py importuje nieistniejace: {missing}")

    def test_buildozer_does_not_exclude_client_package(self):
        spec = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        m = re.search(r"^source\.exclude_dirs\s*=\s*(.+)$", spec, re.M)
        self.assertIsNotNone(m, "brak source.exclude_dirs w buildozer.spec")
        excluded = {p.strip() for p in m.group(1).split(",")}
        self.assertNotIn("nexus_ui", excluded,
                         "buildozer.spec wyklucza nexus_ui — klient nie trafi do APK")
        self.assertNotIn("assets", excluded)

    def test_default_backend_url_is_https_not_emulator(self):
        """10.0.2.2 to host emulatora; na telefonie nie zadziala."""
        found = []
        needle = "10.0" + ".2.2"
        for path in ROOT.rglob("*.py"):
            if path.name == "test_apk_completeness.py":
                continue  # ten test sam zawiera wzorzec
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            if needle in text:
                found.append(str(path.relative_to(ROOT)))
        self.assertEqual(found, [], f"adres emulatora w kodzie klienta: {found}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
