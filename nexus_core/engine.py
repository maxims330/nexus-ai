"""NEXUS CORE: free-tier-only multi-model orchestration.

API keys belong on the backend, never in the Android APK.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse


# OpenAI-compatible endpoints with free-access options. Model IDs and account
# billing state must still be checked in each provider dashboard.
_ALLOWED_HOSTS = {
    "openrouter.ai",
    "api.groq.com",
    "api.cloudflare.com",
}
_GROQ_FREE_MODELS = {
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
}
_CLOUDFLARE_FREE_MODELS = {
    "@cf/zai-org/glm-4.7-flash",
    "@cf/google/gemma-4-26b-a4b-it",
    "@cf/qwen/qwen3.8-27b",
}

_FREE_TIER_NOTICE = (
    "Działa wyłącznie na skonfigurowanych darmowych planach/modelach. "
    "Limity dostawców nadal obowiązują."
)


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    api_key: str
    model: str
    free_tier_only: bool = True
    timeout_seconds: int = 35

    def validate(self) -> None:
        parsed = urlparse(self.base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or parsed.username or parsed.password:
            raise ValueError("NEXUS providers must use a secure HTTPS URL")
        if parsed.port not in (None, 443):
            raise ValueError("NEXUS providers must use the standard HTTPS port")
        if host not in _ALLOWED_HOSTS:
            raise ValueError("Provider host is not on the NEXUS free-compatible allowlist")
        if not self.free_tier_only:
            raise ValueError("NEXUS CORE refuses providers not marked free_tier_only")
        if not self.name.strip() or not self.api_key or not self.model:
            raise ValueError("Provider name, API key and model are required")
        if self.timeout_seconds <= 0:
            raise ValueError("Provider timeout must be greater than zero")
        if host == "openrouter.ai" and not (
            self.model.endswith(":free") or self.model == "openrouter/free"
        ):
            raise ValueError("OpenRouter model must be a :free model or openrouter/free")
        if host == "api.groq.com" and self.model not in _GROQ_FREE_MODELS:
            raise ValueError("Groq model is not on the NEXUS verified free-model allowlist")
        if host == "api.cloudflare.com":
            if self.model not in _CLOUDFLARE_FREE_MODELS:
                raise ValueError("Cloudflare model is not on the NEXUS verified free-model allowlist")
            path_parts = parsed.path.strip("/").split("/")
            account_id = path_parts[3] if len(path_parts) == 6 else ""
            if (
                len(path_parts) != 6
                or path_parts[:3] != ["client", "v4", "accounts"]
                or path_parts[4:] != ["ai", "v1"]
                or not re.fullmatch(r"[a-fA-F0-9]{32}", account_id)
            ):
                raise ValueError("Cloudflare base_url must contain a valid 32-character account ID and end in /ai/v1")


class NexusCoreError(RuntimeError):
    pass


class NexusCore:
    """Ask configured free-tier models in parallel, then synthesize one answer."""

    def __init__(
        self,
        providers: Iterable[ProviderConfig],
        judge_provider: Optional[str] = None,
        max_tokens: int = 1200,
    ) -> None:
        self.providers = list(providers)
        self.judge_provider = judge_provider
        self.max_tokens = max_tokens
        if not self.providers:
            raise ValueError("Configure at least one free model")
        if len({p.name for p in self.providers}) != len(self.providers):
            raise ValueError("Provider names must be unique")
        for provider in self.providers:
            provider.validate()
        if judge_provider and judge_provider not in {p.name for p in self.providers}:
            raise ValueError("Judge provider must be one of the configured providers")

    @classmethod
    def from_env(cls) -> "NexusCore":
        """Load NEXUS_FREE_MODELS JSON; secrets are read from named env vars."""
        raw = os.environ.get("NEXUS_FREE_MODELS", "[]")
        try:
            entries = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("NEXUS_FREE_MODELS must contain valid JSON") from exc
        if not isinstance(entries, list):
            raise ValueError("NEXUS_FREE_MODELS must be a JSON list")

        providers: List[ProviderConfig] = []
        for item in entries:
            if not isinstance(item, dict):
                raise ValueError("Each model configuration must be an object")
            key_name = item.get("api_key_env", "")
            providers.append(ProviderConfig(
                name=str(item.get("name", "")),
                base_url=str(item.get("base_url", "")).rstrip("/"),
                api_key=os.environ.get(key_name, ""),
                model=str(item.get("model", "")),
                free_tier_only=item.get("free_tier_only") is True,
                timeout_seconds=int(item.get("timeout_seconds", 35)),
            ))
        return cls(
            providers,
            judge_provider=os.environ.get("NEXUS_JUDGE_PROVIDER") or None,
        )

    @staticmethod
    def _request_headers(provider: ProviderConfig) -> Dict[str, str]:
        """Build provider HTTP headers. Never log the Authorization value."""
        headers = {
            "Authorization": "Bearer " + provider.api_key,
            "Content-Type": "application/json",
            "User-Agent": "NEXUS-AI-Core/0.3",
        }
        host = (urlparse(provider.base_url).hostname or "").lower()
        # OpenRouter documents optional app attribution headers; some free
        # routes behave more reliably when they are present.
        if host == "openrouter.ai":
            headers["HTTP-Referer"] = os.environ.get(
                "NEXUS_OPENROUTER_REFERER", "https://github.com/maxims330/nexus-ai"
            )
            headers["X-Title"] = os.environ.get("NEXUS_OPENROUTER_TITLE", "NEXUS AI")
        return headers

    @staticmethod
    def _chat_completion(provider: ProviderConfig, messages: List[Dict[str, Any]],
                         max_tokens: int) -> str:
        if not (provider.api_key or "").strip():
            raise NexusCoreError(
                "{} has an empty API key in the server environment".format(provider.name)
            )
        url = provider.base_url.rstrip("/") + "/chat/completions"
        payload = json.dumps({
            "model": provider.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers=NexusCore._request_headers(provider),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=provider.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise NexusCoreError(
                "{} returned HTTP {}: {}".format(provider.name, exc.code, detail)
            ) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise NexusCoreError("{} connection failed: {}".format(provider.name, exc)) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise NexusCoreError("{} returned invalid JSON".format(provider.name)) from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise NexusCoreError("{} returned an unexpected response".format(provider.name)) from exc
        if isinstance(content, list):
            content = "\n".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise NexusCoreError("{} returned an empty answer".format(provider.name))
        return content.strip()

    @staticmethod
    def _is_quick_message(question: str) -> bool:
        """Recognize brief social turns that do not need multi-model synthesis."""
        normalized = " ".join((question or "").lower().split()).strip(" .,!?…")
        quick_phrases = {
            "hej", "hejka", "cześć", "czesc", "siema", "elo", "jo", "no siema",
            "co tam", "jak tam", "jak leci", "co słychać", "co slychac",
            "wszystko gra", "okej", "ok", "dobra", "super", "git", "jasne",
            "tak", "nie", "dzięki", "dzieki", "dziękuję", "dziekuje",
            "dobranoc", "na razie", "do zobaczenia",
        }
        return len(normalized) <= 48 and normalized in quick_phrases

    @staticmethod
    def _needs_deep_analysis(question: str) -> bool:
        """Use multi-model synthesis only when the request benefits from it."""
        normalized = " ".join((question or "").lower().split())
        deep_markers = (
            "porównaj", "porownaj", "przeanalizuj", "analizuj", "szczegółowo",
            "szczegolowo", "krok po kroku", "rozpisz", "zaprojektuj",
            "debuguj", "zdebuguj", "audyt", "strategia", "plan działania",
            "plan dzialania", "zalety i wady", "różnice", "roznice",
            "wyjaśnij dokładnie", "wyjasnij dokladnie", "źródła", "zrodla",
        )
        if any(marker in normalized for marker in deep_markers):
            return True
        # A normal conversational question should not wait for a model panel.
        return len(normalized) > 180 or (len(normalized) > 90 and normalized.count("?") > 1)

    @staticmethod
    def _build_system_prompt(instructions: str = "") -> str:
        """One system message: full identity lives in instructions from backend.core."""
        text = (instructions or "").strip()
        if text:
            return text
        return (
            "Jesteś NEXUS, stałym asystentem użytkownika. Odpowiadaj naturalnie "
            "i konkretnie po polsku. Nie zmyślaj faktów."
        )

    @staticmethod
    def _pick_best_worker_answer(answers: List[Dict[str, str]]) -> Dict[str, str]:
        """Prefer a non-empty worker reply; break ties by shorter, then stable order."""
        non_empty = [item for item in answers if (item.get("answer") or "").strip()]
        pool = non_empty or answers
        return min(pool, key=lambda item: (len(item.get("answer") or ""), item.get("model") or ""))

    async def answer(
        self,
        question: str,
        *,
        context: str = "",
        instructions: str = "",
        preferred_model: str = "auto",
        response_length: str = "balanced",
        images: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        question = (question or "").strip()
        if not question:
            raise ValueError("Question cannot be empty")

        system_prompt = self._build_system_prompt(instructions)

        user_content = ""
        if context.strip():
            user_content += "KONTEKST WCZEŚNIEJSZEJ ROZMOWY:\n" + context.strip() + "\n\n"
        user_content += "AKTUALNE PYTANIE UŻYTKOWNIKA:\n" + question
        user_message_content: Any = user_content
        if images:
            parts: List[Dict[str, Any]] = [{"type": "text", "text": user_content}]
            for image_data in images[:1]:
                if not isinstance(image_data, str) or not image_data.startswith(
                    ("data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")
                ):
                    raise ValueError("Unsupported image data URL")
                parts.append({
                    "type": "image_url",
                    "image_url": {"url": image_data},
                })
            user_message_content = parts
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message_content},
        ]
        # Everyday conversation uses one model for lower latency. Reserve
        # multi-model synthesis for explicit or clearly substantial analysis.
        token_limits = {"short": 450, "balanced": 1200, "detailed": 2000}
        max_tokens = token_limits.get(response_length, token_limits["balanced"])
        selected_provider = None
        if preferred_model and preferred_model != "auto":
            selected_provider = next(
                (p for p in self.providers
                 if p.name == preferred_model or p.model == preferred_model),
                None,
            )
            if selected_provider is None:
                raise NexusCoreError("Selected model is not configured on this NEXUS server")

        use_single_model = (
            selected_provider is not None
            or self._is_quick_message(question)
            or not self._needs_deep_analysis(question)
        )
        selected_providers = (
            [selected_provider] if selected_provider is not None
            else (self.providers[:1] if use_single_model else self.providers)
        )
        tasks = [
            asyncio.to_thread(self._chat_completion, provider, messages, max_tokens)
            for provider in selected_providers
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        answers: List[Dict[str, str]] = []
        errors: List[Dict[str, str]] = []
        # Pair results only with providers that were actually invoked.
        for provider, result in zip(selected_providers, results):
            if isinstance(result, Exception):
                errors.append({"model": provider.name, "error": str(result)})
            else:
                answers.append({"model": provider.name, "answer": result})

        if not answers:
            raise NexusCoreError("All free models failed: " + "; ".join(
                item["model"] + ": " + item["error"] for item in errors
            ))

        # With one successful model there is nothing to synthesize. Return its
        # answer directly instead of making a redundant second provider request.
        if len(answers) == 1:
            return {
                "answer": answers[0]["answer"],
                "models_used": [answers[0]["model"]],
                "model_answers": answers,
                "synthesis_model": None,
                "errors": errors,
                "free_tier_notice": _FREE_TIER_NOTICE,
            }

        judge = next(
            (p for p in self.providers if p.name == self.judge_provider and
             any(a["model"] == p.name for a in answers)),
            None,
        )
        if judge is None:
            judge = next(p for p in self.providers if any(a["model"] == p.name for a in answers))

        synthesis_system = (
            "Jesteś NEXUS. Masz połączyć odpowiedzi kilku modeli w jedną naturalną "
            "odpowiedź po polsku w stylu NEXUS-a: konkretną, bez tonu supportu i bez "
            "dopisywania faktów, których nie ma w odpowiedziach modeli. Jeśli modele "
            "się nie zgadzają, zaznacz to krótko. Nie wybieraj odpowiedzi tylko dlatego, "
            "że jest dłuższa. Zwróć samą końcową odpowiedź."
        )
        if instructions.strip():
            synthesis_system += (
                "\nZachowaj tożsamość i styl z poniższych instrukcji asystenta:\n"
                + instructions.strip()
            )
        synthesis_messages = [
            {"role": "system", "content": synthesis_system},
            {
                "role": "user",
                "content": (
                    "PYTANIE:\n{}\n\nKONTEKST:\n{}\n\nODPOWIEDZI MODELI:\n{}"
                ).format(
                    question,
                    context,
                    json.dumps(answers, ensure_ascii=False),
                ),
            },
        ]
        try:
            final_answer = await asyncio.to_thread(
                self._chat_completion, judge, synthesis_messages, max_tokens
            )
            if not (final_answer or "").strip():
                raise NexusCoreError("Synthesis returned an empty answer")
            synthesis_model = judge.name
        except Exception as exc:
            # Prefer a real worker answer over a canned "synthesis failed" notice.
            best = self._pick_best_worker_answer(answers)
            final_answer = best["answer"]
            synthesis_model = None
            errors.append({"model": "nexus-synthesis", "error": str(exc)})

        return {
            "answer": final_answer,
            "models_used": [item["model"] for item in answers],
            "model_answers": answers,
            "synthesis_model": synthesis_model,
            "errors": errors,
            "free_tier_notice": _FREE_TIER_NOTICE,
        }
