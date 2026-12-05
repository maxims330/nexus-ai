import unittest
from unittest.mock import MagicMock, patch

from nexus_ui.ghost_session import (
    get_or_refresh_session_token,
    prepare_chat_payload,
    handle_invalid_session_retry,
)


class GhostHandSessionLogicTests(unittest.TestCase):
    def test_first_token_and_payload(self):
        settings = {}
        saved = []
        def save(s):
            saved.append(dict(s))
        with patch("nexus_ui.ghost_session.requests.post") as mock_post:
            mock_resp = MagicMock(status_code=200)
            mock_resp.json.return_value = {"session_token": "a" * 40}
            mock_post.return_value = mock_resp
            payload, err = prepare_chat_payload("http://ex.com", "NEXUS, napraw błąd", settings, save)
            self.assertIsNone(err)
            self.assertEqual(payload["session_id"], "a" * 40)
            self.assertEqual(settings["ghost_session_token"], "a" * 40)
            self.assertTrue(saved)

    def test_reuse_existing_token(self):
        settings = {"ghost_session_token": "b" * 40}
        with patch("nexus_ui.ghost_session.requests.post") as mock_post:
            payload, err = prepare_chat_payload("http://ex.com", "napraw to", settings, lambda s: None)
            self.assertIsNone(err)
            self.assertEqual(payload["session_id"], "b" * 40)
            mock_post.assert_not_called()

    def test_normal_chat_no_token(self):
        settings = {}
        payload, err = prepare_chat_payload("http://ex.com", "Cześć, jak się masz?", settings, lambda s: None)
        self.assertIsNone(err)
        self.assertNotIn("session_id", payload)

    def test_feature_request_attaches_ghost_session_token(self):
        settings = {}
        with patch("nexus_ui.ghost_session.requests.post") as mock_post:
            response = MagicMock(status_code=200)
            response.json.return_value = {"session_token": "f" * 40}
            mock_post.return_value = response
            payload, err = prepare_chat_payload(
                "http://ex.com",
                "NEXUS, dodaj funkcję eksportu rozmów",
                settings,
                lambda s: None,
            )
        self.assertIsNone(err)
        self.assertEqual(payload["session_id"], "f" * 40)

    def test_invalid_session_successful_retry(self):
        settings = {"ghost_session_token": "old" * 10}
        bad = MagicMock(status_code=200)
        bad.json.return_value = {"reply": "bad", "errors": [{"code": "invalid_session"}]}
        good = MagicMock(status_code=200)
        good.json.return_value = {"reply": "ok", "errors": []}
        with patch("nexus_ui.ghost_session.requests.post") as mock_post, \
             patch("nexus_ui.ghost_session.get_or_refresh_session_token", return_value="new" * 10):
            mock_post.side_effect = [bad, good]
            payload = {"message": "napraw", "session_id": "old"}
            resp, err = handle_invalid_session_retry("http://ex.com", payload, settings, lambda s: None, mock_post)
            self.assertIsNone(err)
            self.assertEqual(resp.json()["reply"], "ok")
            self.assertEqual(mock_post.call_count, 2)

    def test_invalid_session_failed_refresh(self):
        settings = {}
        bad = MagicMock(status_code=200)
        bad.json.return_value = {"errors": [{"code": "invalid_session"}]}
        with patch("nexus_ui.ghost_session.get_or_refresh_session_token", return_value=None):
            payload = {"message": "napraw"}
            resp, err = handle_invalid_session_retry("http://ex.com", payload, settings, lambda s: None, lambda *a, **k: bad)
            self.assertIsNotNone(err)
            self.assertIn("odnowić", err)

    def test_no_infinite_retry(self):
        # Second response still invalid — only one retry happens
        bad1 = MagicMock(status_code=200)
        bad1.json.return_value = {"errors": [{"code": "invalid_session"}]}
        bad2 = MagicMock(status_code=200)
        bad2.json.return_value = {"errors": [{"code": "invalid_session"}]}
        with patch("nexus_ui.ghost_session.get_or_refresh_session_token", return_value="t" * 40):
            calls = []
            def post(*a, **k):
                calls.append(1)
                return bad1 if len(calls) == 1 else bad2
            payload = {"message": "napraw"}
            resp, err = handle_invalid_session_retry("http://ex.com", payload, {}, lambda s: None, post)
            self.assertEqual(len(calls), 2)  # only one retry
            self.assertIsNotNone(err)
            self.assertIn("nieważna", err)

    def test_save_error_controlled(self):
        settings = {}
        def bad_save(s):
            raise OSError("disk full")
        with patch("nexus_ui.ghost_session.requests.post") as mock_post:
            mock_resp = MagicMock(status_code=200)
            mock_resp.json.return_value = {"session_token": "c" * 40}
            mock_post.return_value = mock_resp
            payload, err = prepare_chat_payload("http://ex.com", "napraw", settings, bad_save)
            self.assertIsNotNone(err)
            self.assertIn("zapisać", err)


    def test_second_invalid_session_returns_error(self):
        bad1 = MagicMock(status_code=200)
        bad1.json.return_value = {"errors": [{"code": "invalid_session"}]}
        bad2 = MagicMock(status_code=200)
        bad2.json.return_value = {"errors": [{"code": "invalid_session"}]}
        with patch("nexus_ui.ghost_session.get_or_refresh_session_token", return_value="t" * 40):
            calls = []
            def post(*a, **k):
                calls.append(1)
                return bad1 if len(calls) == 1 else bad2
            payload = {"message": "napraw"}
            resp, err = handle_invalid_session_retry("http://ex.com", payload, {}, lambda s: None, post)
            self.assertEqual(len(calls), 2)
            self.assertIsNotNone(err)
            self.assertIn("nieważna", err)

    def test_second_request_http_500(self):
        bad1 = MagicMock(status_code=200)
        bad1.json.return_value = {"errors": [{"code": "invalid_session"}]}
        err500 = MagicMock(status_code=500)
        with patch("nexus_ui.ghost_session.get_or_refresh_session_token", return_value="t" * 40):
            calls = []
            def post(*a, **k):
                calls.append(1)
                return bad1 if len(calls) == 1 else err500
            payload = {"message": "napraw"}
            resp, err = handle_invalid_session_retry("http://ex.com", payload, {}, lambda s: None, post)
            self.assertEqual(len(calls), 2)
            self.assertIsNotNone(err)
            self.assertIn("500", err)

    def test_second_request_network_exception(self):
        bad1 = MagicMock(status_code=200)
        bad1.json.return_value = {"errors": [{"code": "invalid_session"}]}
        with patch("nexus_ui.ghost_session.get_or_refresh_session_token", return_value="t" * 40):
            calls = []
            def post(*a, **k):
                calls.append(1)
                if len(calls) == 1:
                    return bad1
                raise ConnectionError("network down")
            payload = {"message": "napraw"}
            resp, err = handle_invalid_session_retry("http://ex.com", payload, {}, lambda s: None, post)
            self.assertEqual(len(calls), 2)
            self.assertIsNotNone(err)
            self.assertIn("nie powiodło się", err)

    def test_token_not_in_error_message(self):
        settings = {}
        with patch("nexus_ui.ghost_session.get_or_refresh_session_token", return_value=None):
            _, err = prepare_chat_payload("http://ex.com", "napraw", settings, lambda s: None)
            self.assertIsNotNone(err)
            self.assertNotIn("a" * 20, err)  # no raw secret  # no raw token leaked
