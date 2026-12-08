import asyncio
import json
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import ChatRequest, _chat_sse, app, get_nexus_core
from backend.security import _RATE_EVENTS
from nexus_core.engine import NexusCoreError


def parse_sse(body: str):
    events = []
    name = "message"
    data_lines = []
    for line in body.splitlines():
        if line == "":
            raw = "\n".join(data_lines)
            if raw:
                events.append((name, json.loads(raw)))
            name = "message"
            data_lines = []
            continue
        if line.startswith("event:"):
            name = line[6:].strip() or "message"
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        raw = "\n".join(data_lines)
        events.append((name, json.loads(raw)))
    return events


class FakeNexusCore:
    async def answer(self, question, *, context="", instructions="", quality="fast", cancel_event=None):
        return {
            "answer": "Streaming działa poprawnie w NEXUS.",
            "models_used": ["groq"],
            "model_answers": [{"model": "groq", "answer": "Streaming działa poprawnie w NEXUS."}],
            "synthesis_model": "groq",
            "errors": [{"model": "cloudflare", "error": "Bearer gsk_secretvalue123 failed"}],
        }


class BoomCore:
    async def answer(self, question, *, context="", instructions="", quality="fast", cancel_event=None):
        raise NexusCoreError("provider body gsk_supersecretvalue")


class CrashCore:
    async def answer(self, question, *, context="", instructions="", quality="fast", cancel_event=None):
        raise RuntimeError("unexpected crash http://internal.example/secret")


class LongCore:
    TEXT = ("Zażółć gęślą jaźń. " * 600).strip()

    async def answer(self, question, *, context="", instructions="", quality="fast", cancel_event=None):
        return {"answer": self.TEXT, "models_used": ["groq"], "model_answers": [], "errors": []}


class SlowCore:
    def __init__(self):
        self.started = asyncio.Event()
        self.cancelled = False
        self.cancel_event = None

    async def answer(self, question, *, context="", instructions="", quality="fast", cancel_event=None):
        self.cancel_event = cancel_event
        self.started.set()
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return {"answer": "nie powinno dojść do klienta"}


class DisconnectRequest:
    """Reports disconnect only after the chat task has entered answer()."""

    def __init__(self, slow):
        self.slow = slow

    async def is_disconnected(self):
        return self.slow.started.is_set()


class StreamingTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        self._env = patch.dict(
            os.environ,
            {
                "NEXUS_API_KEY": "",
                "NEXUS_RATE_LIMIT_PER_MINUTE": "30",
                "NEXUS_TRUST_PROXY": "",
            },
            clear=False,
        )
        self._env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._env.stop()
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()

    def test_chat_stream_event_order_and_redacted_final(self):
        with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
            with self.client.stream("POST", "/chat/stream", json={"message": "Cześć"}) as response:
                self.assertEqual(response.status_code, 200)
                self.assertIn("text/event-stream", response.headers["content-type"])
                body = "".join(response.iter_text())
        events = parse_sse(body)
        names = [name for name, _payload in events]
        self.assertEqual(names[0], "status")
        self.assertIn("delta", names)
        self.assertEqual(names[-1], "final")
        self.assertLess(names.index("delta"), names.index("final"))
        self.assertNotIn("error", names)
        deltas = "".join(payload["text"] for name, payload in events if name == "delta")
        final = events[-1][1]
        self.assertEqual(deltas, "Streaming działa poprawnie w NEXUS.")
        self.assertEqual(final["reply"], deltas)
        self.assertNotIn("gsk_secretvalue123", body)
        self.assertIn("[REDACTED]", body)

    def test_stream_error_is_generic_and_has_no_final(self):
        with patch("backend.app.get_nexus_core", return_value=BoomCore()):
            with self.client.stream("POST", "/chat/stream", json={"message": "Cześć"}) as response:
                body = "".join(response.iter_text())
        events = parse_sse(body)
        names = [name for name, _payload in events]
        self.assertIn("error", names)
        self.assertNotIn("final", names)
        self.assertNotIn("gsk_supersecretvalue", body)
        error = next(payload for name, payload in events if name == "error")
        self.assertEqual(error["status_code"], 502)
        self.assertNotIn("gsk_", error["detail"])

    def test_unexpected_exception_ends_stream_with_error_event(self):
        with patch("backend.app.get_nexus_core", return_value=CrashCore()):
            with self.client.stream("POST", "/chat/stream", json={"message": "Opowiedz coś"}) as response:
                self.assertEqual(response.status_code, 200)
                body = "".join(response.iter_text())
        events = parse_sse(body)
        names = [name for name, _payload in events]
        self.assertEqual(names[-1], "error")
        self.assertNotIn("final", names)
        self.assertEqual(events[-1][1]["status_code"], 500)
        self.assertNotIn("internal.example", body)

    def test_long_polish_answer_streams_completely(self):
        with patch("backend.app.get_nexus_core", return_value=LongCore()):
            with self.client.stream("POST", "/chat/stream", json={"message": "Napisz esej"}) as response:
                body = "".join(response.iter_text())
        events = parse_sse(body)
        deltas = "".join(payload["text"] for name, payload in events if name == "delta")
        self.assertEqual(deltas, LongCore.TEXT)
        self.assertEqual(events[-1][0], "final")
        self.assertEqual(events[-1][1]["reply"], LongCore.TEXT)

    def test_stream_requires_api_key_when_configured(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "secret-key"}, clear=False):
            rejected = self.client.post(
                "/chat/stream",
                json={"message": "ping"},
                headers={"X-Nexus-Api-Key": "wrong"},
            )
            with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
                accepted = self.client.post(
                    "/chat/stream",
                    json={"message": "ping"},
                    headers={"X-Nexus-Api-Key": "secret-key"},
                )
        self.assertEqual(rejected.status_code, 401)
        self.assertNotIn("secret-key", rejected.text)
        self.assertEqual(accepted.status_code, 200)
        self.assertIn("event: final", accepted.text)

    def test_stream_rate_limit_returns_429(self):
        with patch.dict(os.environ, {"NEXUS_RATE_LIMIT_PER_MINUTE": "1", "NEXUS_API_KEY": ""}, clear=False):
            with patch("backend.app.get_nexus_core", return_value=FakeNexusCore()):
                first = self.client.post("/chat/stream", json={"message": "one"})
                second = self.client.post("/chat/stream", json={"message": "two"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)

    def test_capabilities_reports_stream(self):
        payload = self.client.get("/capabilities").json()
        self.assertIs(payload["stream"], True)
        self.assertTrue(payload["chat"])
        self.assertFalse(payload["ghost_hand"])

    def test_disconnect_cancels_chat_task(self):
        slow = SlowCore()

        async def run():
            chunks = []
            with patch("backend.app.get_nexus_core", return_value=slow):
                async for chunk in _chat_sse(ChatRequest(message="Cześć"), DisconnectRequest(slow)):
                    chunks.append(chunk)
            return "".join(chunks)

        body = asyncio.run(run())
        self.assertTrue(slow.cancelled)
        self.assertIsNotNone(slow.cancel_event)
        self.assertTrue(slow.cancel_event.is_set())
        self.assertIn("event: status", body)
        self.assertNotIn("event: final", body)
        self.assertNotIn("nie powinno dojść", body)


if __name__ == "__main__":
    unittest.main()
