"""Exercise real NEXUS request methods with mocked HTTP transport.

These tests extract the production methods from phone/main.py without importing Kivy.
They verify the URL guard runs before network I/O and that local cleartext requests
never carry the API key.
"""
import ast
import unittest
from pathlib import Path
from types import MethodType, SimpleNamespace
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "phone" / "main.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)
LOCAL_HTTP_HOSTS = {"localhost", "127.0.0.1", "::1", "10.0.2.2", "10.0.3.2"}
BASE_NAMESPACE = {"urlsplit": urlsplit, "ValueError": ValueError,
                  "_LOCAL_HTTP_HOSTS": LOCAL_HTTP_HOSTS}


def _extract_function(name, namespace):
    node = next(
        (item for item in TREE.body
         if isinstance(item, ast.FunctionDef) and item.name == name),
        None,
    )
    if node is None:
        node = next(
            method
            for owner in ast.walk(TREE)
            if isinstance(owner, ast.ClassDef)
            for method in owner.body
            if isinstance(method, ast.FunctionDef) and method.name == name
        )
    exec(compile(ast.Module(body=[node], type_ignores=[]), "phone/main.py", "exec"), namespace)
    return namespace[name]


_validate_api_base = _extract_function("_validate_api_base", dict(BASE_NAMESPACE))
_auth_headers_for_url = _extract_function("_auth_headers_for_url", {
    **BASE_NAMESPACE, "_validate_api_base": _validate_api_base
})


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise FakeRequestException("HTTP {}".format(self.status_code))

    def json(self):
        return self._payload


class FakeRequestException(Exception):
    pass


class FakeRequests:
    RequestException = FakeRequestException

    class exceptions:
        ConnectionError = FakeRequestException
        Timeout = FakeRequestException

    def __init__(self):
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append(("post", url, kwargs))
        if url.endswith("/chat/stream"):
            return FakeResponse(404)
        return FakeResponse(200, {"reply": "mock reply", "models_used": ["mock"]})

    def get(self, url, **kwargs):
        self.calls.append(("get", url, kwargs))
        return FakeResponse(200, {})


class FakeClock:
    @staticmethod
    def schedule_once(callback, _timeout):
        # UI callbacks are deliberately not run in this transport-focused test.
        return None


class RequestBoundaryTests(unittest.TestCase):
    def _app(self, url, requests):
        namespace = {
            "_validate_api_base": _validate_api_base,
            "_auth_headers_for_url": _auth_headers_for_url,
            "requests": requests,
            "Clock": FakeClock,
            "CHAT_TIMEOUT_SECONDS": 5,
        }
        request_reply = _extract_function("_request_reply", namespace)
        request_stream = _extract_function("_request_stream", namespace)
        request_blocking = _extract_function("_request_blocking", namespace)

        app = SimpleNamespace()
        app.settings = {"api_url": url, "api_key": "secret-test-key",
                        "streaming_enabled": True}
        app._cancel_event = SimpleNamespace(is_set=lambda: False)
        app._request_generation = 1
        app._request_stale = lambda generation: int(generation) != int(
            getattr(app, "_request_generation", 0) or 0
        )
        app._last_provenance = ""
        app.chat_screen = SimpleNamespace(status_text="")
        app._chat_payload = lambda message: {"message": message}
        app._auth_headers = lambda: _auth_headers_for_url(
            url, "secret-test-key", accept="text/event-stream"
        )
        app._show_reply = lambda _answer, generation=None: None
        app._show_error = lambda _error, generation=None: None
        app._request_stream = MethodType(request_stream, app)
        app._request_blocking = MethodType(request_blocking, app)
        app._request_reply = MethodType(request_reply, app)
        # Extracted _request_reply may call _request_stream(..., generation=).
        orig_stream = app._request_stream

        def stream_with_optional_generation(base, payload, headers, generation=None):
            return orig_stream(base, payload, headers)

        app._request_stream = stream_with_optional_generation
        return app

    def test_public_http_chat_is_rejected_before_any_request(self):
        requests = FakeRequests()
        app = self._app("http://api.example.com", requests)

        app._request_reply("hello")

        self.assertEqual(requests.calls, [])

    def test_local_http_chat_stream_and_fallback_never_send_api_key(self):
        requests = FakeRequests()
        app = self._app("http://localhost:8000", requests)

        app._request_reply("hello")

        self.assertEqual([call[1] for call in requests.calls], [
            "http://localhost:8000/chat/stream",
            "http://localhost:8000/chat",
        ])
        self.assertEqual(len(requests.calls), 2)
        for _method, _url, kwargs in requests.calls:
            self.assertNotIn("X-Nexus-Api-Key", kwargs["headers"])

    def test_https_chat_keeps_api_key_for_authenticated_backend(self):
        requests = FakeRequests()
        app = self._app("https://api.example.com", requests)

        app._request_reply("hello")

        self.assertEqual(len(requests.calls), 2)
        for _method, _url, kwargs in requests.calls:
            self.assertEqual(kwargs["headers"].get("X-Nexus-Api-Key"), "secret-test-key")

    def test_public_http_backend_wake_is_rejected_before_get(self):
        requests = FakeRequests()
        namespace = {
            "_validate_api_base": _validate_api_base,
            "requests": requests,
            "Clock": FakeClock,
            "HEALTH_WAKE_TIMEOUT_SECONDS": 3,
        }
        wake = _extract_function("_wake_backend", namespace)
        app = SimpleNamespace(settings={"api_url": "http://api.example.com"})
        app._wake_backend = MethodType(wake, app)

        app._wake_backend()

        self.assertEqual(requests.calls, [])


if __name__ == "__main__":
    unittest.main()
