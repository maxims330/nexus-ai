import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.app import ghost_build_status


class _ValidSession:
    def validate(self, token):
        return token == "valid-session-token"


class GhostBuildStatusTests(unittest.TestCase):
    def _run(self, status="completed", conclusion="success"):
        return {
            "name": "Build NEXUS AI APK",
            "status": status,
            "conclusion": conclusion,
            "html_url": "https://github.com/maxims330/nexus-ai/actions/runs/123",
        }

    def _call(self, mocked_get, sha="a" * 40):
        with patch("backend.app.get_session_manager", return_value=_ValidSession()), patch.dict(
            os.environ,
            {
                "NEXUS_GITHUB_TOKEN": "test-token",
                "NEXUS_GITHUB_REPOSITORY": "maxims330/nexus-ai",
            },
        ):
            return ghost_build_status(sha, "valid-session-token")

    def test_invalid_commit_sha_is_rejected(self):
        with self.assertRaises(HTTPException) as raised:
            ghost_build_status("not-a-sha", "valid-session-token")
        self.assertEqual(raised.exception.status_code, 400)

    def test_invalid_session_is_rejected(self):
        with patch("backend.app.get_session_manager", return_value=_ValidSession()):
            with self.assertRaises(HTTPException) as raised:
                ghost_build_status("a" * 40, "invalid")
        self.assertEqual(raised.exception.status_code, 401)

    def test_missing_workflow_is_queued(self):
        with patch("backend.app._github_api_get", return_value={"workflow_runs": []}) as get:
            result = self._call(get)
        self.assertEqual(result["status"], "queued")
        get.assert_called_once()

    def test_running_workflow_is_building(self):
        with patch("backend.app._github_api_get", return_value={"workflow_runs": [self._run("in_progress", None)]}) as get:
            result = self._call(get)
        self.assertEqual(result["status"], "building")
        self.assertIn("run_url", result)
        get.assert_called_once()

    def test_failed_workflow_never_returns_download_url(self):
        with patch("backend.app._github_api_get", return_value={"workflow_runs": [self._run("completed", "failure")]}) as get:
            result = self._call(get)
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("download_url", result)
        get.assert_called_once()

    def test_ready_requires_uploaded_nonempty_apk_asset(self):
        release = {
            "assets": [{
                "name": "nexus-ai.apk",
                "state": "uploaded",
                "size": 12345,
                "browser_download_url": "https://github.com/maxims330/nexus-ai/releases/download/nexus-autorepair-" + ("a" * 40) + "/nexus-ai.apk",
            }]
        }
        with patch("backend.app._github_api_get", side_effect=[
            {"workflow_runs": [self._run()]},
            release,
        ]) as get:
            result = self._call(get)
        self.assertEqual(result["status"], "ready")
        self.assertTrue(result["download_url"].endswith("/nexus-ai.apk"))
        self.assertEqual(get.call_count, 2)

    def test_missing_apk_asset_is_failed_not_ready(self):
        with patch("backend.app._github_api_get", side_effect=[
            {"workflow_runs": [self._run()]},
            {"assets": []},
        ]):
            result = self._call(None)
        self.assertEqual(result["status"], "failed")
        self.assertNotIn("download_url", result)


if __name__ == "__main__":
    unittest.main()
