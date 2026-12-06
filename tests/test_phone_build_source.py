"""Canonical phone/ packaging source must stay in sync with the APK ZIP."""
import hashlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHONE_MAIN = ROOT / "phone" / "main.py"
ZIP_PATH = ROOT / "nexus_ai_phone_build.zip"
WORKFLOW = ROOT / ".github" / "workflows" / "build-apk.yml"


class PhoneBuildSourceTests(unittest.TestCase):
    def test_canonical_phone_main_exists_with_expected_version(self):
        self.assertTrue(PHONE_MAIN.is_file())
        text = PHONE_MAIN.read_text(encoding="utf-8")
        self.assertIn('__version__ = "0.3.2"', text)
        self.assertIn("/chat/stream", text)
        self.assertIn("_request_stream", text)
        self.assertIn("cancel_generation", text)
        self.assertIn("_append_stream_delta", text)
        self.assertIn("try_local_answer", text)
        self.assertIn("_wake_backend", text)
        self.assertIn("answer_quality", text)
        self.assertIn("_QUALITY_API", text)
        self.assertIn("open_personalize", text)
        self.assertIn("apply_appearance", text)
        self.assertIn(
            "Nexus Noir",
            (ROOT / "phone" / "appearance.py").read_text(encoding="utf-8"),
        )
        self.assertTrue((ROOT / "phone" / "local_brain.py").is_file())
        self.assertTrue((ROOT / "phone" / "appearance.py").is_file())
        self.assertTrue(
            (ROOT / "phone" / "assets" / "fonts" / "Inter-Regular.ttf").is_file()
        )

    def test_root_buildozer_keeps_app_nexusai_and_branding(self):
        text = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        self.assertIn("package.domain = app.nexusai", text)
        self.assertIn("version = 0.3.2", text)
        self.assertIn("android.presplash_color = #0B0A10", text)
        self.assertIn("icon.filename", text)
        self.assertIn("presplash.filename", text)
        self.assertIn("nexus_icon.png", text)
        self.assertIn("ttf", text)
        self.assertIn("_nexus_source", text)

    def test_workflow_does_not_use_no_clobber_copy(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"cp\s+-an\b")
        self.assertIn("cp -f phone/main.py", text)
        self.assertIn("cp -f phone/local_brain.py", text)
        self.assertIn("scripts/sync_phone_zip.py --check", text)
        self.assertIn("app.nexusai.nexusai", text)
        self.assertIn("versionName='0\\.3\\.2'", text)
        self.assertIn("nexus_build_identity.txt", text)

    def test_zip_main_matches_phone_main_hash(self):
        if not ZIP_PATH.is_file():
            raise unittest.SkipTest("nexus_ai_phone_build.zip missing")
        import zipfile

        phone_hash = hashlib.sha256(PHONE_MAIN.read_bytes()).hexdigest()
        with zipfile.ZipFile(ZIP_PATH) as archive:
            main_names = [name for name in archive.namelist() if name.endswith("main.py")]
            self.assertEqual(len(main_names), 1)
            zip_hash = hashlib.sha256(archive.read(main_names[0])).hexdigest()
        self.assertEqual(phone_hash, zip_hash)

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
