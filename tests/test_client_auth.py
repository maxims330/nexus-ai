import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.app import enforce_client_auth
from nexus_ui.ghost_session import _client_headers


class ClientAuthenticationTests(unittest.TestCase):
    def request(self, path, token=None):
        headers = {} if token is None else {"x-nexus-client-token": token}
        return SimpleNamespace(url=SimpleNamespace(path=path), headers=headers)

    def test_protected_endpoints_fail_closed_when_server_token_is_missing(self):
        async def downstream(_request):
            return "reached"
        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": ""}):
            response = asyncio.run(enforce_client_auth(self.request("/chat"), downstream))
        self.assertEqual(response.status_code, 503)

    def test_protected_endpoints_reject_missing_or_wrong_token(self):
        async def downstream(_request):
            return "reached"
        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "S" * 48}):
            missing = asyncio.run(enforce_client_auth(self.request("/models"), downstream))
            wrong = asyncio.run(enforce_client_auth(self.request("/ghost/session", "wrong"), downstream))
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(wrong.status_code, 401)

    def test_short_server_token_fails_closed(self):
        async def downstream(_request):
            return "reached"
        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "too-short"}):
            response = asyncio.run(enforce_client_auth(self.request("/chat", "too-short"), downstream))
        self.assertEqual(response.status_code, 503)
    def test_valid_token_reaches_protected_endpoint(self):
        async def downstream(_request):
            return "reached"
        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "S" * 48}):
            response = asyncio.run(enforce_client_auth(self.request("/chat", "S" * 48), downstream))
        self.assertEqual(response, "reached")

    def test_health_remains_public_for_status_checks(self):
        async def downstream(_request):
            return "health-ok"
        with patch.dict("os.environ", {"NEXUS_CLIENT_TOKEN": "S" * 48}):
            response = asyncio.run(enforce_client_auth(self.request("/health"), downstream))
        self.assertEqual(response, "health-ok")

    def test_mobile_request_headers_do_not_embed_a_default_secret(self):
        self.assertEqual(_client_headers({}), {})
        self.assertEqual(
            _client_headers({"client_token": "S" * 48}),
            {"X-NEXUS-Client-Token": "S" * 48},
        )


if __name__ == "__main__":
    unittest.main()
