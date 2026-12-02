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

# Expand the existing OpenRouter free-router entry into independent workers.
# Every worker reuses the same server-side OPENROUTER_API_KEY.
_OPENROUTER_FREE_POOL = (
    ("or-nemotron-3.5-super-vl", "nvidia/nemotron-3.5-super-vl:free"),
    ("or-gemma-4-26b", "google/gemma-4-26b-a4b-it:free"),
    ("or-ernie-5.5-flash", "baidu/ernie-5.5-flash-preview:free"),
    ("or-nemotron-3.5-lightning", "nvidia/nemotron-3.5-lightning:free"),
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
            if "/client/v4/accounts/" not in parsed.path or not parsed.path.endswith("/ai/v1"):
                raise ValueError("Cloudflare base_url must include the account ID and end in /ai/v1")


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
            key_name = str(item.get("api_key_env", "") or "").strip()
            api_key = os.environ.get(key_name, "") if key_name else ""
            base_url = str(item.get("base_url", "")).rstrip("/")
            model = str(item.get("model", ""))
            host = (urlparse(base_url).hostname or "").lower()
            timeout = int(item.get("timeout_seconds", 45))
            if host == "openrouter.ai" and model == "openrouter/free":
                for pool_name, pool_model in _OPENROUTER_FREE_POOL:
                    providers.append(ProviderConfig(
                        name=pool_name,
                        base_url=base_url,
                        api_key=api_key,
                        model=pool_model,
                        free_tier_only=True,
                        timeout_seconds=timeout,
                    ))
                continue
            providers.append(ProviderConfig(
                name=str(item.get("name", "")),
                base_url=base_url,
                api_key=api_key,
                model=model,
                free_tier_only=item.get("free_tier_only") is True,
                timeout_seconds=timeout,
            ))
        judge = os.environ.get("NEXUS_JUDGE_PROVIDER") or None
        if judge and judge not in {provider.name for provider in providers}:
            judge = providers[0].name if providers else None
        return cls(providers, judge_provider=judge)

    @staticmethod
    def _chat_completion(provider: ProviderConfig, messages: List[Dict[str, str]],
                         max_tokens: int) -> str:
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
            headers={
                "Authorization": "Bearer " + provider.api_key,
                "Content-Type": "application/json",
            },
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

        # The assistant identity and project knowledge come from backend.core.
        # This neutral orchestration prompt must not redefine NEXUS as a separate model.
        system_prompt = (
            "Wykonujesz jedno zapytanie jako komponent modelowy systemu asystenta NEXUS. "
            "Nie twórz odrębnej tożsamości ani nazwy produktu. Przestrzegaj przekazanych "
            "instrukcji tożsamości i projektu. Odpowiadaj poprawną polszczyzną, "
            "z pełnymi polskimi znakami. Nie zmyślaj faktów ani możliwości."
        )
        if instructions.strip():
            system_prompt += "\nInstrukcje systemu NEXUS:\n" + instructions.strip()

        user_content = ""
        if context.strip():
            user_content += "KONTEKST WCZEŚNIEJSZEJ ROZMOWY:\n" + context.strip() + "\n\n"
        user_content += "AKTUALNE PYTANIE UŻYTKOWNIKA:\n" + question
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
        tasks = [
            asyncio.to_thread(self._chat_completion, provider, messages, self.max_tokens)
            for provider in self.providers
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        answers: List[Dict[str, str]] = []
        errors: List[Dict[str, str]] = []
        for provider, result in zip(self.providers, results):
            if isinstance(result, Exception):
                errors.append({"model": provider.name, "error": str(result)})
            else:
                answers.append({"model": provider.name, "answer": result})

        if not answers:
            raise NexusCoreError("All free models failed: " + "; ".join(
                item["model"] + ": " + item["error"] for item in errors
            ))

        if len(answers) == 1:
            return {
                "answer": answers[0]["answer"],
                "models_used": [answers[0]["model"]],
                "model_answers": answers,
                "synthesis_model": None,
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
            "Jesteś modułem syntezy odpowiedzi dla asystenta NEXUS. Połącz odpowiedzi "
            "kilku modeli w jedną najlepszą odpowiedź po polsku. Zachowaj tożsamość "
            "i instrukcje NEXUS przekazane poniżej. Oceń zgodność i sprzeczności. "
            "Nie dopisuj faktów, których nie ma w odpowiedziach ani których nie jesteś "
            "pewien. Jeśli modele się nie zgadzają, zaznacz to. Nie wybieraj odpowiedzi "
            "tylko dlatego, że jest dłuższa. Zwróć samą końcową odpowiedź."
        )
        if instructions.strip():
            synthesis_system += "\nInstrukcje systemu NEXUS:\n" + instructions.strip()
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
                self._chat_completion, judge, synthesis_messages, self.max_tokens
            )
            synthesis_model = judge.name
        except Exception as exc:
            final_answer = (
                "Nie udało się połączyć odpowiedzi w jedną. Poniżej dostępne odpowiedzi "
                "poszczególnych modeli."
            )
            synthesis_model = None
            errors.append({"model": "nexus-synthesis", "error": str(exc)})

        return {
            "answer": final_answer,
            "models_used": [item["model"] for item in answers],
            "model_answers": answers,
            "synthesis_model": synthesis_model,
            "errors": errors,
            "free_tier_notice": (
                "Działa wyłącznie na skonfigurowanych darmowych planach/modelach. "
                "Limity dostawców nadal obowiązują."
            ),
        }
