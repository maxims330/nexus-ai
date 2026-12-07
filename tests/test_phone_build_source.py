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
    @classmethod
    def setUpClass(cls):
        # The ZIP is generated from canonical phone/ sources; refresh the CI
        # checkout before asserting its contents so source edits cannot drift.
        import subprocess
        import sys
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync_phone_zip.py"), "--write"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )

    def test_canonical_phone_main_exists_with_expected_version(self):
        self.assertTrue(PHONE_MAIN.is_file())
        text = PHONE_MAIN.read_text(encoding="utf-8")
        self.assertIn('__version__ = "0.3.4"', text)
        self.assertIn("_normalize_settings", text)
        self.assertIn("softinput_mode", text)
        self.assertIn("nexus-ai-backend-4z66.onrender.com", text)
        self.assertIn("confirm_delete_conversation", text)
        self.assertIn("chunk_size=1", text)
        # persist() must rebind self.active after copying conversations
        self.assertIn('self.active = rebound', text)
        self.assertIn("softinput_mode = \"below_target\"", text)
        # 0.3.3 crash: Window import must stay deferred to on_start, not module top.
        self.assertNotRegex(
            text,
            r"(?m)^(from kivy\.core\.window import Window|import kivy\.core\.window)\s*$",
        )
        self.assertIn("_write_crash_log", text)
        self.assertIn("_build_crash_screen", text)
        self.assertIn("PersonalizeScreen", text)
        self.assertIn("open_personalize", text)
        self.assertIn("format_chat_text", text)
        appearance = (ROOT / "phone" / "appearance.py").read_text(encoding="utf-8")
        for name in ("Jasny", "Piasek", "Karmazyn"):
            self.assertIn(name, appearance)
        self.assertIn("/chat/stream", text)
        self.assertIn("_request_stream", text)
        self.assertIn("cancel_generation", text)
        self.assertIn("_append_stream_delta", text)
        self.assertIn("try_local_answer", text)
        self.assertIn("_wake_backend", text)
        self.assertIn("regenerate_last", text)
        self.assertIn("copy_last_answer", text)
        self.assertIn("edit_last_user", text)
        self.assertIn("test_connection", text)
        self.assertIn("POŁĄCZENIE", text)
        self.assertIn("PERSONALIZACJA", text)
        self.assertIn("reset_ai_defaults", text)
        self.assertIn("_compose_instructions", text)
        self.assertIn("streaming_enabled", text)
        self.assertIn("quota_guard", text)
        self.assertIn("pinned_facts", text)
        self.assertIn("_record_passport", text)
        self.assertIn("Merge so upgrades", text)
        self.assertTrue((ROOT / "phone" / "local_brain.py").is_file())
        self.assertIn("version_label", text)
        self.assertIn("PERSONALIZACJA", text)
        self.assertIn("THEME_PRESETS", text)
        self.assertIn("apply_theme", text)
        self.assertIn("speech_form", text)
        self.assertIn("models_status", text)
        self.assertIn("chat_font_size", text)
        self.assertIn("if self._cancel_event.is_set():", text)
        self.assertRegex(
            text,
            r'GhostButton:[\s\S]{0,120}?text: "Ustawienia"',
        )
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

    def test_zip_buildozer_identity_matches_root_spec(self):
        import configparser
        root_spec = configparser.ConfigParser(interpolation=None)
        root_spec.read(SPEC, encoding="utf-8")
        with zipfile.ZipFile(ZIP_PATH) as archive:
            zip_spec = configparser.ConfigParser(interpolation=None)
            zip_spec.read_string(archive.read("nexus_ai/buildozer.spec").decode("utf-8"))
        for key in ("package.name", "package.domain", "version", "android.archs"):
            with self.subTest(key=key):
                self.assertEqual(root_spec["app"].get(key), zip_spec["app"].get(key))

    def test_root_buildozer_keeps_app_nexusai_and_branding(self):
        text = SPEC.read_text(encoding="utf-8")
        self.assertIn("package.domain = app.nexusai", text)
        self.assertIn("package.name = nexusai", text)
        self.assertIn("version = 0.3.4", text)
        self.assertIn("tzdata", text)
        self.assertIn("android.archs = arm64-v8a,x86_64", text)
        self.assertIn("icon.filename", text)
        self.assertIn("presplash.filename", text)
        self.assertIn("nexus_icon.png", text)
        self.assertIn("_nexus_source", text)

    def test_workflow_does_not_use_no_clobber_copy(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotRegex(text, r"cp\s+-an\b")
        self.assertIn("cp -f phone/main.py", text)
        self.assertIn("cp -f phone/local_brain.py", text)
        self.assertIn("scripts/sync_phone_zip.py --check", text)
        self.assertIn("app.nexusai.nexusai", text)
        self.assertIn("versionName='0\\.3\\.4'", text)
        self.assertIn("emulator-smoke", text)
        self.assertIn("nexus_build_identity.txt", text)
        self.assertIn("NEXUS_ANDROID_KEYSTORE_BASE64", text)
        self.assertIn("NEXUS_ANDROID_CERT_SHA256", text)
        self.assertIn("P4A_RELEASE_KEYSTORE", text)
        self.assertIn("nexus-ai-stable-apk", text)
        self.assertIn("verify --print-certs", text)
        self.assertIn("android.release_artifact = apk", SPEC.read_text(encoding="utf-8"))
        import subprocess
        signing_script = ROOT / "scripts" / "setup_android_signing.sh"
        self.assertTrue(signing_script.is_file())
        subprocess.run(["bash", "-n", str(signing_script)], check=True)
        signing_text = signing_script.read_text(encoding="utf-8")
        self.assertIn('gh secret list --repo "$REPO" --json name', signing_text)
        self.assertIn("NEXUS_ANDROID_KEYSTORE_BASE64", signing_text)
        self.assertIn("Refusing to replace the key", signing_text)
        self.assertIn('keytool -list -alias nexus-ai', signing_text)
        self.assertIn("gh variable list --repo", signing_text)
        self.assertIn("does not match the repository's existing signing identity", signing_text)
        self.assertIn("HAS_KEY_SECRET", signing_text)
        phone_text = PHONE_MAIN.read_text(encoding="utf-8")
        self.assertNotIn('payload.get("missing_key_envs")', phone_text)
        self.assertIn("_mark_backend_online", phone_text)
        self.assertIn("timeout=HEALTH_WAKE_TIMEOUT", phone_text)
        self.assertIn("HEALTH_WAKE_ATTEMPTS = 3", phone_text)
        self.assertIn("Łączenie z backendem", phone_text)
        self.assertIn('self._set_connection_ui("Gotowy", "online")', phone_text)
        self.assertTrue((ROOT / "docs" / "ANDROID_SIGNING.md").is_file())

    def test_production_smoke_separates_fast_stream_from_precise_synthesis(self):
        workflow = (ROOT / ".github" / "workflows" / "production-smoke.yml").read_text(
            encoding="utf-8"
        )
        fast = workflow.split("name: Verify live free-model SSE response", 1)[1].split(
            "# One explicit commit marker", 1
        )[0]
        self.assertIn('"quality":"fast"', fast)
        self.assertIn("len(models) >= 1", fast)
        self.assertNotIn("len(models) >= 2", fast)
        self.assertNotIn('final.get("synthesis_model")', fast)

        precise = workflow.split("name: Verify live precise multi-model synthesis", 1)[1]
        self.assertIn('"quality":"precise"', precise)
        self.assertIn("len(models) >= 2", precise)
        self.assertIn('final.get("synthesis_model")', precise)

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
