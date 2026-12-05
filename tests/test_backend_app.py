import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlparse

from fastapi import HTTPException
from pydantic import ValidationError

from backend.app import (
    ChatRequest,
    _is_ghost_hand_intent,
    _core_status,
    chat,
    available_models,
    health,
    sanitize_provider_error_for_log,
    write_provider_diagnostic,
)
from backend.core import build_instructions
from nexus_core.engine import NexusCore, NexusCoreError


class FakeNexusCore:
    def __init__(self, provider_count=2):
        self.call = None
        self.providers = [
            SimpleNamespace(
                name="p{}".format(i),
                model="model-{}".format(i),
                base_url="https://openrouter.ai/api/v1",
                api_key="SECRET_SHOULD_NOT_LEAK_{}".format(i),
                supports_vision=False,
                free_tier_only=True,
            )
            for i in range(provider_count)
        ]
        self.skipped = []

    def list_models(self):
        """Match NexusCore.list_models public contract (no secrets)."""
        out = []
        for provider in self.providers:
            host = (urlparse(getattr(provider, "base_url", "") or "").hostname or "configured")
            out.append(
                {
                    "id": provider.name,
                    "name": provider.name,
                    "model": getattr(provider, "model", provider.name),
                    "provider": host,
                    "supports_vision": bool(getattr(provider, "supports_vision", False)),
                    "free_tier_only": bool(getattr(provider, "free_tier_only", True)),
                }
            )
        return out

    async def answer(
        self, question, *, context="", instructions="",
        preferred_model="auto", response_length="balanced",
        user_content_override=None, multi_brain=False,
    ):
        self.call = {
            "question": question,
            "context": context,
            "instructions": instructions,
            "preferred_model": preferred_model,
            "response_length": response_length,
            "user_content_override": user_content_override,
        }
        return {
            "answer": "Jedna końcowa odpowiedź",
            "models_used": ["groq", "cloudflare"],
            "model_answers": [
                {"model": "groq", "answer": "Odpowiedź Groq"},
                {"model": "cloudflare", "answer": "Odpowiedź Cloudflare"},
            ],
            "synthesis_model": "groq",
            "errors": [],
        }


