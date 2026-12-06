"""NEXUS CORE: free-tier-only multi-model orchestration.

API keys belong on the backend, never in the Android APK.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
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
    "@cf/nvidia/nemotron-3-120b-a12b",
}
_MAX_TIMEOUT_SECONDS = 120
_MAX_RESPONSE_BYTES = 1_000_000
_RETRYABLE_HTTP = {408, 429, 500, 502, 503, 504}
_RETRY_BACKOFF_SECONDS = 0.4


class _RejectRedirects(urllib.request.HTTPRedirectHandler):
    """Do not follow redirects. A 3xx must not receive the provider API key."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_RejectRedirects)
# Dedicated pool so soft-deadline skips are not held by asyncio.run / loop shutdown
# waiting on default to_thread workers. Abandoned calls may still finish in the
# background and count against free quotas; we only stop waiting on them.
_PROVIDER_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="nexus-provider")


def _open(request: urllib.request.Request, timeout: int):
    return _OPENER.open(request, timeout=timeout)


def _drain_error_body(exc: urllib.error.HTTPError) -> None:
    """Consume the provider body so the socket can close, without keeping it."""
    try:
        exc.read(65536)
    except Exception:
        return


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
        if parsed.query or parsed.fragment or parsed.params:
            raise ValueError("NEXUS provider URL must not include a query or fragment")
        if host not in _ALLOWED_HOSTS:
            raise ValueError("Provider host is not on the NEXUS free-compatible allowlist")
        if not self.free_tier_only:
            raise ValueError("NEXUS CORE refuses providers not marked free_tier_only")
        if not self.name.strip() or not self.api_key or not self.model:
            raise ValueError("Provider name, API key and model are required")
        if isinstance(self.timeout_seconds, bool) or not isinstance(self.timeout_seconds, int):
            raise ValueError("Provider timeout must be an integer")
        if self.timeout_seconds <= 0 or self.timeout_seconds > _MAX_TIMEOUT_SECONDS:
            raise ValueError(
                "Provider timeout must be between 1 and {} seconds".format(_MAX_TIMEOUT_SECONDS)
            )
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


