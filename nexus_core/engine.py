"""NEXUS CORE: free-tier-only multi-model orchestration.

API keys belong on the backend, never in the Android APK.

Speed + quota goals (free tier):
- Keep a pool of verified free models, but race only a small healthy subset
  per question so we stay fast and burn less free quota.
- Soft deadline + short grace after the first answer: do not wait for stragglers.
- Skip the judge call when only one model answered.
- After HTTP 429, cool that provider down so the next request tries someone else.

Accuracy goal (quality=precise):
- Race several healthy models in parallel, wait for multiple answers, then
  synthesize the best reply (original NEXUS multi-model product goal).
"""
from __future__ import annotations

import asyncio
import hashlib
import http.client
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
    # @cf/nvidia/nemotron-3-120b-a12b was deprecated on 2026-11-20 (HTTP 410).
    "@cf/mistralai/mistral-small-3.1-24b-instruct",
}
_MAX_TIMEOUT_SECONDS = 120
_MAX_RESPONSE_BYTES = 1_000_000
# Retry transient server/network issues once. Do NOT retry 429 — it wastes time
# and free quota while the provider is already telling us to back off.
_RETRYABLE_HTTP = {408, 500, 502, 503, 504}
_RETRY_BACKOFF_SECONDS = 0.4
_DEFAULT_COOLDOWN_SECONDS = 60
# Cloudflare in front of Groq returns HTTP 403 "error code: 1010" for the
# default Python-urllib User-Agent. A stable product UA reaches the API.
_USER_AGENT = "nexus-ai-backend/1.0"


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
_CACHE_LOCK = threading.Lock()
# Identical short retries (double-taps) should not burn free quota again.
_ANSWER_CACHE: Dict[str, tuple[float, Dict[str, Any]]] = {}
_ANSWER_CACHE_MAX = 64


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
    """Reset cooldown / cache / rotation state between unit tests."""
    global _RACE_ROTATION
    with _HEALTH_LOCK:
        _COOLDOWN_UNTIL.clear()
    with _CACHE_LOCK:
        _ANSWER_CACHE.clear()
    _RACE_ROTATION = 0


def cooldown_snapshot() -> Dict[str, Any]:
    """Public, secret-free view of provider cooldowns for /health diagnostics."""
    now = time.monotonic()
    with _HEALTH_LOCK:
        active = {
            name: max(0, int(until - now))
            for name, until in _COOLDOWN_UNTIL.items()
            if until > now
        }
    return {
        "providers_cooling": len(active),
        "cooldown_seconds_remaining": active,
        "answer_cache_entries": len(_ANSWER_CACHE),
    }


