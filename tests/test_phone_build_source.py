"""Guardrails: canonical phone/ source, ZIP sync, package identity, no cp -an trap."""
import hashlib
import re
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHONE_MAIN = ROOT / "phone" / "main.py"
ZIP_PATH = ROOT / "nexus_ai_phone_build.zip"
SPEC = ROOT / "buildozer.spec"
WORKFLOW = ROOT / ".github" / "workflows" / "build-apk.yml"


class PhoneBuildSourceTests(unittest.TestCase):
    def test_canonical_phone_main_exists_with_expected_version(self):
        self.assertTrue(PHONE_MAIN.is_file())
        text = PHONE_MAIN.read_text(encoding="utf-8")
        self.assertIn('__version__ = "0.3.2"', text)
        self.assertIn("/chat/stream", text)
        self.assertIn("_request_stream", text)
        self.assertIn("version_label", text)
        # Theme imports must work when main.py is imported as a module.
        self.assertIn('KV.replace("__main__", __name__)', text)
        # Settings nav button must not stay permanently accent-colored.
        self.assertRegex(
            text,
            r'text: "Ustawienia"[\s\S]{0,200}?background_color: C_PANEL',
        )
        # Emulator-only advice must not fire for plain localhost failures.
        self.assertIn('elif "127.0.0.1" in base or "localhost" in base:', text)

    def test_zip_main_matches_phone_main_hash(self):
        self.assertTrue(ZIP_PATH.is_file())
        phone_hash = hashlib.sha256(PHONE_MAIN.read_bytes()).hexdigest()
        with zipfile.ZipFile(ZIP_PATH) as archive:
            main_names = [n for n in archive.namelist() if n.endswith("main.py")]
            self.assertEqual(len(main_names), 1)
            zip_hash = hashlib.sha256(archive.read(main_names[0])).hexdigest()
            self.assertFalse(any("__pycache__" in n for n in archive.namelist()))
            self.assertFalse(any(n.endswith("backend/app.py") for n in archive.namelist()))
            self.assertTrue(any(n.endswith("assets/nexus_icon.png") for n in archive.namelist()))
        self.assertEqual(phone_hash, zip_hash)

    def test_root_buildozer_restores_org_example_and_branding(self):
        text = SPEC.read_text(encoding="utf-8")
        self.assertIn("package.domain = org.example", text)
        self.assertIn("package.name = nexusai", text)
        self.assertIn("version = 0.3.2", text)
        self.assertIn("icon.filename", text)
        self.assertIn("presplash.filename", text)
        self.assertIn("nexus_icon.png", text)
        self.assertIn("_nexus_source", text)  # excluded from APK payload

    def test_workflow_does_not_use_no_clobber_copy(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"cp\s+-an\b")
        self.assertIn("cp -f phone/main.py", text)
        self.assertIn("scripts/sync_phone_zip.py --check", text)
        self.assertIn("org.example.nexusai", text)
        self.assertIn("versionName='0\\.3\\.0'", text)
        self.assertIn("nexus_build_identity.txt", text)

    def test_cyberpunk_palette_and_hud_features(self):
        text = PHONE_MAIN.read_text(encoding="utf-8")
        self.assertIn("C_ACCENT = (0.659, 0.333, 0.969, 1)", text)
        self.assertIn("C_CYAN = (0.0, 0.898, 1.0, 1)", text)
        self.assertIn("NexusAvatar", text)
        self.assertIn("toggle_models_panel", text)
        self.assertIn("cancel_generation", text)
        self.assertIn("CyberBackdrop", text)
        self.assertIn("reduce_animations", text)
        self.assertIn("/health", text)
        self.assertIn("/capabilities", text)
        # No crimson-primary UI leftovers as the main accent.
        self.assertNotIn("C_ACCENT = (0.72, 0.08, 0.14, 1)", text)

    def test_branded_assets_exist_and_are_not_tiny_placeholders(self):
        icon = ROOT / "phone" / "assets" / "nexus_icon.png"
        splash = ROOT / "phone" / "assets" / "nexus_presplash.png"
        self.assertTrue(icon.is_file())
        self.assertTrue(splash.is_file())
        self.assertGreater(icon.stat().st_size, 4000)
        self.assertGreater(splash.stat().st_size, 4000)
        self.assertEqual(icon.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
