"""NEXUS CORE: free-tier-only multi-model orchestration.

API keys belong on the backend, never in the Android APK.

Speed + quota goals (free tier):
- Keep a pool of verified free models, but race only a small healthy subset
  per question so we stay fast and burn less free quota.
- Soft deadline + short grace after the first answer: do not wait for stragglers.
- Skip the judge call when only one model answered.
- After HTTP 429, cool that provider down so the next request tries someone else.
"""
from __future__ import annotations

import asyncio
import json
import os
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence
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
# Retry transient server/network issues once. Do NOT retry 429 — it wastes time
# and free quota while the provider is already telling us to back off.
_RETRYABLE_HTTP = {408, 500, 502, 503, 504}
_RETRY_BACKOFF_SECONDS = 0.4
_DEFAULT_COOLDOWN_SECONDS = 60


class _RejectRedirects(urllib.request.HTTPRedirectHandler):
    """Do not follow redirects. A 3xx must not receive the provider API key."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_RejectRedirects)
# Dedicated pool so soft-deadline skips are not held by asyncio.run / loop shutdown
# waiting on default to_thread workers. Abandoned calls may still finish in the
# background and count against free quotas; we only stop waiting on them.
_PROVIDER_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="nexus-provider")

_HEALTH_LOCK = threading.Lock()
# provider name -> monotonic timestamp when it becomes eligible again
_COOLDOWN_UNTIL: Dict[str, float] = {}
# Round-robin offset so cooled-down / failed models do not starve forever.
_RACE_ROTATION = 0


def _open(request: urllib.request.Request, timeout: int):
    return _OPENER.open(request, timeout=timeout)


def _drain_error_body(exc: urllib.error.HTTPError) -> None:
    """Consume the provider body so the socket can close, without keeping it."""
    try:
        exc.read(65536)
    except Exception:
        return


def _mark_rate_limited(name: str, cooldown_seconds: int) -> None:
    until = time.monotonic() + max(1, cooldown_seconds)
    with _HEALTH_LOCK:
        previous = _COOLDOWN_UNTIL.get(name, 0.0)
        if until > previous:
            _COOLDOWN_UNTIL[name] = until


def _is_available(name: str) -> bool:
    with _HEALTH_LOCK:
        return time.monotonic() >= _COOLDOWN_UNTIL.get(name, 0.0)


def _clear_health_for_tests() -> None:
    """Reset cooldown state between unit tests."""
    global _RACE_ROTATION
    with _HEALTH_LOCK:
        _COOLDOWN_UNTIL.clear()
    _RACE_ROTATION = 0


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

    @property
    def host(self) -> str:
        return (urlparse(self.base_url).hostname or "").lower()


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
    """Ask a small race of free-tier models, then synthesize when useful."""

    def __init__(
        self,
        providers: Iterable[ProviderConfig],
        judge_provider: Optional[str] = None,
        max_tokens: int = 900,
        soft_deadline_seconds: int = 12,
        min_answers_before_synthesis: int = 1,
        race_size: int = 2,
        extra_answer_wait_seconds: int = 2,
        cooldown_seconds: int = _DEFAULT_COOLDOWN_SECONDS,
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
        if race_size < 1:
            raise ValueError("race_size must be at least 1")
        if extra_answer_wait_seconds < 0 or extra_answer_wait_seconds > _MAX_TIMEOUT_SECONDS:
            raise ValueError("extra_answer_wait_seconds is out of range")
        if cooldown_seconds < 1 or cooldown_seconds > 3600:
            raise ValueError("cooldown_seconds must be between 1 and 3600")
        self.soft_deadline_seconds = soft_deadline_seconds
        self.min_answers_before_synthesis = min_answers_before_synthesis
        self.race_size = race_size
        self.extra_answer_wait_seconds = extra_answer_wait_seconds
        self.cooldown_seconds = cooldown_seconds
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
            raw_timeout = item.get("timeout_seconds", 25)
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
                "NEXUS_SOFT_DEADLINE_SECONDS", 12, minimum=1, maximum=_MAX_TIMEOUT_SECONDS
            ),
            min_answers_before_synthesis=_env_int(
                "NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS", 1, minimum=1, maximum=32
            ),
            race_size=_env_int("NEXUS_RACE_SIZE", 2, minimum=1, maximum=32),
            extra_answer_wait_seconds=_env_int(
                "NEXUS_EXTRA_ANSWER_WAIT_SECONDS", 2, minimum=0, maximum=_MAX_TIMEOUT_SECONDS
            ),
            cooldown_seconds=_env_int(
                "NEXUS_PROVIDER_COOLDOWN_SECONDS",
                _DEFAULT_COOLDOWN_SECONDS,
                minimum=1,
                maximum=3600,
            ),
        )

    def _provider_sort_key(self, provider: ProviderConfig) -> tuple:
        # Prefer Groq (usually lower latency on free tier), then shorter timeouts.
        groq_rank = 0 if provider.host == "api.groq.com" else 1
        return (groq_rank, provider.timeout_seconds, provider.name)

    def _select_race_providers(self) -> List[ProviderConfig]:
        """Pick a small healthy subset from the full free-model pool."""
        global _RACE_ROTATION
        available = [p for p in self.providers if _is_available(p.name)]
        pool = available or list(self.providers)
        ordered = sorted(pool, key=self._provider_sort_key)
        size = min(self.race_size, len(ordered))
        if size <= 0:
            return []
        start = _RACE_ROTATION % len(ordered)
        _RACE_ROTATION = (_RACE_ROTATION + size) % max(len(ordered), 1)
        # Rotate through the ordered pool so one model is not always burned first.
        rotated = ordered[start:] + ordered[:start]
        selected = rotated[:size]
        # Always try to include the configured judge when it is available and the
        # race has room — synthesis is cheaper when the judge already answered.
        if self.judge_provider and size >= 2:
            judge = next((p for p in ordered if p.name == self.judge_provider), None)
            if judge is not None and judge not in selected and _is_available(judge.name):
                selected = selected[:-1] + [judge]
        return selected

    def _collect_from_providers(
        self,
        providers: Sequence[ProviderConfig],
        messages: List[Dict[str, str]],
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        answers: List[Dict[str, str]] = []
        errors: List[Dict[str, str]] = []
        if not providers:
            return answers, errors

        future_map: Dict[Future, ProviderConfig] = {
            _PROVIDER_POOL.submit(
                self._chat_completion, provider, messages, self.max_tokens
            ): provider
            for provider in providers
        }
        pending = set(future_map)
        deadline = time.monotonic() + self.soft_deadline_seconds
        min_ready = min(self.min_answers_before_synthesis, len(providers))
        first_answer_at: Optional[float] = None

        while pending:
            now = time.monotonic()
            remaining = deadline - now
            if answers and remaining <= 0:
                break
            if (
                first_answer_at is not None
                and len(answers) >= min_ready
                and (now - first_answer_at) >= self.extra_answer_wait_seconds
            ):
                break
            if len(answers) >= len(providers):
                break

            wait_timeout = remaining if remaining > 0 else 0.05
            if first_answer_at is not None and self.extra_answer_wait_seconds >= 0:
                grace_left = self.extra_answer_wait_seconds - (now - first_answer_at)
                if grace_left >= 0:
                    wait_timeout = min(wait_timeout, max(grace_left, 0.01))

            done, pending = wait(
                pending,
                timeout=wait_timeout,
                return_when=FIRST_COMPLETED,
            )
            if not done:
                if answers:
                    break
                continue
            for future in done:
                provider = future_map[future]
                try:
                    result = future.result()
                except Exception as exc:
                    errors.append({"model": provider.name, "error": str(exc)})
                    continue
                answers.append({"model": provider.name, "answer": result})
                if first_answer_at is None:
                    first_answer_at = time.monotonic()

        for future in pending:
            provider = future_map[future]
            # Do not cancel(): urllib calls are not interruptible. Stop waiting only.
            errors.append({
                "model": provider.name,
                "error": "{} soft-deadline skip".format(provider.name),
            })

        return answers, errors

    async def _collect_parallel_answers(
        self,
        messages: List[Dict[str, str]],
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]], List[str]]:
        """Race a small healthy subset; if empty, try one backup wave."""
        return await asyncio.to_thread(self._collect_parallel_answers_sync, messages)

    def _collect_parallel_answers_sync(
        self,
        messages: List[Dict[str, str]],
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]], List[str]]:
        raced = self._select_race_providers()
        answers, errors = self._collect_from_providers(raced, messages)
        raced_names = [p.name for p in raced]

        if answers:
            return answers, errors, raced_names

        # First wave failed (often 429). Try other providers that were not raced,
        # preferring ones still outside cooldown.
        backups = [
            p for p in sorted(self.providers, key=self._provider_sort_key)
            if p.name not in raced_names and _is_available(p.name)
        ]
        if not backups:
            backups = [
                p for p in sorted(self.providers, key=self._provider_sort_key)
                if p.name not in raced_names
            ]
        if backups:
            wave = backups[: self.race_size]
            more_answers, more_errors = self._collect_from_providers(wave, messages)
            answers.extend(more_answers)
            errors.extend(more_errors)
            raced_names.extend(p.name for p in wave)

        return answers, errors, raced_names

    def _chat_completion(self, provider: ProviderConfig, messages: List[Dict[str, str]],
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
                if exc.code == 429:
                    _mark_rate_limited(provider.name, self.cooldown_seconds)
                    raise NexusCoreError(
                        "{} returned HTTP 429".format(provider.name)
                    ) from exc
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
            "Odpowiedz rzeczowo po polsku, zaznacz niepewność i nie zmyślaj. "
            "Pisz zwięźle."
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
        answers, errors, raced_names = await self._collect_parallel_answers(messages)

        if not answers:
            summary = "; ".join(item["model"] + ": " + item["error"] for item in errors)
            raise NexusCoreError("All free models failed: " + summary[:500])

        # Fast path: one answer → skip judge (saves latency + free quota).
        if len(answers) == 1:
            only = answers[0]
            return {
                "answer": only["answer"],
                "models_used": [only["model"]],
                "model_answers": answers,
                "synthesis_model": None,
                "errors": errors,
                "raced_models": raced_names,
                "soft_deadline_seconds": self.soft_deadline_seconds,
                "soft_deadline_skipped": sum(
                    1 for item in errors if "soft-deadline skip" in item.get("error", "")
                ),
                "mode": "fast_single",
                "free_tier_notice": (
                    "Szybka ścieżka: jeden darmowy model odpowiedział, bez syntezy. "
                    "Pula ma więcej modeli na wypadek limitów; po 429 model dostaje cooldown."
                ),
            }

        judge = next(
            (p for p in self.providers if p.name == self.judge_provider and
             any(a["model"] == p.name for a in answers)),
            None,
        )
        if judge is None:
            judge = next(p for p in self.providers if any(a["model"] == p.name for a in answers))

        # If the preferred judge is cooling down, prefer any answering model that is free.
        if not _is_available(judge.name):
            alt = next(
                (
                    p for p in self.providers
                    if any(a["model"] == p.name for a in answers) and _is_available(p.name)
                ),
                None,
            )
            if alt is not None:
                judge = alt

        synthesis_system = (
            "Jesteś NEXUS CORE, modułem syntezy. Połącz odpowiedzi kilku modeli "
            "w jedną najlepszą odpowiedź po polsku. Oceń zgodność i sprzeczności. "
            "Nie dopisuj faktów, których nie ma w odpowiedziach ani których nie "
            "jesteś pewien. Jeśli modele się nie zgadzają, zaznacz to. Nie wybieraj "
            "odpowiedzi tylko dlatego, że jest dłuższa. Pisz zwięźle. "
            "Zwróć samą końcową odpowiedź."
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
            fallback = next(
                (item for item in answers if item["model"] == judge.name),
                answers[0],
            )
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
            "raced_models": raced_names,
            "soft_deadline_seconds": self.soft_deadline_seconds,
            "soft_deadline_skipped": skipped,
            "mode": "race_synthesize",
            "free_tier_notice": (
                "Wyścig {} z puli darmowych modeli, soft deadline {}s. "
                "Po HTTP 429 model ma cooldown {}s, żeby czat nie stał w miejscu."
            ).format(
                self.race_size,
                self.soft_deadline_seconds,
                self.cooldown_seconds,
            ),
        }
