"""SSE response cleanup and complete-response validation."""
import ast
import json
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
    def __init__(self, status, lines=()):
        self.status_code = status
        self.lines = list(lines)
        self.closed = False

    def close(self):
        self.closed = True

    def iter_lines(self, **_kwargs):
        return iter(self.lines)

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
    def _invoke(self, status, lines=()):
        response = FakeResponse(status, lines)
        namespace = {
            "requests": FakeRequests(response),
            "Clock": FakeClock,
            "json": json,
            "CHAT_TIMEOUT_SECONDS": 180,
        }
        exec(compile(ast.Module(body=[METHOD], type_ignores=[]), "phone/main.py", "exec"), namespace)
        harness = SimpleNamespace(
            _stream_response=None,
            _request_generation=1,
            _cancel_event=SimpleNamespace(is_set=lambda: False),
            chat_screen=SimpleNamespace(status_text=""),
            settings={"show_provenance": False},
            _last_provenance="",
            _begin_stream_bubble=lambda generation=None: None,
            _append_stream_delta=lambda _chunk, generation=None: None,
            _replace_stream_bubble=lambda _text, generation=None: None,
        )
        harness._request_stale = lambda generation: int(generation) != int(
            getattr(harness, "_request_generation", 0) or 0
        )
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

    def test_complete_final_event_returns_authoritative_reply(self):
        lines = [
            "event: status",
            'data: {"phase":"started","message":"start"}',
            "",
            "event: delta",
            'data: {"text":"Partial preview"}',
            "",
            "event: final",
            'data: {"reply":"Complete authoritative answer","models_used":[]}',
            "",
        ]
        response, method, harness = self._invoke(200, lines)
        answer = method(harness, "https://example.test", {}, {})
        self.assertEqual(answer, "Complete authoritative answer")
        self.assertTrue(response.closed)

    def test_eof_after_delta_without_final_is_rejected(self):
        lines = [
            "event: status",
            'data: {"phase":"started","message":"start"}',
            "",
            "event: delta",
            'data: {"text":"This is only a partial answer"}',
            "",
        ]
        response, method, harness = self._invoke(200, lines)
        with self.assertRaisesRegex(ValueError, "Odpowiedź mogła być niekompletna"):
            method(harness, "https://example.test", {}, {})
        self.assertTrue(response.closed)

    def test_empty_final_event_is_rejected(self):
        lines = [
            "event: final",
            'data: {"reply":"   "}',
            "",
        ]
        response, method, harness = self._invoke(200, lines)
        with self.assertRaisesRegex(ValueError, "bez treści odpowiedzi"):
            method(harness, "https://example.test", {}, {})
        self.assertTrue(response.closed)


if __name__ == "__main__":
    unittest.main()
