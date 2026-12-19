"""0.4.1 port: streaming (/chat/stream SSE), Stop, Markdown, multi_brain -> quality."""
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nexus_ui.chat_stream import (
    StreamCancelled,
    StreamError,
    answer_quality,
    build_chat_payload,
    compose_instructions,
    consume_chat_stream,
    iter_sse_events,
)
from nexus_ui.text_format import format_chat_text

ROOT = Path(__file__).resolve().parents[1]

try:  # CI's unittest job installs only backend requirements (no Kivy).
    import kivy  # noqa: F401

    HAVE_KIVY = True
except ImportError:
    HAVE_KIVY = False


def sse(event, data):
    return ["event: " + event, "data: " + json.dumps(data, ensure_ascii=False), ""]


def stream_lines(*events):
    out = []
    for event, data in events:
        out += sse(event, data)
    return out


class SseParsingTests(unittest.TestCase):
    def test_events_in_order_and_bad_json_skipped(self):
        lines = stream_lines(("status", {"phase": "started"}), ("delta", {"text": "Cześć"}))
        lines += ["event: delta", "data: {broken", "", ": keep-alive comment", ""]
        lines += sse("final", {"reply": "Cześć!"})
        events = list(iter_sse_events(lines))
        self.assertEqual([e for e, _ in events], ["status", "delta", "final"])
        self.assertEqual(events[1][1]["text"], "Cześć")

    def test_bytes_and_crlf(self):
        lines = [b"event: delta\r", b'data: {"text": "a"}\r', b""]
        self.assertEqual(list(iter_sse_events(lines)), [("delta", {"text": "a"})])

    def test_consume_returns_final_and_streams_deltas(self):
        deltas, statuses = [], []
        final = consume_chat_stream(
            stream_lines(
                ("status", {"phase": "providers", "message": "Hedged"}),
                ("delta", {"text": "Ala "}),
                ("delta", {"text": "ma kota"}),
                ("final", {"reply": "Ala ma kota", "models_used": ["groq"]}),
            ),
            on_status=lambda m, _o: statuses.append(m),
            on_delta=deltas.append,
        )
        self.assertEqual("".join(deltas), "Ala ma kota")
        self.assertEqual(final["models_used"], ["groq"])
        self.assertEqual(statuses, ["Hedged"])

    def test_missing_final_is_an_error_not_a_success(self):
        with self.assertRaises(StreamError):
            consume_chat_stream(stream_lines(("delta", {"text": "pół odp"})))

    def test_error_event_raises_with_detail(self):
        with self.assertRaisesRegex(StreamError, "limit"):
            consume_chat_stream(stream_lines(("error", {"status_code": 502, "detail": "limit 429"})))

    def test_empty_final_is_error(self):
        with self.assertRaises(StreamError):
            consume_chat_stream(stream_lines(("final", {"reply": "  "})))

    def test_cancel_stops_consuming(self):
        event = threading.Event()
        seen = []

        def lines():
            yield from sse("delta", {"text": "a"})
            event.set()
            yield from sse("delta", {"text": "b"})
            yield from sse("final", {"reply": "ab"})

        with self.assertRaises(StreamCancelled):
            consume_chat_stream(lines(), on_delta=seen.append, cancel_event=event)
        self.assertEqual(seen, ["a"])


