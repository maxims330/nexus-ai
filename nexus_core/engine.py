"""NEXUS CORE: free-tier-only multi-model orchestration.

API keys belong on the backend, never in the Android APK.
"""
from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import urlparse

from nexus_core.health import GLOBAL_PROVIDER_HEALTH, ProviderHealth
from nexus_core.scoring import rank_answers, should_skip_synthesis


# OpenAI-compatible endpoints with free-access options. Model IDs and account
# billing state must still be checked in each provider dashboard.
# NOTE: api.x.ai (Grok) is intentionally absent — there is no standing free
# Grok API tier; consumer X Premium is not an API entitlement.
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
    "@cf/nvidia/nemotron-3-120b-a12b",
}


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
                or not account_id
                or account_id.upper() in {"YOUR_ACCOUNT_ID", "ACCOUNT_ID"}
            ):
                raise ValueError("Cloudflare base_url must contain a real account ID and end in /ai/v1")


class NexusCoreError(RuntimeError):
    pass


class NexusCore:
    """Ask configured free-tier models in parallel, score, then synthesize."""

    def __init__(
        self,
        providers: Iterable[ProviderConfig],
        judge_provider: Optional[str] = None,
        max_tokens: int = 1200,
        health: Optional[ProviderHealth] = None,
        skip_synthesis_when_clear: bool = True,
    ) -> None:
        self.providers = list(providers)
        self.judge_provider = judge_provider
        self.max_tokens = max_tokens
        self.health = health or GLOBAL_PROVIDER_HEALTH
        self.skip_synthesis_when_clear = skip_synthesis_when_clear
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
        skip_raw = (os.environ.get("NEXUS_SKIP_SYNTHESIS_WHEN_CLEAR") or "1").strip().lower()
        return cls(
            providers,
            judge_provider=os.environ.get("NEXUS_JUDGE_PROVIDER") or None,
            skip_synthesis_when_clear=skip_raw not in {"0", "false", "no"},
        )

    @staticmethod
    def _chat_completion(provider: ProviderConfig, messages: List[Dict[str, str]],
                         max_tokens: int) -> str:
        """Call one provider once, with a short retry for transient failures."""
        url = provider.base_url.rstrip("/") + "/chat/completions"
        payload = json.dumps({
            "model": provider.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }).encode("utf-8")

        last_error: Optional[Exception] = None
        # One retry for timeouts / connection errors / rate limits / gateway errors.
        for attempt in range(2):
            request = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Authorization": "Bearer " + provider.api_key,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=provider.timeout_seconds) as response:
                    data = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                last_error = NexusCoreError(
                    "{} returned HTTP {}: {}".format(provider.name, exc.code, detail)
                )
                if exc.code in {408, 429, 500, 502, 503, 504} and attempt == 0:
                    continue
                raise last_error from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = NexusCoreError(
                    "{} connection failed: {}".format(provider.name, exc)
                )
                if attempt == 0:
                    continue
                raise last_error from exc
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise NexusCoreError(
                    "{} returned invalid JSON".format(provider.name)
                ) from exc
        else:
            assert last_error is not None
            raise last_error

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

    async def answer(
        self,
        question: str,
        *,
        context: str = "",
        instructions: str = "",
    ) -> Dict[str, Any]:
        question = (question or "").strip()
        if not question:
            raise ValueError("Question cannot be empty")

        system_prompt = (
            "Jesteś niezależnym modelem analizującym pytanie użytkownika. "
            "Odpowiedz rzeczowo po polsku, zaznacz niepewność i nie zmyślaj."
        )
        if instructions.strip():
            system_prompt += "\nInstrukcje dotyczące stylu i roli asystenta:\n" + instructions.strip()

        user_content = ""
        if context.strip():
            user_content += "KONTEKST WCZEŚNIEJSZEJ ROZMOWY:\n" + context.strip() + "\n\n"
        user_content += "AKTUALNE PYTANIE UŻYTKOWNIKA:\n" + question
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        active_providers = [p for p in self.providers if self.health.allow(p.name)]
        skipped = [p.name for p in self.providers if p.name not in {x.name for x in active_providers}]
        if not active_providers:
            # All circuits open — try everyone once rather than hard-fail.
            active_providers = list(self.providers)

        tasks = [
            asyncio.to_thread(self._chat_completion, provider, messages, self.max_tokens)
            for provider in active_providers
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        answers: List[Dict[str, str]] = []
        errors: List[Dict[str, Any]] = []
        for name in skipped:
            errors.append({
                "model": name,
                "error": "provider temporarily skipped by circuit breaker",
            })
        for provider, result in zip(active_providers, results):
            if isinstance(result, Exception):
                self.health.record_failure(provider.name)
                errors.append({"model": provider.name, "error": str(result)})
            else:
                self.health.record_success(provider.name)
                answers.append({"model": provider.name, "answer": result})

        if not answers:
            raise NexusCoreError("All free models failed: " + "; ".join(
                item["model"] + ": " + item["error"] for item in errors
            ))

        ranked = rank_answers(question, answers)
        ranking_meta = [
            {"model": row["model"], "score": row["scores"]["total"]} for row in ranked
        ]

        # Fast path: clear quality winner → skip judge round-trip (latency win).
        if self.skip_synthesis_when_clear and should_skip_synthesis(ranked):
            best = ranked[0]
            return {
                "answer": best["answer"],
                "models_used": [item["model"] for item in answers],
                "model_answers": answers,
                "synthesis_model": None,
                "selection_model": best["model"],
                "selection_method": "local_score",
                "ranking": ranking_meta,
                "errors": errors,
                "free_tier_notice": (
                    "Działa wyłącznie na skonfigurowanych darmowych planach/modelach. "
                    "Limity dostawców nadal obowiązują."
                ),
            }

        judge = next(
            (p for p in self.providers if p.name == self.judge_provider and
             any(a["model"] == p.name for a in answers)),
            None,
        )
        if judge is None:
            judge = next(p for p in self.providers if any(a["model"] == p.name for a in answers))

        synthesis_system = (
            "Jesteś NEXUS CORE, modułem syntezy. Połącz odpowiedzi kilku modeli "
            "w jedną najlepszą odpowiedź po polsku. Oceń zgodność i sprzeczności. "
            "Nie dopisuj faktów, których nie ma w odpowiedziach ani których nie "
            "jesteś pewien. Jeśli modele się nie zgadzają, zaznacz to. Nie wybieraj "
            "odpowiedzi tylko dlatego, że jest dłuższa. Zwróć samą końcową odpowiedź."
        )
        if instructions.strip():
            synthesis_system += "\nZachowaj też te instrukcje asystenta:\n" + instructions.strip()
        synthesis_messages = [
            {"role": "system", "content": synthesis_system},
            {
                "role": "user",
                "content": (
                    "PYTANIE:\n{}\n\nKONTEKST:\n{}\n\nRANKING LOKALNY:\n{}\n\n"
                    "ODPOWIEDZI MODELI:\n{}"
                ).format(
                    question,
                    context,
                    json.dumps(ranking_meta, ensure_ascii=False),
                    json.dumps(answers, ensure_ascii=False),
                ),
            },
        ]
        try:
            final_answer = await asyncio.to_thread(
                self._chat_completion, judge, synthesis_messages, self.max_tokens
            )
            synthesis_model = judge.name
            selection_method = "judge_synthesis"
            selection_model = judge.name
        except Exception as exc:
            best = ranked[0]
            final_answer = best["answer"]
            synthesis_model = None
            selection_method = "score_fallback"
            selection_model = best["model"]
            errors.append({
                "model": "nexus-synthesis",
                "error": str(exc),
                "fallback_model": best["model"],
            })

        return {
            "answer": final_answer,
            "models_used": [item["model"] for item in answers],
            "model_answers": answers,
            "synthesis_model": synthesis_model,
            "selection_model": selection_model,
            "selection_method": selection_method,
            "ranking": ranking_meta,
            "errors": errors,
            "free_tier_notice": (
                "Działa wyłącznie na skonfigurowanych darmowych planach/modelach. "
                "Limity dostawców nadal obowiązują."
            ),
        }