def _env_float(name: str, default: float, *, minimum: float, maximum: float) -> float:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = float(str(raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("{} must be a number".format(name)) from exc
    if value < minimum or value > maximum:
        raise ValueError(
            "{} must be between {} and {}".format(name, minimum, maximum)
        )
    return value


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    now = time.monotonic()
    with _CACHE_LOCK:
        item = _ANSWER_CACHE.get(key)
        if item is None:
            return None
        expires, payload = item
        if expires <= now:
            _ANSWER_CACHE.pop(key, None)
            return None
        return dict(payload)


def _cache_put(key: str, payload: Dict[str, Any], ttl_seconds: int) -> None:
    if ttl_seconds <= 0:
        return
    expires = time.monotonic() + ttl_seconds
    with _CACHE_LOCK:
        if len(_ANSWER_CACHE) >= _ANSWER_CACHE_MAX:
            # Drop the soonest-expiring entry.
            oldest = min(_ANSWER_CACHE.items(), key=lambda kv: kv[1][0])[0]
            _ANSWER_CACHE.pop(oldest, None)
        _ANSWER_CACHE[key] = (expires, dict(payload))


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
        max_tokens: int = 4096,
        soft_deadline_seconds: int = 12,
        min_answers_before_synthesis: int = 1,
        race_size: int = 2,
        extra_answer_wait_seconds: int = 0,
        cooldown_seconds: int = _DEFAULT_COOLDOWN_SECONDS,
        hedge_delay_seconds: float = 1.2,
        cache_ttl_seconds: int = 90,
        config_warnings: Optional[List[Dict[str, str]]] = None,
    ) -> None:
        self.providers = list(providers)
        self.judge_provider = judge_provider
        # Secret-free diagnostics for skipped environment entries.
        self.config_warnings = list(config_warnings or [])
        if max_tokens < 256 or max_tokens > 8192:
            raise ValueError("max_tokens must be between 256 and 8192")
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
        if hedge_delay_seconds < 0 or hedge_delay_seconds > _MAX_TIMEOUT_SECONDS:
            raise ValueError("hedge_delay_seconds is out of range")
        if cache_ttl_seconds < 0 or cache_ttl_seconds > 3600:
            raise ValueError("cache_ttl_seconds is out of range")
        self.soft_deadline_seconds = soft_deadline_seconds
        self.min_answers_before_synthesis = min_answers_before_synthesis
        self.race_size = race_size
        self.extra_answer_wait_seconds = extra_answer_wait_seconds
        self.cooldown_seconds = cooldown_seconds
        self.hedge_delay_seconds = hedge_delay_seconds
        self.cache_ttl_seconds = cache_ttl_seconds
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
        """Load NEXUS_FREE_MODELS JSON; secrets are read from named env vars.

        Invalid or incomplete providers (empty key, placeholder Cloudflare account,
        unknown model id) are skipped so a half-finished Render config cannot brick
        the healthy free models that already work.
        """
        raw = os.environ.get("NEXUS_FREE_MODELS", "[]")
        try:
            entries = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("NEXUS_FREE_MODELS must contain valid JSON") from exc
        if not isinstance(entries, list):
            raise ValueError("NEXUS_FREE_MODELS must be a JSON list")

        providers: List[ProviderConfig] = []
        config_warnings: List[Dict[str, str]] = []
        for index, item in enumerate(entries):
            if not isinstance(item, dict):
                config_warnings.append({"provider": "entry-{}".format(index), "reason": "entry must be an object"})
                continue
            raw_name = item.get("name", "")
            provider_label = str(raw_name)[:64] if raw_name else "entry-{}".format(index)
            key_name = item.get("api_key_env", "")
            if not isinstance(key_name, str) or not key_name.strip():
                config_warnings.append({"provider": provider_label, "reason": "api_key_env is missing"})
                continue
            raw_timeout = item.get("timeout_seconds", 25)
            if isinstance(raw_timeout, bool) or not isinstance(raw_timeout, int):
                config_warnings.append({"provider": provider_label, "reason": "timeout_seconds must be an integer"})
                continue
            api_key = os.environ.get(key_name.strip(), "")
            if not isinstance(api_key, str):
                api_key = ""
            if not api_key:
                config_warnings.append({"provider": provider_label, "reason": "configured API key environment variable is empty"})
                continue
            candidate = ProviderConfig(
                name=str(item.get("name", "")),
                base_url=str(item.get("base_url", "")).strip().rstrip("/"),
                api_key=api_key,
                model=str(item.get("model", "")),
                free_tier_only=item.get("free_tier_only") is True,
                timeout_seconds=raw_timeout,
            )
            try:
                candidate.validate()
            except ValueError as exc:
                # Keep healthy providers available, but make skipped entries observable.
                config_warnings.append({"provider": provider_label, "reason": str(exc)[:180]})
                continue
            providers.append(candidate)

        judge = os.environ.get("NEXUS_JUDGE_PROVIDER") or None
        if judge and judge not in {p.name for p in providers}:
            judge = None

        return cls(
            providers,
            judge_provider=judge,
            # 700 cut long answers mid-word; 4096 leaves room for a ~1500-word
            # answer plus Cloudflare reasoning tokens.
            max_tokens=_env_int("NEXUS_MAX_TOKENS", 4096, minimum=256, maximum=8192),
            soft_deadline_seconds=_env_int(
                "NEXUS_SOFT_DEADLINE_SECONDS", 12, minimum=1, maximum=_MAX_TIMEOUT_SECONDS
            ),
            min_answers_before_synthesis=_env_int(
                "NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS", 1, minimum=1, maximum=32
            ),
            race_size=_env_int("NEXUS_RACE_SIZE", 2, minimum=1, maximum=32),
            extra_answer_wait_seconds=_env_int(
                "NEXUS_EXTRA_ANSWER_WAIT_SECONDS", 0, minimum=0, maximum=_MAX_TIMEOUT_SECONDS
            ),
            cooldown_seconds=_env_int(
                "NEXUS_PROVIDER_COOLDOWN_SECONDS",
                _DEFAULT_COOLDOWN_SECONDS,
                minimum=1,
                maximum=3600,
            ),
            hedge_delay_seconds=_env_float(
                "NEXUS_HEDGE_DELAY_SECONDS", 1.2, minimum=0.0, maximum=float(_MAX_TIMEOUT_SECONDS)
            ),
            cache_ttl_seconds=_env_int(
                "NEXUS_ANSWER_CACHE_TTL_SECONDS", 90, minimum=0, maximum=3600
            ),
            config_warnings=config_warnings,
        )

    def _provider_sort_key(self, provider: ProviderConfig) -> tuple:
        # Prefer Groq (usually lower latency on free tier), then shorter timeouts.
        groq_rank = 0 if provider.host == "api.groq.com" else 1
        return (groq_rank, provider.timeout_seconds, provider.name)

    def _select_race_providers(
        self,
        race_size: Optional[int] = None,
        *,
        rotate_backups: bool = True,
    ) -> List[ProviderConfig]:
        """Primary is fastest; precise mode keeps the fastest subset deterministic."""
        global _RACE_ROTATION
        available = [p for p in self.providers if _is_available(p.name)]
        # A cooldown is a hard stop, not merely a ranking hint.
        ordered = sorted(available, key=self._provider_sort_key)
        if not ordered:
            return []
        effective = self.race_size if race_size is None else race_size
        size = min(effective, len(ordered))
        primary = ordered[0]
        if size == 1:
            return [primary]
        rest = ordered[1:]
        if not rest:
            return [primary]
        if rotate_backups:
            start = _RACE_ROTATION % len(rest)
            _RACE_ROTATION = (_RACE_ROTATION + 1) % len(rest)
            ordered_backups = rest[start:] + rest[:start]
        else:
            ordered_backups = rest
        return [primary] + ordered_backups[: size - 1]

    def _launch(self, provider: ProviderConfig, messages: List[Dict[str, str]]) -> Future:
        return _PROVIDER_POOL.submit(
            self._chat_completion, provider, messages, self.max_tokens
        )

    def _collect_from_providers(
        self,
        providers: Sequence[ProviderConfig],
        messages: List[Dict[str, str]],
        *,
        min_answers: Optional[int] = None,
        extra_wait: Optional[float] = None,
        hedge_delay: Optional[float] = None,
        soft_deadline: Optional[int] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]]]:
        """Collect answers from a race subset.

        Fast path (min_answers=1): hedged — primary first; backup only if slow.
        Precise path (min_answers>1): start the whole subset in parallel so NEXUS
        can synthesize across models (original product goal).
        """
        answers: List[Dict[str, str]] = []
        errors: List[Dict[str, str]] = []
        if not providers or (cancel_event is not None and cancel_event.is_set()):
            return answers, errors

        providers = list(providers)
        future_map: Dict[Future, ProviderConfig] = {}
        pending: set = set()
        not_started = list(providers[1:])
        primary = providers[0]
        primary_future = self._launch(primary, messages)
        future_map[primary_future] = primary
        pending.add(primary_future)

        soft_deadline_s = self.soft_deadline_seconds if soft_deadline is None else soft_deadline
        hedge_delay_s = self.hedge_delay_seconds if hedge_delay is None else hedge_delay
        extra_wait_s = (
            float(self.extra_answer_wait_seconds) if extra_wait is None else float(extra_wait)
        )
        min_ready = min(
            self.min_answers_before_synthesis if min_answers is None else min_answers,
            len(providers),
        )
        # Accuracy mode: launch every raced provider immediately for synthesis.
        if min_ready > 1 and not_started:
            while not_started and not (cancel_event is not None and cancel_event.is_set()):
                backup = not_started.pop(0)
                fut = self._launch(backup, messages)
                future_map[fut] = backup
                pending.add(fut)

        deadline = time.monotonic() + soft_deadline_s
        hedge_at = time.monotonic() + hedge_delay_s
        first_answer_at: Optional[float] = None
        started_names = {future_map[f].name for f in future_map}

        while pending or not_started:
            if cancel_event is not None and cancel_event.is_set():
                break
            now = time.monotonic()
            remaining = deadline - now

            # Enough answers (+ optional grace) → stop waiting for stragglers.
            if (
                first_answer_at is not None
                and len(answers) >= min_ready
                and (now - first_answer_at) >= extra_wait_s
            ):
                break
            # The deadline is a hard stop even when no provider has answered.
            # Do not keep waiting for provider-level timeouts after the request budget.
            if remaining <= 0:
                break

            # Hedge (fast mode): primary is slow / no answer yet → start backups.
            if (
                not_started
                and not answers
                and now >= hedge_at
                and not (cancel_event is not None and cancel_event.is_set())
            ):
                while not_started and not (cancel_event is not None and cancel_event.is_set()):
                    backup = not_started.pop(0)
                    fut = self._launch(backup, messages)
                    future_map[fut] = backup
                    pending.add(fut)
                    started_names.add(backup.name)

            if not pending:
                if not_started and not answers and not (cancel_event is not None and cancel_event.is_set()):
                    # Primary finished with error before hedge — start backups now.
                    while not_started and not (cancel_event is not None and cancel_event.is_set()):
                        backup = not_started.pop(0)
                        fut = self._launch(backup, messages)
                        future_map[fut] = backup
                        pending.add(fut)
                        started_names.add(backup.name)
                    continue
                break

            wait_timeout = remaining if remaining > 0 else 0.05
            if not answers and not_started and hedge_delay_s > 0:
                wait_timeout = min(wait_timeout, max(hedge_at - now, 0.01))
            # Apply the grace window only after the required answer count
            # has been reached. Missing independent answers still get the
            # remaining hard-deadline budget.
            if first_answer_at is not None and len(answers) >= min_ready:
                grace_left = extra_wait_s - (now - first_answer_at)
                if grace_left >= 0:
                    wait_timeout = min(wait_timeout, max(grace_left, 0.01))
            if cancel_event is not None:
                wait_timeout = min(wait_timeout, 0.1)

            done, pending = wait(
                pending,
                timeout=wait_timeout,
                return_when=FIRST_COMPLETED,
            )
            if not done:
                # The first answer alone is not enough to end precise mode.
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
            errors.append({
                "model": provider.name,
                "error": "{} soft-deadline skip".format(provider.name),
            })
        for provider in not_started:
            errors.append({
                "model": provider.name,
                "error": "{} hedge-not-needed skip".format(provider.name),
            })

        return answers, errors

    async def _collect_parallel_answers(
        self,
        messages: List[Dict[str, str]],
        *,
        race_size: Optional[int] = None,
        min_answers: Optional[int] = None,
        extra_wait: Optional[float] = None,
        hedge_delay: Optional[float] = None,
        soft_deadline: Optional[int] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]], List[str]]:
        """Race a healthy subset; if empty, try one backup wave."""
        return await asyncio.to_thread(
            self._collect_parallel_answers_sync,
            messages,
            race_size=race_size,
            min_answers=min_answers,
            extra_wait=extra_wait,
            hedge_delay=hedge_delay,
            soft_deadline=soft_deadline,
            cancel_event=cancel_event,
        )

    def _collect_parallel_answers_sync(
        self,
        messages: List[Dict[str, str]],
        *,
        race_size: Optional[int] = None,
        min_answers: Optional[int] = None,
        extra_wait: Optional[float] = None,
        hedge_delay: Optional[float] = None,
        soft_deadline: Optional[int] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> tuple[List[Dict[str, str]], List[Dict[str, str]], List[str]]:
        if cancel_event is not None and cancel_event.is_set():
            return [], [], []
        effective_race = self.race_size if race_size is None else race_size
        budget_seconds = self.soft_deadline_seconds if soft_deadline is None else soft_deadline
        request_deadline = time.monotonic() + budget_seconds
        required_answers = min(
            self.min_answers_before_synthesis if min_answers is None else min_answers,
            len(self.providers),
        )
        raced = self._select_race_providers(
            effective_race, rotate_backups=(race_size is None)
        )
        if not raced:
            # All providers are cooling down. Do not send another guaranteed 429.
            errors = [
                {
                    "model": provider.name,
                    "error": "cooldown active; provider request skipped",
                }
                for provider in self.providers
            ]
            return [], errors, []

        raced_names = [p.name for p in raced]
        backups_exist = any(p.name not in raced_names and _is_available(p.name) for p in self.providers)
        first_wave_budget = budget_seconds
        if required_answers > 1 and backups_exist:
            # Preserve half the precise-mode budget for untried providers.
            first_wave_budget = budget_seconds * 0.5

        answers, errors = self._collect_from_providers(
            raced,
            messages,
            min_answers=min_answers,
            extra_wait=extra_wait,
            hedge_delay=hedge_delay,
            soft_deadline=first_wave_budget,
            cancel_event=cancel_event,
        )

        if cancel_event is not None and cancel_event.is_set():
            return answers, errors, raced_names
        needed_answers = max(0, required_answers - len(answers))
        if needed_answers == 0:
            return answers, errors, raced_names

        # A partial first wave is not enough for precise synthesis. Try other
        # providers that remain outside cooldown, without retrying cooled ones.
        backups = [
            p for p in sorted(self.providers, key=self._provider_sort_key)
            if p.name not in raced_names and _is_available(p.name)
        ]
        remaining_budget = request_deadline - time.monotonic()
        if backups and remaining_budget > 0:
            wave = backups[: effective_race]
            more_answers, more_errors = self._collect_from_providers(
                wave,
                messages,
                min_answers=needed_answers,
                extra_wait=extra_wait,
                hedge_delay=hedge_delay,
                soft_deadline=remaining_budget,
                cancel_event=cancel_event,
            )
            answers.extend(more_answers)
            errors.extend(more_errors)
            raced_names.extend(p.name for p in wave)
        elif backups:
            errors.append({
                "model": "nexus-core",
                "error": "soft-deadline reached; backup wave skipped",
            })

        if len(answers) < required_answers:
            errors.append({
                "model": "nexus-core",
                "error": "insufficient independent model answers: {} of {} required".format(
                    len(answers), required_answers
                ),
            })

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

        headers = {
            "Authorization": "Bearer " + provider.api_key,
            "Content-Type": "application/json",
            "User-Agent": _USER_AGENT,
        }
        if provider.host == "openrouter.ai":
            # Optional but recommended by OpenRouter for free-tier routing.
            headers["HTTP-Referer"] = "https://github.com/maxims330/nexus-ai"
            headers["X-Title"] = "NEXUS AI"

        last_error: Optional[NexusCoreError] = None
        for attempt in range(2):
            request = urllib.request.Request(
                url,
                data=payload,
                headers=headers,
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
            except (urllib.error.URLError, TimeoutError, OSError,
                    http.client.HTTPException) as exc:
                # Includes resets / RemoteDisconnected / IncompleteRead while
                # reading the body; treat them like other transient failures.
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

    @staticmethod
    def _cache_key(
        question: str, context: str, instructions: str, quality: str = "fast"
    ) -> str:
        blob = json.dumps(
            {"q": question, "c": context, "i": instructions, "quality": quality},
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    @staticmethod
    def _quality_knobs(quality: str, provider_count: int) -> Dict[str, Any]:
        """Map user-facing quality to race/synthesis knobs (thread-safe, no self mutate)."""
        q = (quality or "fast").strip().lower()
        if q in {"precise", "dokladny", "dokładny", "accurate", "synteza"}:
            race = min(3, max(2, provider_count))
            return {
                "quality": "precise",
                "race_size": race,
                "min_answers": min(2, race),
                "extra_wait": 2.0,
                "hedge_delay": 0.0,
                # Groq/Cloudflare free endpoints can exceed 18s; precise mode
                # intentionally waits longer so slower independent answers can join.
                # Reserve one provider-timeout window for the primary race
                # and one for backups if the race cannot collect enough answers.
                "soft_deadline": 80,
            }
        return {
            "quality": "fast",
            "race_size": None,
            "min_answers": None,
            "extra_wait": None,
            "hedge_delay": None,
            "soft_deadline": None,
        }

    async def answer(
        self,
        question: str,
        *,
        context: str = "",
        instructions: str = "",
        quality: str = "fast",
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        question = (question or "").strip()
        if not question:
            raise ValueError("Question cannot be empty")

        knobs = self._quality_knobs(quality, len(self.providers))
        cache_key = self._cache_key(question, context, instructions, knobs["quality"])
        cached = _cache_get(cache_key)
        if cached is not None:
            cached = dict(cached)
            cached["mode"] = "cache_hit"
            cached["free_tier_notice"] = (
                "Trafinie w krótki cache — bez nowego zużycia darmowego limitu."
            )
            return cached

        system_prompt = (
            "Jesteś pomocnym, naturalnym asystentem AI w rozmowie z użytkownikiem. "
            "Odpowiedz rzeczowo po polsku, zaznacz niepewność i nie zmyślaj. "
            "Pisz jak w swobodnej rozmowie: na powitanie lub krótką uwagę wystarczą "
            "jedno-dwa zdania, bez listy możliwości i bez tabel. Nie używaj emoji, "
            "jeśli użytkownik sam ich nie używa. "
            "Domyślnie pisz zwięźle, ale gdy użytkownik prosi o długi lub "
            "szczegółowy tekst (np. esej, N słów, N akapitów), napisz go w całości "
            "w żądanej długości. Nie odmawiaj z powodu długości odpowiedzi."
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
        answers, errors, raced_names = await self._collect_parallel_answers(
            messages,
            race_size=knobs["race_size"],
            min_answers=knobs["min_answers"],
            extra_wait=knobs["extra_wait"],
            hedge_delay=knobs["hedge_delay"],
            soft_deadline=knobs["soft_deadline"],
            cancel_event=cancel_event,
        )
        if cancel_event is not None and cancel_event.is_set():
            raise asyncio.CancelledError

        if not answers:
            summary = "; ".join(item["model"] + ": " + item["error"] for item in errors)
            raise NexusCoreError("All free models failed: " + summary[:500])

        # Fast path: one answer → skip judge (saves latency + free quota).
        if len(answers) == 1:
            only = answers[0]
            mode = (
                "precise_parallel"
                if knobs["quality"] == "precise"
                else "hedged_fast"
            )
            notice = (
                "Tryb dokładny: udało się zebrać tylko 1 odpowiedź — synteza pominięta."
                if knobs["quality"] == "precise"
                else (
                    "Hedged free path: zwykle 1 szybki model; backup tylko gdy pierwszy "
                    "się wlecze. Po 429 cooldown; powtórka pytania może iść z cache."
                )
            )
            result = {
                "answer": only["answer"],
                "models_used": [only["model"]],
                "model_answers": answers,
                "synthesis_model": None,
                "errors": errors,
                "raced_models": raced_names,
                "soft_deadline_seconds": (
                    knobs["soft_deadline"]
                    if knobs["soft_deadline"] is not None
                    else self.soft_deadline_seconds
                ),
                "soft_deadline_skipped": sum(
                    1 for item in errors if "soft-deadline skip" in item.get("error", "")
                ),
                "hedge_not_needed": sum(
                    1 for item in errors if "hedge-not-needed" in item.get("error", "")
                ),
                "mode": mode,
                "quality": knobs["quality"],
                "free_tier_notice": notice,
            }
            _cache_put(cache_key, result, self.cache_ttl_seconds)
            return result

        if cancel_event is not None and cancel_event.is_set():
            raise asyncio.CancelledError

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
            "odpowiedzi tylko dlatego, że jest dłuższa. Pisz zwięźle, chyba że "
            "użytkownik prosi o długi tekst — wtedy zachowaj pełną żądaną długość. "
            "Zachowaj naturalny, swobodny styl; nie zamieniaj prozy w tabelę i nie "
            "dodawaj list możliwości ani emoji, jeśli pytanie ich nie wymaga. "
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
        soft_deadline_value = (
            knobs["soft_deadline"]
            if knobs["soft_deadline"] is not None
            else self.soft_deadline_seconds
        )
        if knobs["quality"] == "precise":
            mode = "precise_synthesize"
            notice = (
                "Tryb dokładny: kilka modeli równolegle + synteza najlepszej odpowiedzi. "
                "Soft deadline {}s; zużywa więcej darmowego limitu niż tryb szybki."
            ).format(soft_deadline_value)
        else:
            mode = "hedged_synthesize"
            notice = (
                "Hedged free path (delay {}s): backup tylko gdy primary jest wolny. "
                "Soft deadline {}s, cooldown po 429: {}s."
            ).format(
                self.hedge_delay_seconds,
                soft_deadline_value,
                self.cooldown_seconds,
            )
        result = {
            "answer": final_answer,
            "models_used": [item["model"] for item in answers],
            "model_answers": answers,
            "synthesis_model": synthesis_model,
            "errors": errors,
            "raced_models": raced_names,
            "soft_deadline_seconds": soft_deadline_value,
            "soft_deadline_skipped": skipped,
            "hedge_not_needed": sum(
                1 for item in errors if "hedge-not-needed" in item.get("error", "")
            ),
            "mode": mode,
            "quality": knobs["quality"],
            "free_tier_notice": notice,
        }
        _cache_put(cache_key, result, self.cache_ttl_seconds)
        return result