class PayloadTests(unittest.TestCase):
    def test_multi_brain_maps_to_backend_quality(self):
        self.assertEqual(answer_quality({"multi_brain": True}), "precise")
        self.assertEqual(answer_quality({"multi_brain": False}), "fast")
        self.assertEqual(answer_quality({}), "fast")
        payload = build_chat_payload("hej", [], [], {"multi_brain": True})
        self.assertEqual(payload["quality"], "precise")
        self.assertTrue(payload["multi_brain"])

    def test_payload_matches_backend_chat_request(self):
        history = [
            {"role": "user", "content": "a"},
            {"role": "assistant", "content": "b", "provenance": "x"},
            {"role": "system", "content": "nope"},
            {"role": "user", "content": "pytanie"},
        ]
        p = build_chat_payload("pytanie", history, ["Mam psa Burka"], {"assistant_name": "NEXUS"})
        self.assertEqual(p["message"], "pytanie")
        # Current turn travels in "message", not twice in history; client-only keys stripped.
        self.assertEqual(p["history"], [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}])
        self.assertIn("Mam psa Burka", p["custom_instructions"])
        for key in ("assistant_name", "personality", "custom_instructions", "quality"):
            self.assertIn(key, p)

    def test_clean_history_drops_attach_note_duplicate(self):
        from nexus_ui.chat_stream import clean_history

        history = [
            {"role": "user", "content": "wcześniej"},
            {"role": "assistant", "content": "ok"},
            {"role": "user", "content": "przeanalizuj\n[notatka.pdf]"},
        ]
        cleaned = clean_history(history, "przeanalizuj\n[notatka.pdf]")
        self.assertEqual(
            cleaned,
            [
                {"role": "user", "content": "wcześniej"},
                {"role": "assistant", "content": "ok"},
            ],
        )
        # Bare message still strips history that added a filename note.
        cleaned = clean_history(history, "przeanalizuj")
        self.assertEqual(
            cleaned,
            [
                {"role": "user", "content": "wcześniej"},
                {"role": "assistant", "content": "ok"},
            ],
        )

    def test_instructions_fold_length_and_stay_under_backend_limit(self):
        text = compose_instructions(
            {"custom_instructions": "x" * 1500, "thinking_mode": "fast"}, ["fakt " * 40] * 50
        )
        self.assertLessEqual(len(text), 2000)
        self.assertIn("krótko", text)
        self.assertEqual(compose_instructions({}, []), "")


class MarkdownTests(unittest.TestCase):
    def test_headings_code_and_rules(self):
        out = format_chat_text("# Plan\nUżyj `pip install`\n```\nx = [1]\n    y\n```\n---")
        self.assertIn("[b]Plan[/b]", out)
        self.assertIn("[font=RobotoMono-Regular]", out)
        self.assertIn("&bl;1&br;", out)
        self.assertIn("    y", out)  # code indentation kept
        self.assertNotIn("```", out)
        self.assertNotIn("# Plan", out)

    def test_unclosed_fence_while_streaming_is_code(self):
        out = format_chat_text("```python\nprint(1)")
        self.assertIn("[font=RobotoMono-Regular]", out)
        self.assertIn("print(1)", out)


class FakeEntry:
    def __init__(self, text, role):
        self.content = text
        self.role = role
        self.streaming = False
        self.history_index = -1


class FakeMessages:
    def __init__(self):
        self.children = []

    def remove_widget(self, widget):
        self.children.remove(widget)


class FakeApp:
    """Just enough of NexusApp to drive RuntimeFixesMixin's streaming methods."""

    def __init__(self):
        from nexus_ui.runtime_fixes import RuntimeFixesMixin

        self.mixin = RuntimeFixesMixin
        self.history = [{"role": "user", "content": "pytanie"}]
        self.memory = []
        self.settings = {}
        self.persisted = 0
        self.request_in_progress = False
        self.last_model_report = {"models_used": []}
        self.messages = FakeMessages()
        self.chat_screen = SimpleNamespace(
            status_text="", generating=False,
            ids=SimpleNamespace(messages=self.messages, scroll=SimpleNamespace(scroll_y=1), get=lambda _k: None),
        )

    def __getattr__(self, name):
        attr = getattr(self.mixin, name)
        return attr.__get__(self, type(self))

    def add_bubble(self, text, role):
        entry = FakeEntry(text, role)
        self.messages.children.append(entry)
        return entry

    def persist(self):
        self.persisted += 1


class FakeResponse:
    status_code = 200

    def __init__(self, lines):
        self._lines = lines
        self.closed = False

    def iter_lines(self, decode_unicode=True, chunk_size=1):
        return iter(self._lines)

    def close(self):
        self.closed = True


def run_now(callback, _timeout=0):
    callback(0)


