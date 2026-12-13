"""Stable Android signing: workflow, spec, helper script and docs stay consistent."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "build-apk.yml"
SPEC = ROOT / "buildozer.spec"
SCRIPT = ROOT / "scripts" / "setup_android_signing.sh"
DOCS = ROOT / "docs" / "ANDROID_SIGNING.md"
GITIGNORE = ROOT / ".gitignore"


class StableAndroidSigningTests(unittest.TestCase):
    def setUp(self):
        self.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_workflow_builds_signed_release_only_when_configured(self):
        for needle in (
            "NEXUS_ANDROID_KEYSTORE_BASE64",
            "NEXUS_ANDROID_KEYSTORE_PASSWORD",
            "NEXUS_ANDROID_CERT_SHA256",
            "secrets.NEXUS_ANDROID_KEYSTORE_BASE64",
            "vars.NEXUS_ANDROID_CERT_SHA256",
            "P4A_RELEASE_KEYSTORE",
            "P4A_RELEASE_KEYALIAS",
            "buildozer android release",
            "nexus-ai-stable-apk",
            "verify --print-certs",
            "Stable Android signing is not configured",
            "signing_selftest",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.workflow)
        # release build must run inside the Buildozer venv
        release_step = self.workflow[self.workflow.index("Build stable signed APK"):]
        self.assertLess(
            release_step.index(". .venv/bin/activate"),
            release_step.index("buildozer android release"),
        )

    def test_workflow_keeps_0_4_1_setup(self):
        for needle in (
            "version = 0.4.1",
            "versionName='0\\.4\\.1'",
            "arm64-v8a,x86_64",
            "build-tools;35.0.0",
            "android.skip_update = True",
            "backend-integration",
            "emulator-smoke",
            "scripts/emulator_ui_smoke.py",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.workflow)

    def test_debug_artifact_never_contains_release_apk(self):
        self.assertIn("bin/*-debug.apk", self.workflow)
        self.assertNotIn("            bin/*.apk\n", self.workflow)

    def test_spec_requests_apk_release_artifact(self):
        self.assertIn("android.release_artifact = apk", SPEC.read_text(encoding="utf-8"))

    def test_setup_script_is_valid_and_safe(self):
        self.assertTrue(SCRIPT.is_file())
        subprocess.run(["bash", "-n", str(SCRIPT)], check=True)
        text = SCRIPT.read_text(encoding="utf-8")
        for needle in (
            "nexus-ai",
            "-keysize 3072",
            "-validity 10000",
            "NEXUS_ANDROID_KEYSTORE_BASE64",
            "NEXUS_ANDROID_KEYSTORE_PASSWORD",
            "NEXUS_ANDROID_CERT_SHA256",
            "Refusing to replace the key",
            "does not match the repository's existing signing identity",
            "HAS_KEY_SECRET",
        ):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        self.assertNotIn("set -x", text)
        self.assertNotIn("echo \"$PASSWORD\"", text)

    def test_docs_and_gitignore_cover_keystores(self):
        docs = DOCS.read_text(encoding="utf-8")
        for needle in ("NEXUS_ANDROID_KEYSTORE_BASE64", "NEXUS_ANDROID_CERT_SHA256", "signing_selftest"):
            self.assertIn(needle, docs)
        ignored = GITIGNORE.read_text(encoding="utf-8")
        for pattern in ("*.p12", "*.jks", "*.keystore"):
            self.assertIn(pattern, ignored)

    def test_no_keystore_is_tracked(self):
        tracked = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.splitlines()
        bad = [p for p in tracked if p.lower().endswith((".p12", ".jks", ".keystore", ".pfx"))]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