class BackendAppTests(unittest.TestCase):
    def test_ghost_hand_intent_requires_explicit_confirmation_syntax(self):
        self.assertFalse(_is_ghost_hand_intent("Przygotuj podsumowanie potwierdzonego planu 9188d18d65b1"))
        self.assertFalse(_is_ghost_hand_intent("Czy możesz potwierdzić, że to działa?"))
        self.assertTrue(_is_ghost_hand_intent("potwierdź plan_id: 9188d18d65b1"))
        self.assertTrue(_is_ghost_hand_intent("confirm plan_id: 9188d18d65b1"))

    def test_ghost_hand_intent_detects_repair_requests(self):
        self.assertTrue(_is_ghost_hand_intent("Mam błąd w aplikacji"))
        self.assertTrue(_is_ghost_hand_intent("Nexus się wywala"))
        self.assertFalse(_is_ghost_hand_intent("Opowiedz mi o planie naprawy miasta"))

    def test_ghost_hand_intent_detects_feature_requests_without_capturing_normal_chat(self):
        self.assertTrue(_is_ghost_hand_intent("NEXUS, dodaj funkcję eksportu rozmów"))
        self.assertTrue(_is_ghost_hand_intent("Zaimplementuj moduł automatycznej naprawy"))
        self.assertFalse(_is_ghost_hand_intent("Dodaj mleko do listy zakupów"))
        self.assertFalse(_is_ghost_hand_intent("Czy możesz potwierdzić, że to działa?"))

    def test_chat_request_trims_message_and_rejects_whitespace_only(self):
        self.assertEqual(ChatRequest(message="  hello  ").message, "hello")
        with self.assertRaises(ValidationError):
            ChatRequest(message="   ")

    def test_chat_passes_history_personality_and_current_question_to_core(self):
        fake = FakeNexusCore()
        body = ChatRequest(
            message="Co dalej?",
            history=[
                {"role": "user", "content": "Cześć"},
                {"role": "assistant", "content": "Hej"},
                {"role": "user", "content": "Co dalej?"},
            ],
            assistant_name="NEXUS",
            personality="Spokojny i konkretny",
            custom_instructions="Bez lania wody",
        )

        with patch("backend.app.get_nexus_core", return_value=fake):
            response = asyncio.run(chat(body))

        self.assertEqual(response.reply, "Jedna końcowa odpowiedź")
        self.assertEqual(response.models_used, ["groq", "cloudflare"])
        self.assertEqual(len(response.model_answers), 2)
        self.assertEqual(response.synthesis_model, "groq")
        self.assertEqual(fake.call["question"], "Co dalej?")
        self.assertIn("user: Cześć", fake.call["context"])
        self.assertIn("assistant: Hej", fake.call["context"])
        self.assertNotIn("Co dalej?", fake.call["context"])
        self.assertIn("Spokojny i konkretny", fake.call["instructions"])
        self.assertIn("Bez lania wody", fake.call["instructions"])
        self.assertIsNotNone(fake.call["user_content_override"])

    def test_memory_is_passed_as_context_and_not_as_instructions(self):
        fake = FakeNexusCore()
        body = ChatRequest(
            message="Co pamiętasz?",
            memory=["Użytkownik lubi konkretne odpowiedzi", "Mieszka w Polsce"],
        )

        with patch("backend.app.get_nexus_core", return_value=fake):
            asyncio.run(chat(body))

        self.assertIn("Użytkownik lubi konkretne odpowiedzi", fake.call["context"])
        self.assertIn("Mieszka w Polsce", fake.call["context"])
        self.assertIn("traktuj jako dane kontekstowe", fake.call["context"])
        self.assertNotIn("Użytkownik lubi konkretne odpowiedzi", fake.call["instructions"])

    def test_memory_is_trimmed_and_empty_entries_are_ignored(self):
        fake = FakeNexusCore()
        body = ChatRequest(
            message="Test",
            memory=["  ważna informacja  ", "", "x" * 700],
        )

        with patch("backend.app.get_nexus_core", return_value=fake):
            asyncio.run(chat(body))

        self.assertIn("ważna informacja", fake.call["context"])
        self.assertNotIn("\n- \n", fake.call["context"])
        self.assertLessEqual(len(fake.call["context"]), 16000)

    def test_chat_passes_model_and_response_length_preferences(self):
        fake = FakeNexusCore()
        body = ChatRequest(
            message="Wyjaśnij dokładnie ten temat",
            preferred_model="p1",
            response_length="detailed",
        )
        with patch("backend.app.get_nexus_core", return_value=fake):
            response = asyncio.run(chat(body))
        self.assertEqual(response.reply, "Jedna końcowa odpowiedź")
        self.assertEqual(fake.call["preferred_model"], "p1")
        self.assertEqual(fake.call["response_length"], "detailed")
        self.assertIn("ODPOWIEDZI ROZWINIĘTE", fake.call["instructions"])

    def test_chat_rejects_model_not_configured_on_server(self):
        fake = FakeNexusCore()
        body = ChatRequest(message="Test", preferred_model="unknown-model")
        with patch("backend.app.get_nexus_core", return_value=fake):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(chat(body))
        self.assertEqual(error.exception.status_code, 400)
        self.assertIn("nie jest dostępny", error.exception.detail)

    def test_available_models_exposes_only_configured_public_identifiers(self):
        fake = FakeNexusCore()
        fake.providers = [
            SimpleNamespace(
                name="openrouter-free",
                model="openrouter/free",
                base_url="https://openrouter.ai/api/v1",
                api_key="DO_NOT_EXPOSE",
                supports_vision=False,
                free_tier_only=True,
            )
        ]
        fake.skipped = [
            {
                "name": "openai",
                "reason": "missing_api_key",
                "api_key_env": "OPENAI_API_KEY",
            }
        ]
        with patch("backend.app.get_nexus_core", return_value=fake):
            payload = available_models()
        self.assertTrue(payload["ready"])
        self.assertEqual(len(payload["models"]), 1)
        model_entry = payload["models"][0]
        self.assertEqual(model_entry["id"], "openrouter-free")
        self.assertEqual(model_entry["model"], "openrouter/free")
        self.assertEqual(model_entry["provider"], "openrouter.ai")
        self.assertNotIn("api_key", model_entry)
        self.assertNotIn("DO_NOT_EXPOSE", str(payload))
        self.assertNotIn("DO_NOT_EXPOSE", str(model_entry))
        self.assertEqual(payload["skipped"][0]["api_key_env"], "OPENAI_API_KEY")
        self.assertEqual(payload["skipped"][0]["reason"], "missing_api_key")
        self.assertNotIn("DO_NOT_EXPOSE", str(payload["skipped"]))

    def test_chat_request_validates_response_length(self):
        with self.assertRaises(ValidationError):
            ChatRequest(message="Test", response_length="huge")

    def test_missing_free_model_configuration_returns_503(self):
        body = ChatRequest(message="Test")
        with patch("backend.app.get_nexus_core", side_effect=ValueError("not configured")):
            with self.assertRaises(HTTPException) as error:
                asyncio.run(chat(body))
        self.assertEqual(error.exception.status_code, 503)

    def test_nexus_core_error_returns_generic_502_and_logs_sanitized_cause(self):
        """Public 502 stays generic; logs keep status without secrets.

        Multi-model contract: detail mentions 'modeli NEXUS CORE' (not only free).
        """
        body = ChatRequest(message="Test")
        raw = (
            "All models failed: openrouter-free returned HTTP 401: "
            "{\"error\":{\"message\":\"Bearer sk-secretKEY1234567890 invalid\"}}"
        )

        class FailingCore:
            providers = [SimpleNamespace(name="openrouter-free")]

            async def answer(
                self, question, *, context="", instructions="",
                preferred_model="auto", response_length="balanced",
                user_content_override=None, multi_brain=False,
            ):
                raise NexusCoreError(raw)

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "provider_diagnostics.log"
            with patch.dict(os.environ, {"NEXUS_DIAGNOSTICS_LOG": str(log_path)}):
                with patch("backend.app.get_nexus_core", return_value=FailingCore()):
                    with self.assertLogs("nexus.backend", level="WARNING") as captured:
                        with self.assertRaises(HTTPException) as error:
                            asyncio.run(chat(body))

            self.assertEqual(error.exception.status_code, 502)
            self.assertEqual(
                error.exception.detail,
                "Nie udało się uzyskać odpowiedzi z modeli NEXUS CORE.",
            )
            self.assertNotIn("401", str(error.exception.detail))
            self.assertNotIn("sk-secret", str(error.exception.detail))
            self.assertNotIn("darmowych", str(error.exception.detail))

            log_blob = " ".join(captured.output)
            self.assertIn("HTTP 401", log_blob)
            self.assertIn("[REDACTED]", log_blob)
            self.assertNotIn("sk-secretKEY1234567890", log_blob)

            file_text = log_path.read_text(encoding="utf-8")
            self.assertIn("HTTP 401", file_text)
            self.assertIn("openrouter-free", file_text)
            self.assertIn("[REDACTED]", file_text)
            self.assertNotIn("sk-secretKEY1234567890", file_text)

    def test_write_provider_diagnostic_appends_sanitized_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "provider_diagnostics.log"
            with patch.dict(os.environ, {"NEXUS_DIAGNOSTICS_LOG": str(log_path)}):
                write_provider_diagnostic("openrouter-free returned HTTP 429: rate limited")
                write_provider_diagnostic("Bearer sk-should-not-appear-if-sanitized-upstream")
            text = log_path.read_text(encoding="utf-8")
            self.assertIn("HTTP 429", text)
            self.assertEqual(text.count("\n"), 2)

    def test_sanitize_provider_error_redacts_secrets_and_truncates(self):
        dirty = (
            "provider returned HTTP 429: Bearer sk-abcdefghijklmnopqrstuvwxyz "
            + ("x" * 500)
        )
        clean = sanitize_provider_error_for_log(dirty, max_len=120)
        self.assertIn("[REDACTED]", clean)
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz", clean)
        self.assertNotIn("Bearer sk-", clean)
        self.assertLessEqual(len(clean), 120)
        self.assertTrue(clean.endswith("...") or len(clean) < 120)

    def test_sanitize_provider_error_redacts_standalone_provider_tokens(self):
        dirty = (
            "keys sk-abcdefghijklmnopqrstuvwxyz "
            "or-v1-abcdefghijklmnopqrstuvwxyz "
            "gsk_abcdefghijklmnopqrstuvwxyz"
        )
        clean = sanitize_provider_error_for_log(dirty)
        self.assertIn("[REDACTED]", clean)
        self.assertNotIn("sk-abcdefghijklmnopqrstuvwxyz", clean)
        self.assertNotIn("or-v1-abcdefghijklmnopqrstuvwxyz", clean)
        self.assertNotIn("gsk_abcdefghijklmnopqrstuvwxyz", clean)
        self.assertNotIn("sk-abcdefgh", clean)
        self.assertNotIn("or-v1-abcdefgh", clean)
        self.assertNotIn("gsk_abcdefgh", clean)

    def test_sanitize_provider_error_keeps_http_status_from_engine(self):
        msg = 'openrouter-free returned HTTP 429: {"error":{"message":"Rate limit"}}'
        clean = sanitize_provider_error_for_log(msg)
        self.assertIn("HTTP 429", clean)
        self.assertIn("openrouter-free", clean)
        self.assertIn("Rate limit", clean)

    def test_health_returns_exactly_minimal_public_fields(self):
        """Publiczny /health zwraca WYŁĄCZNIE trzy pola techniczne.

        Kontrakt: `/health` jest endpointem BEZ autoryzacji, więc nie może
        ujawniać gotowości rdzenia, liczby providerów ani stanu silnika DEV.
        Dane operacyjne są dostępne pod chronionym `/dev/status`.
        """
        fake = FakeNexusCore(provider_count=2)
        with patch("backend.app.get_nexus_core", return_value=fake):
            payload = health()
        self.assertEqual(set(payload.keys()), {"status", "service", "api_version"})
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["service"], "nexus-ai")
        for forbidden in (
            "engine",
            "core_ready",
            "providers_configured",
            "provider_count",
            "skipped_count",
            "dev_engine_ready",
            "git_branch",
            "ghost_hand_enabled",
        ):
            self.assertNotIn(forbidden, payload, "wyciek pola do /health: " + forbidden)

    def test_health_stays_ok_when_core_cannot_start(self):
        """Brak modeli nie może psuć publicznego health-checku."""
        with patch("backend.app.get_nexus_core", side_effect=ValueError("bad env")):
            payload = health()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(set(payload.keys()), {"status", "service", "api_version"})

    def test_core_status_never_exposes_secrets(self):
        with patch("backend.app.get_nexus_core", side_effect=ValueError("x")):
            payload = _core_status()
        dumped = str(payload).lower()
        for forbidden in ("bearer", "api_key", "secret", "token="):
            self.assertNotIn(forbidden, dumped)

    def test_identity_explains_creator_context_and_answers_directly(self):
        instructions = build_instructions("NEXUS", "Przyjazny", "")
        for phrase in (
            "twórcę rozwijającego NEXUS-a",
            "Najpierw odpowiedz na konkretny problem",
            "Nie zrzucaj tematu na Messengera",
            "automatycznie zapisujesz nowe fakty",
        ):
            self.assertIn(phrase.lower(), instructions.lower())

    def test_identity_prefers_natural_short_replies_over_feature_catalog(self):
        instructions = build_instructions("NEXUS", "Przyjazny i konkretny", "")
        for phrase in (
            "Nie wymieniasz swoich funkcji",
            "W czym jeszcze mogę pomóc",
            "Testuję",
            "No to śmiało, sprawdzaj",
            "1–3 zdania",
            "bez tonu call center",
        ):
            self.assertIn(phrase.lower(), instructions.lower())

    def test_identity_is_stable_when_style_changes(self):
        casual = build_instructions("NEXUS", "Swobodny", "")
        formal = build_instructions("NEXUS", "Formalny", "")

        for phrase in (
            "masz własne zdanie",
            "nie zgadzasz się automatycznie",
            "nie udajesz ludzkich doświadczeń",
        ):
            self.assertIn(phrase.lower(), casual.lower())
            self.assertIn(phrase.lower(), formal.lower())

        self.assertIn("Preferowany styl rozmowy z ustawień: Swobodny", casual)
        self.assertIn("Preferowany styl rozmowy z ustawień: Formalny", formal)

    def test_custom_preferences_do_not_replace_identity(self):
        instructions = build_instructions("NEXUS", "Przyjazny", "Odpowiadaj krótko")
        self.assertIn("Odpowiadaj krótko", instructions)
        self.assertIn("Jedna stała tożsamość", instructions)

    def test_model_prompt_keeps_nexus_identity_consistent(self):
        core = NexusCore.__new__(NexusCore)
        core.providers = [SimpleNamespace(name="groq")]
        core.max_tokens = 1200
        core.judge_provider = None
        core.router = SimpleNamespace(record_result=lambda *args, **kwargs: None)

        with patch("nexus_core.engine.NexusCore._chat_completion", return_value="Cześć!") as request:
            asyncio.run(core.answer("hej", instructions="Jesteś NEXUS. Rozmawiaj naturalnie."))

        system_prompt = request.call_args.args[1][0]["content"]
        self.assertEqual(system_prompt, "Jesteś NEXUS. Rozmawiaj naturalnie.")
        self.assertNotIn("niezależnym modelem analizującym", system_prompt)
        self.assertNotIn("Instrukcje dotyczące stylu i roli asystenta", system_prompt)


