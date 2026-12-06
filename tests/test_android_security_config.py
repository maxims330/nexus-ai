# tests/test_android_security_config.py

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestAndroidSecurityConfig(unittest.TestCase):
    def test_non_placeholder_application_id(self):
        spec = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        self.assertIn("package.domain = app.nexusai", spec)
        self.assertIn("package.name = mobile", spec)
        self.assertNotIn("package.domain = org.example", spec)

    def test_android_requests_no_broad_storage_permissions(self):
        spec = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        permissions = next(
            line.split("=", 1)[1].strip()
            for line in spec.splitlines()
            if line.strip().startswith("android.permissions")
        )
        requested = {item.strip() for item in permissions.split(",") if item.strip()}
        self.assertIn("INTERNET", requested)
        self.assertFalse(
            requested.intersection(
                {
                    "READ_EXTERNAL_STORAGE",
                    "WRITE_EXTERNAL_STORAGE",
                    "READ_MEDIA_IMAGES",
                    "READ_MEDIA_VIDEO",
                    "READ_MEDIA_AUDIO",
                    "READ_MEDIA_DOCUMENTS",
                    "MANAGE_EXTERNAL_STORAGE",
                }
            )
        )

    def test_system_picker_does_not_request_broad_permissions(self):
        source = (ROOT / "nexus_ui" / "attachments.py").read_text(encoding="utf-8")
        self.assertNotIn("request_permissions", source)
        self.assertNotIn("READ_EXTERNAL_STORAGE", source)
        self.assertIn("FLAG_GRANT_READ_URI_PERMISSION", source)
        self.assertIn("activity.unbind(on_activity_result=_on_activity_result)", source)


    def test_server_only_ghost_hand_package_is_excluded_from_apk(self):
        spec = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        exclude_line = next(
            line for line in spec.splitlines()
            if line.strip().startswith("source.exclude_dirs")
        )
        excluded = {item.strip() for item in exclude_line.split("=", 1)[1].split(",")}
        self.assertIn("nexus_ghost", excluded)

    def test_placeholder_exc_note_removed(self):
        self.assertFalse((ROOT / "nexus_core" / "_exc_fix_note.txt").exists())


if __name__ == "__main__":
    unittest.main()
