"""SSE response cleanup on fallback and HTTP errors."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "phone" / "main.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)
APP_CLASS = next(
    node for node in TREE.body
    if isinstance(node, ast.ClassDef)
    and any(isinstance(item, ast.FunctionDef) and item.name == "_request_stream" for item in node.body)
)
METHOD = next(item for item in APP_CLASS.body if isinstance(item, ast.FunctionDef) and item.name == "_request_stream")


class FakeHTTPError(Exception):
    pass


class FakeResponse:
    def __init__(self, status):
        self.status_code = status
        self.closed = False

    def close(self):
        self.closed = True

    def raise_for_status(self):
        if self.status_code >= 400:
            raise FakeHTTPError("HTTP {}".format(self.status_code))


class FakeRequests:
    RequestException = Exception

    def __init__(self, response):
        self.response = response

    def post(self, *_args, **_kwargs):
        return self.response


class FakeClock:
    @staticmethod
    def schedule_once(*_args, **_kwargs):
        return None


class StreamResponseCleanupTests(unittest.TestCase):
    def _invoke(self, status):
        response = FakeResponse(status)
        namespace = {
            "requests": FakeRequests(response),
            "Clock": FakeClock,
            "json": __import__("json"),
            "CHAT_TIMEOUT_SECONDS": 180,
        }
        exec(compile(ast.Module(body=[METHOD], type_ignores=[]), "phone/main.py", "exec"), namespace)
        harness = SimpleNamespace(_stream_response=None)
        return response, namespace["_request_stream"], harness

    def test_404_and_405_fallback_close_response(self):
        for status in (404, 405):
            response, method, harness = self._invoke(status)
            self.assertIsNone(method(harness, "https://example.test", {}, {}))
            self.assertTrue(response.closed, "HTTP {} response was not closed".format(status))

    def test_http_errors_close_response_before_propagating(self):
        for status in (400, 500):
            response, method, harness = self._invoke(status)
            with self.assertRaises(FakeHTTPError):
                method(harness, "https://example.test", {}, {})
            self.assertTrue(response.closed, "HTTP {} response was not closed".format(status))


if __name__ == "__main__":
    unittest.main()