@unittest.skipUnless(HAVE_KIVY, "Kivy not installed")
class StreamingFlowTests(unittest.TestCase):
    def _start(self, app):
        app._cancel_event = threading.Event()
        app._stream_entry = None
        app._stream_text = ""
        app._stream_response = None
        app._request_token = 7
        app._set_generating(True)

    @patch("nexus_ui.runtime_fixes.Clock.schedule_once", side_effect=run_now)
    def test_stream_paints_deltas_then_saves_final(self, _clock):
        app = FakeApp()
        self._start(app)
        response = FakeResponse(stream_lines(
            ("status", {"phase": "winner", "models_used": ["groq-llama"]}),
            ("delta", {"text": "**Ala** "}),
            ("delta", {"text": "ma kota"}),
            ("final", {"reply": "**Ala** ma kota", "models_used": ["groq-llama"]}),
        ))
        with patch("nexus_ui.runtime_fixes.requests.post", return_value=response) as post:
            app._request_reply("pytanie", list(app.history), [], {"api_url": "https://x.example", "multi_brain": True},
                               [], app._cancel_event, 7)
        url = post.call_args[0][0]
        self.assertTrue(url.endswith("/chat/stream"))
        self.assertEqual(post.call_args[1]["json"]["quality"], "precise")
        self.assertEqual(len(app.messages.children), 1)
        entry = app.messages.children[0]
        self.assertEqual(entry.content, "**Ala** ma kota")
        self.assertFalse(entry.streaming)
        self.assertEqual(app.history[-1], {"role": "assistant", "content": "**Ala** ma kota"})
        self.assertFalse(app.request_in_progress)
        self.assertFalse(app.chat_screen.generating)
        self.assertTrue(response.closed)

    @patch("nexus_ui.runtime_fixes.Clock.schedule_once", side_effect=run_now)
    def test_stop_keeps_partial_text_and_ignores_late_final(self, _clock):
        app = FakeApp()
        self._start(app)
        self.assertTrue(app.chat_screen.generating)  # send button shows Stop
        app._append_stream_delta("Częściowa ", 7)
        app._append_stream_delta("odpowiedź", 7)
        app.cancel_generation()
        self.assertEqual(app.history[-1]["content"], "Częściowa odpowiedź")
        self.assertEqual(app.chat_screen.status_text, "Zatrzymano")
        self.assertFalse(app.request_in_progress)
        before = list(app.history)
        app._show_reply("pełna odpowiedź", {}, 7)  # arrives after Stop
        self.assertEqual(app.history, before)

    @patch("nexus_ui.runtime_fixes.Clock.schedule_once", side_effect=run_now)
    def test_stop_before_first_token_removes_placeholder(self, _clock):
        app = FakeApp()
        self._start(app)
        app._begin_stream_entry(7)
        self.assertEqual(len(app.messages.children), 1)
        app.cancel_generation()
        self.assertEqual(app.messages.children, [])
        self.assertEqual(app.history[-1]["role"], "user")

    @patch("nexus_ui.runtime_fixes.Clock.schedule_once", side_effect=run_now)
    def test_falls_back_to_classic_chat_when_stream_missing(self, _clock):
        app = FakeApp()
        self._start(app)
        missing = FakeResponse([])
        missing.status_code = 404
        classic = SimpleNamespace(status_code=200, json=lambda: {"reply": "Odpowiedź z /chat", "models_used": ["m"]})
        with patch("nexus_ui.runtime_fixes.requests.post", side_effect=[missing, classic]) as post:
            app._request_reply("pytanie", list(app.history), [], {"api_url": "https://x.example"}, [],
                               app._cancel_event, 7)
        self.assertTrue(post.call_args_list[1][0][0].endswith("/chat"))
        self.assertEqual(app.history[-1]["content"], "Odpowiedź z /chat")

    @patch("nexus_ui.runtime_fixes.Clock.schedule_once", side_effect=run_now)
    def test_stream_without_final_is_shown_as_error(self, _clock):
        app = FakeApp()
        self._start(app)
        response = FakeResponse(stream_lines(("delta", {"text": "urwane"})))
        with patch("nexus_ui.runtime_fixes.requests.post", return_value=response):
            app._request_reply("pytanie", list(app.history), [], {"api_url": "https://x.example"}, [],
                               app._cancel_event, 7)
        self.assertIn("Błąd", app.chat_screen.status_text)
        self.assertEqual(app.history[-1]["role"], "user")
        self.assertFalse(app.request_in_progress)

    def test_local_commands_answer_without_network(self):
        import tempfile

        from nexus_ui.notes_store import NotesStore

        app = FakeApp()
        app.history = []
        field = SimpleNamespace(text="")
        app.chat_screen.ids.message_input = field
        with tempfile.TemporaryDirectory() as tmp:
            app.notes_store = NotesStore(Path(tmp) / "n.json")
            with patch("nexus_ui.runtime_fixes.Clock.schedule_once"), \
                    patch("nexus_ui.runtime_fixes.requests.post") as post:
                self.assertTrue(app._try_local("zanotuj kup chleb"))
                self.assertTrue(app._try_local("oblicz 2+2*3"))
                self.assertTrue(app._try_local("pinezka mam psa Burka"))
                self.assertFalse(app._try_local("napisz wiersz o morzu"))
            post.assert_not_called()
        self.assertIn("kup chleb", app.history[1]["content"])
        self.assertIn("8", app.history[3]["content"])
        self.assertIn("mam psa Burka", app.memory)


