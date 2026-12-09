"""The active runtime mixin must send local memory and recalled chat snippets."""
import ast
import unittest
from pathlib import Path
from types import MethodType, SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")


class FakeResponse:
    status_code = 200

    @staticmethod
    def json():
        return {
            "reply": "Odpowiedź testowa",
            "models_used": ["fake"],
            "model_answers": [],
            "synthesis_model": "fake",
            "errors": [],
        }


class FakeRequests:
    def __init__(self):
        self.payload = None

    def post(self, _url, json=None, timeout=None):
        self.payload = json
        return FakeResponse()


class FakeClock:
    @staticmethod
    def schedule_once(_callback, _timeout):
        return None


def load_request_reply():
    tree = ast.parse(SOURCE)
    node = next(
        method
        for owner in ast.walk(tree)
        if isinstance(owner, ast.ClassDef)
        for method in owner.body
        if isinstance(method, ast.FunctionDef) and method.name == "_request_reply"
    )
    namespace = {
        "requests": FakeRequests(),
        "Clock": FakeClock,
        "DEFAULT_SETTINGS": {"personality": "Przyjazny"},
        "normalize_reply": lambda value: value,
        "is_usable_reply": lambda value: bool(value),
    }
    exec(
        compile(ast.Module(body=[node], type_ignores=[]), "nexus_ui/runtime_fixes.py", "exec"),
        namespace,
    )
    return namespace["_request_reply"], namespace["requests"]


class RuntimeMemoryIntegrationTests(unittest.TestCase):
    def test_active_runtime_sends_retrieved_memory_and_old_chat_context(self):
        request_reply, fake_requests = load_request_reply()
        app = SimpleNamespace(
            memory_store=SimpleNamespace(
                context_for=lambda _query, limit: ["Użytkownik rozwija NEXUS AI."]
            ),
            conversations=SimpleNamespace(
                context_for=lambda _query, limit, max_chars: "Wcześniejsza decyzja: pamięć ma być trwała."
            ),
            _show_reply=lambda *_args: None,
            _show_error=lambda *_args: None,
        )
        request_reply = MethodType(request_reply, app)
        request_reply(
            "Co pamiętasz?",
            [{"role": "user", "content": "Cześć"}],
            [],
            {
                "api_url": "https://example.test",
                "assistant_name": "NEXUS",
                "personality": "Przyjazny",
                "custom_instructions": "",
            },
        )
        self.assertEqual(fake_requests.payload["memory"], ["Użytkownik rozwija NEXUS AI."])
        self.assertIn("pamięć ma być trwała", fake_requests.payload["conversation_context"])


if __name__ == "__main__":
    unittest.main()