class DevStatusDiagnosticsTests(unittest.TestCase):
    """Stan silnika DEV sprawdzany pod chronionym /dev/status, nie w /health."""

    def _request(self, path, token="T" * 48):
        return SimpleNamespace(
            url=SimpleNamespace(path=path),
            headers={"x-nexus-client-token": token},
        )

    def test_dev_status_reports_modules_and_model_availability(self):
        from backend import dev_api

        fake_engine = SimpleNamespace(
            status=lambda: {
                "workspace": "(redacted)",
                "branch": "astra/client-b-integration",
                "head": "deadbeef",
                "git_available": True,
                "model_available": False,
                "syntax_ok": True,
                "pending_approvals": [],
                "applied_changes": [],
                "modules": ["approval", "rollback", "manager", "sandbox"],
            }
        )
        with patch.object(dev_api, "get_engine", return_value=fake_engine):
            result = dev_api.dev_status(self._request("/dev/status"))

        self.assertTrue(result["auth_enforced"])
        self.assertIn("approval", result["modules"])
        self.assertIn("model_available", result)
        self.assertIs(result["model_available"], False)

    def test_dev_status_does_not_expose_absolute_paths(self):
        """Odpowiedź /dev/status nie może ujawniać absolutnej ścieżki workspace."""
        from backend import dev_api

        fake_engine = SimpleNamespace(
            status=lambda: {
                "workspace": "(redacted)",
                "branch": "astra/client-b-integration",
                "model_available": False,
                "modules": ["approval", "rollback"],
                "pending_approvals": [],
            }
        )
        with patch.object(dev_api, "get_engine", return_value=fake_engine):
            result = dev_api.dev_status(self._request("/dev/status"))

        blob = str(result)
        self.assertNotIn("/srv", blob)
        self.assertNotIn("/home", blob)
        self.assertNotIn("/Users", blob)
        self.assertEqual(result["workspace"], "(redacted)")

    def test_dev_status_requires_client_token(self):
        """Autoryzacja /dev/* nie może zostać osłabiona."""
        from backend.app import _is_protected_path

        self.assertTrue(_is_protected_path("/dev/status"))
        self.assertTrue(_is_protected_path("/dev/rollback"))
        self.assertFalse(_is_protected_path("/health"))


if __name__ == "__main__":
    unittest.main()