def _env_int(name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("{} must be an integer".format(name)) from exc
    if value < minimum or value > maximum:
        raise ValueError(
            "{} must be between {} and {}".format(name, minimum, maximum)
        )
    return value


class NexusCore:
    """Ask configured free-tier models in parallel, then synthesize one answer."""

    def __init__(
        self,
        providers: Iterable[ProviderConfig],
        judge_provider: Optional[str] = None,
        max_tokens: int = 1200,
        soft_deadline_seconds: int = 20,
        min_answers_before_synthesis: int = 2,
    ) -> None:
        self.providers = list(providers)
        self.judge_provider = judge_provider
        self.max_tokens = max_tokens
        if soft_deadline_seconds < 1 or soft_deadline_seconds > _MAX_TIMEOUT_SECONDS:
            raise ValueError(
                "soft_deadline_seconds must be between 1 and {}".format(
                    _MAX_TIMEOUT_SECONDS
                )
            )
        if min_answers_before_synthesis < 1:
            raise ValueError("min_answers_before_synthesis must be at least 1")
        self.soft_deadline_seconds = soft_deadline_seconds
        self.min_answers_before_synthesis = min_answers_before_synthesis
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
            if not isinstance(key_name, str) or not key_name.strip():
                raise ValueError("Each provider needs an api_key_env name")
            raw_timeout = item.get("timeout_seconds", 35)
            if isinstance(raw_timeout, bool) or not isinstance(raw_timeout, int):
                raise ValueError("Provider timeout_seconds must be an integer")
            api_key = os.environ.get(key_name.strip(), "")
            if not isinstance(api_key, str):
                api_key = ""
            providers.append(ProviderConfig(
                name=str(item.get("name", "")),
                base_url=str(item.get("base_url", "")).strip().rstrip("/"),
                api_key=api_key,
                model=str(item.get("model", "")),
                free_tier_only=item.get("free_tier_only") is True,
                timeout_seconds=raw_timeout,
            ))
        return cls(
            providers,
            judge_provider=os.environ.get("NEXUS_JUDGE_PROVIDER") or None,
            soft_deadline_seconds=_env_int(
                "NEXUS_SOFT_DEADLINE_SECONDS", 20, minimum=1, maximum=_MAX_TIMEOUT_SECONDS
            ),
            min_answers_before_synthesis=_env_int(
                "NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS", 2, minimum=1, maximum=32
            ),
        )

    async def _collect_parallel_answers(
        self,
        messages: List[Dict[str, str]],
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        """Run providers in parallel; stop early after soft deadline once enough answered.

        Free-tier models vary wildly in latency. Waiting for every model (especially
        large Cloudflare ones) makes chat feel broken. We synthesize with whoever
        finished in time and mark the rest as soft-deadline timeouts.
        """
        return await asyncio.to_thread(self._collect_parallel_answers_sync, messages)

    def _collect_parallel_answers_sync(
        self,
        messages: List[Dict[str, str]],
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        answers: List[Dict[str, str]] = []
        errors: List[Dict[str, str]] = []
        future_map: Dict[Future, Any] = {
            _PROVIDER_POOL.submit(
                self._chat_completion, provider, messages, self.max_tokens
            ): provider
            for provider in self.providers
        }
        pending = set(future_map)
        deadline = time.monotonic() + self.soft_deadline_seconds
        min_ready = min(self.min_answers_before_synthesis, len(self.providers))

        while pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0 and answers:
                break
            wait_timeout = remaining if remaining > 0 else 0.05
            done, pending = wait(
                pending,
                timeout=wait_timeout,
                return_when=FIRST_COMPLETED,
            )
            if not done:
                if answers:
                    break
                # Nobody answered yet; keep waiting until hard provider timeouts fire.
                continue
            for future in done:
                provider = future_map[future]
                try:
                    result = future.result()
                except Exception as exc:
                    errors.append({"model": provider.name, "error": str(exc)})
                    continue
                answers.append({"model": provider.name, "answer": result})
            if len(answers) >= min_ready and time.monotonic() >= deadline:
                break

        for future in pending:
            provider = future_map[future]
            # Do not cancel(): urllib calls are not interruptible and cancel() can
            # leave futures in a bad state. Stop waiting; the worker may still finish.
            errors.append({
                "model": provider.name,
                "error": "{} soft-deadline skip".format(provider.name),
            })

        return answers, errors

    @staticmethod
    def _chat_completion(provider: ProviderConfig, messages: List[Dict[str, str]],
                         max_tokens: int) -> str:
        """Call one provider, retrying once on transient HTTP or network failures.

        Error text stays limited to the provider name and status. Response bodies
        are discarded so provider payloads cannot flow back to API clients.
        """
        url = provider.base_url.rstrip("/") + "/chat/completions"
        payload = json.dumps({
            "model": provider.model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }).encode("utf-8")

        last_error: Optional[NexusCoreError] = None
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
                with _open(request, provider.timeout_seconds) as response:
                    raw = response.read(_MAX_RESPONSE_BYTES + 1)
                if len(raw) > _MAX_RESPONSE_BYTES:
                    raise NexusCoreError(
                        "{} returned an oversized response".format(provider.name)
                    )
                data = json.loads(raw.decode("utf-8"))
                break
            except NexusCoreError:
                raise
            except urllib.error.HTTPError as exc:
                _drain_error_body(exc)
                last_error = NexusCoreError(
                    "{} returned HTTP {}".format(provider.name, exc.code)
                )
                if exc.code in _RETRYABLE_HTTP and attempt == 0:
                    time.sleep(_RETRY_BACKOFF_SECONDS)
                    continue
                raise last_error from exc
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = NexusCoreError(
                    "{} connection failed".format(provider.name)
                )
                if attempt == 0:
                    time.sleep(_RETRY_BACKOFF_SECONDS)
                    continue
                raise last_error from exc
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise NexusCoreError(
                    "{} returned invalid JSON".format(provider.name)
                ) from exc
        else:
            raise last_error or NexusCoreError(
                "{} returned no response".format(provider.name)
            )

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
        answers, errors = await self._collect_parallel_answers(messages)

        if not answers:
            summary = "; ".join(item["model"] + ": " + item["error"] for item in errors)
            raise NexusCoreError("All free models failed: " + summary[:500])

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
            # The judge already produced a direct answer (that is why it was
            # selected). Keep that answer. Length is not a quality signal.
            fallback = next(item for item in answers if item["model"] == judge.name)
            final_answer = fallback["answer"]
            synthesis_model = None
            if isinstance(exc, NexusCoreError):
                message = str(exc)
            else:
                message = "synthesis failed"
            errors.append({
                "model": "nexus-synthesis",
                "error": message,
                "fallback_model": fallback["model"],
            })

        skipped = sum(
            1 for item in errors if "soft-deadline skip" in item.get("error", "")
        )
        return {
            "answer": final_answer,
            "models_used": [item["model"] for item in answers],
            "model_answers": answers,
            "synthesis_model": synthesis_model,
            "errors": errors,
            "soft_deadline_seconds": self.soft_deadline_seconds,
            "soft_deadline_skipped": skipped,
            "free_tier_notice": (
                "Działa wyłącznie na skonfigurowanych darmowych planach/modelach. "
                "Limity dostawców nadal obowiązują. "
                "Synteza może ruszyć przed odpowiedzią najwolniejszych modeli "
                "(soft deadline {}s).".format(self.soft_deadline_seconds)
            ),
        }