class SourceContractTests(unittest.TestCase):
    def test_kv_has_stop_markup_and_share(self):
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        self.assertIn("app.send_or_stop()", kv)
        self.assertIn('"stop" if root.stop_mode else "arrow_up"', kv)
        self.assertIn("markup: True", kv)
        self.assertIn("text: root.display", kv)
        self.assertIn("app.share_text(root.content)", kv)
        # v6 design kept: no chat bubbles (no rounded background behind ChatEntry text).
        entry = kv[kv.index("<ChatEntry>:"):kv.index("# ---------- Shared icon widgets")]
        self.assertNotIn("RoundedRectangle", entry)

    def test_main_installs_streaming_methods(self):
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        for name in ("send_or_stop", "cancel_generation", "_request_stream", "_append_stream_delta",
                     "_try_local", "share_text", "_show_reply", "_show_error"):
            self.assertIn('"{}"'.format(name), main)

    def test_emulator_smoke_markers_exist(self):
        """scripts/emulator_ui_smoke.py waits for these logcat markers."""
        src = "\n".join(
            (ROOT / "nexus_ui" / name).read_text(encoding="utf-8")
            for name in ("app_base.py", "runtime_fixes.py", "app.py")
        )
        for marker in (
            "NEXUS_UI_READY screen=chat",
            "NEXUS_SCREEN_",
            "NEXUS_DRAWER_OPEN",
            "NEXUS_DRAWER_CLOSED",
            "NEXUS_MESSAGE_DISPATCHED",
            "NEXUS_LOCAL_REPLY_COMPLETE",
            "NEXUS_REMOTE_REPLY_COMPLETE chars={} test_token={}",
            "NEXUS_NEW_CONVERSATION",
            "smoke_flag",
            "smoke_inbox.txt",
        ):
            self.assertIn(marker, src)
        smoke = (ROOT / "scripts" / "emulator_ui_smoke.py").read_text(encoding="utf-8")
        for marker in ("NEXUS_DRAWER_OPEN", "NEXUS_SCREEN_SETTINGS", "NEXUS_NEW_CONVERSATION"):
            self.assertIn(marker, smoke)

    def test_version_supersedes_main(self):
        spec = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        self.assertIn("version = 0.4.2", spec)
        self.assertIn("package.domain = app.nexusai", spec)
        self.assertIn("package.name = nexusai", spec)
        from nexus_ui import __version__
        self.assertEqual(__version__, "0.4.2")


if __name__ == "__main__":
    unittest.main()
