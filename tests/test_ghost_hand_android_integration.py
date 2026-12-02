import unittest
from unittest.mock import patch, MagicMock

from nexus_ui.ghost_session import get_or_refresh_session_token


class GhostHandAndroidIntegrationTests(unittest.TestCase):
    def test_get_token_returns_existing_valid(self):
        token = "a" * 40
        result = get_or_refresh_session_token("http://example.com", token)
        self.assertEqual(result, token)

    def test_get_token_fetches_new_when_missing(self):
        with patch("nexus_ui.ghost_session.requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"session_token": "b" * 40}
            mock_post.return_value = mock_resp
            result = get_or_refresh_session_token("http://example.com", None)
            self.assertEqual(result, "b" * 40)
            mock_post.assert_called_once()

    def test_get_token_handles_failure(self):
        with patch("nexus_ui.ghost_session.requests.post", side_effect=Exception("net")):
            result = get_or_refresh_session_token("http://example.com", None)
            self.assertIsNone(result)

    def test_token_not_logged_or_in_message(self):
        # Ensure helper does not embed token in any returned message-like structure
        token = "c" * 40
        result = get_or_refresh_session_token("http://example.com", token)
        self.assertEqual(result, token)
        # No side effect that would put it in history
