"""NEXUS CORE: free-tier-only multi-provider orchestration.

API keys belong on the backend, never in the Android APK.
Only verified free-compatible providers with a non-empty server key are loaded.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse


_FREE_HOSTS = {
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
    "@cf/google/gemma-4-26b-a4b-it",
    "@cf/openai/gpt-oss-120b",
    "@cf/openai/gpt-oss-20b",
    "@cf/qwen/qwen3.8-27b",
}
_ALLOWED_HOSTS = _FREE_HOSTS



_FREE_TIER_NOTICE = (
    "Działa na modelach skonfigurowanych na serwerze. "
    "Obowiązują limity darmowych endpointów i dostępność dostawców może się zmieniać."
)


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    api_key: str
    model: str
    free_tier_only: bool = True
    timeout_seconds: int = 35
    supports_vision: bool = False

    def validate(self) -> None:
        parsed = urlparse(self.base_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or parsed.username or parsed.password:
            raise ValueError("NEXUS providers must use a secure HTTPS URL")
        if parsed.port not in (None, 443):
            raise ValueError("NEXUS providers must use the standard HTTPS port")
        if host not in _ALLOWED_HOSTS:
            raise ValueError("Provider host is not on the NEXUS allowlist")
        if not self.name.strip() or not self.api_key or not self.model:
            raise ValueError("Provider name, API key and model are required")
        if self.timeout_seconds <= 0:
            raise ValueError("Provider timeout must be greater than zero")

        if not self.free_tier_only:
            raise ValueError("Free-compatible hosts must be marked free_tier_only")
        if host == "openrouter.ai" and not (
            self.model.endswith(":free") or self.model == "openrouter/free"
        ):
            raise ValueError("OpenRouter model must be a :free model or openrouter/free")
        if host == "api.groq.com" and self.model not in _GROQ_FREE_MODELS:
            raise ValueError("Groq model is not on the verified free-model allowlist")
        if host == "api.cloudflare.com":
            if self.model not in _CLOUDFLARE_FREE_MODELS:
                raise ValueError("Cloudflare model is not on the verified free-model allowlist")
            path_parts = parsed.path.strip("/").split("/")
            account_id = path_parts[3] if len(path_parts) == 6 else ""
            if (
                len(path_parts) != 6
                or path_parts[:3] != ["client", "v4", "accounts"]
                or path_parts[4:] != ["ai", "v1"]
                or not re.fullmatch(r"[a-fA-F0-9]{32}", account_id)
            ):
                raise ValueError(
                    "Cloudflare base_url must contain a valid 32-character account ID and end in /ai/v1"
                )


class NexusCoreError(RuntimeError):
    """Provider failure carrying structured data so the router can react correctly."""

    def __init__(self, message, kind="error", status=None, retry_after=None):
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.retry_after = retry_after


class NexusCore:
    """Ask configured models; optional multi-model synthesis for deep questions."""

    def __init__(
        self,
        providers: Iterable[ProviderConfig],
        judge_provider: Optional[str] = None,
        max_tokens: int = 1200,
        skipped: Optional[List[Dict[str, str]]] = None,
    ) -> None:
        self.providers = list(providers)
        self.judge_provider = judge_provider
        self.max_tokens = max_tokens
        self.skipped = list(skipped or [])
        # Lazy import to avoid circular dependency
        from nexus_core.smart_router import SmartRouter
        self.router = SmartRouter(self.providers)
        if not self.providers:
            raise ValueError("Configure at least one model with a non-empty API key")
        if len({p.name for p in self.providers}) != len(self.providers):
            raise ValueError("Provider names must be unique")
        for provider in self.providers:
            provider.validate()
        if judge_provider and judge_provider not in {p.name for p in self.providers}:
            raise ValueError("Judge provider must be one of the configured providers")

    @classmethod
    def from_env(cls) -> "NexusCore":
        entries, source = cls._load_model_entries()
        providers: List[ProviderConfig] = []
        skipped: List[Dict[str, str]] = []
        for item in entries:
            if not isinstance(item, dict):
                raise ValueError("Each model configuration must be an object")
            key_name = str(item.get("api_key_env", "") or "").strip()
            name = str(item.get("name", "") or "").strip()
            model = str(item.get("model", "") or "").strip()
            base_url = str(item.get("base_url", "") or "").rstrip("/")
            api_key = os.environ.get(key_name, "") if key_name else ""
            if not (api_key or "").strip():
                skipped.append(
                    {
                        "name": name or "(unnamed)",
                        "reason": "missing_api_key",
                        "api_key_env": key_name or "(none)",
                    }
                )
                continue
            free_flag = item.get("free_tier_only")
            host = (urlparse(base_url).hostname or "").lower()
            if free_flag is None:
                free_flag = host in _FREE_HOSTS
            providers.append(
                ProviderConfig(
                    name=name,
                    base_url=base_url,
                    api_key=api_key,
                    model=model,
                    free_tier_only=bool(free_flag),
                    timeout_seconds=int(item.get("timeout_seconds", 35)),
                    supports_vision=bool(item.get("supports_vision", False)),
                )
            )
        if not providers:
            raise ValueError(
                "No models available: every entry is missing its API key env value "
                "(checked {}).".format(source)
            )
        judge = os.environ.get("NEXUS_JUDGE_PROVIDER") or None
        if judge and judge not in {p.name for p in providers}:
            judge = providers[0].name
        return cls(providers, judge_provider=judge, skipped=skipped)

    @staticmethod
    def _load_model_entries() -> Tuple[list, str]:
        for env_name in ("NEXUS_MODELS", "NEXUS_FREE_MODELS"):
            raw = os.environ.get(env_name)
            if raw is None or not str(raw).strip():
                continue
            try:
                entries = json.loads(raw)
            except json.JSONDecodeError as err:
                raise ValueError(env_name + " must contain valid JSON") from err
            if not isinstance(entries, list):
                raise ValueError(env_name + " must be a JSON list")
            return entries, env_name
        return [], "NEXUS_MODELS|NEXUS_FREE_MODELS"

    @staticmethod
    def _request_headers(provider: ProviderConfig) -> Dict[str, str]:
        headers = {
            "Authorization": "Bearer " + provider.api_key,
            "Content-Type": "application/json",
            "User-Agent": "NEXUS-AI-Core/0.5",
        }
        host = (urlparse(provider.base_url).hostname or "").lower()
        if host == "openrouter.ai":
            headers["HTTP-Referer"] = os.environ.get(
                "NEXUS_OPENROUTER_REFERER", "https://github.com/maxims330/nexus-ai"
            )
            headers["X-Title"] = os.environ.get("NEXUS_OPENROUTER_TITLE", "NEXUS AI")
        return headers

    @staticmethod
    def _chat_completion(
        provider: ProviderConfig,
        messages: List[Dict[str, Any]],
        max_tokens: int,
    ) -> str:
        if not (provider.api_key or "").strip():
            raise NexusCoreError(
                "{} has an empty API key in the server environment".format(provider.name)
            )
        url = provider.base_url.rstrip("/") + "/chat/completions"
        payload = json.dumps(
            {
                "model": provider.model,
                "messages": messages,
                "temperature": 0.2,
                "max_tokens": max_tokens,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers=NexusCore._request_headers(provider),
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=provider.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            status = int(getattr(err, "code", 0) or 0)
            if status in (401, 403):
                kind = "config"
            elif status == 429:
                kind = "rate_limit"
            elif status in (500, 502, 503, 504, 408):
                kind = "outage"
            else:
                kind = "http"
            retry_after = None
            try:
                retry_after = err.headers.get("Retry-After") if err.headers else None
            except Exception:
                retry_after = None
            raise NexusCoreError(
                "{} provider_{} (HTTP {})".format(provider.name, kind, status),
                kind=kind,
                status=status,
                retry_after=retry_after,
            ) from err
        except (urllib.error.URLError, TimeoutError) as err:
            raise NexusCoreError(
                "{} provider_network_error: {}".format(provider.name, type(err).__name__),
                kind="network",
            ) from err
        except (UnicodeDecodeError, json.JSONDecodeError) as err:
            raise NexusCoreError("{} returned invalid JSON".format(provider.name)) from err
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as err:
            raise NexusCoreError(
                "{} returned an unexpected response".format(provider.name)
            ) from err
        if isinstance(content, list):
            content = "\n".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        if not isinstance(content, str) or not content.strip():
            raise NexusCoreError("{} returned an empty answer".format(provider.name))
        return content.strip()

    @staticmethod
    def _is_quick_message(question: str) -> bool:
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
        return len(normalized) > 180 or (len(normalized) > 90 and normalized.count("?") > 1)

    @staticmethod
    def _build_system_prompt(instructions: str = "") -> str:
        text = (instructions or "").strip()
        if text:
            return text
        return (
            "Jesteś NEXUS, stałym asystentem użytkownika. Odpowiadaj naturalnie "
            "i konkretnie po polsku. Nie zmyślaj faktów."
        )

    @staticmethod
    def _pick_best_worker_answer(answers: List[Dict[str, str]]) -> Dict[str, str]:
        non_empty = [item for item in answers if (item.get("answer") or "").strip()]
        pool = non_empty or answers
        return min(pool, key=lambda item: (len(item.get("answer") or ""), item.get("model") or ""))

    def list_models(self) -> List[Dict[str, Any]]:
        out = []
        for provider in self.providers:
            host = (urlparse(provider.base_url).hostname or "configured").lower()
            out.append(
                {
                    "id": provider.name,
                    "name": provider.name,
                    "model": provider.model,
                    "provider": host,
                    "supports_vision": bool(getattr(provider, "supports_vision", False)),
                    "free_tier_only": bool(provider.free_tier_only),
                }
            )
        return out

    async def answer(
        self,
        question: str,
        *,
        context: str = "",
        instructions: str = "",
        preferred_model: str = "auto",
        response_length: str = "balanced",
        user_content_override: Any = None,
        multi_brain: bool = False,
    ) -> Dict[str, Any]:
        question = (question or "").strip()
        if not question and user_content_override is None:
            raise ValueError("Question cannot be empty")

        system_prompt = self._build_system_prompt(instructions)

        if user_content_override is not None:
            user_content = user_content_override
        else:
            user_content = ""
            if context.strip():
                user_content += "KONTEKST WCZEŚNIEJSZEJ ROZMOWY:\n" + context.strip() + "\n\n"
            user_content += "AKTUALNE PYTANIE UŻYTKOWNIKA:\n" + question

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]
        token_limits = {"short": 450, "balanced": 1200, "detailed": 2000}
        max_tokens = token_limits.get(response_length, token_limits["balanced"])
        selected_provider = None
        if preferred_model and preferred_model != "auto":
            selected_provider = next(
                (
                    p
                    for p in self.providers
                    if p.name == preferred_model or p.model == preferred_model
                ),
                None,
            )
            if selected_provider is None:
                raise NexusCoreError("Selected model is not configured on this NEXUS server")

        is_multimodal = isinstance(user_content, list)
        vision_providers = [p for p in self.providers if bool(getattr(p, "supports_vision", False))]
        if is_multimodal:
            if selected_provider is not None and not bool(getattr(selected_provider, "supports_vision", False)):
                raise NexusCoreError(
                    "Wybrany model nie obsługuje analizy obrazów. Wybierz model z obsługą vision lub tryb automatyczny."
                )
            if selected_provider is None and not vision_providers:
                raise NexusCoreError(
                    "Na serwerze nie skonfigurowano modelu z obsługą obrazów."
                )
            eligible_providers = [selected_provider] if selected_provider else vision_providers
            if multi_brain:
                selected_providers = []
                seen_hosts = set()
                for candidate in eligible_providers:
                    candidate_host = (urlparse(candidate.base_url).hostname or "").lower()
                    if candidate_host in seen_hosts:
                        continue
                    selected_providers.append(candidate)
                    seen_hosts.add(candidate_host)
                    if len(selected_providers) >= 3:
                        break
            else:
                selected_providers = eligible_providers[:1]
        elif selected_provider is not None:
            selected_providers = [selected_provider]
        elif multi_brain or self._needs_deep_analysis(question):
            # Multi-Brain means independent providers, not several model IDs
            # sharing one vendor quota. Use at most one route per host.
            selected_providers = []
            seen_hosts = set()
            for candidate in self.providers:
                candidate_host = (urlparse(candidate.base_url).hostname or "").lower()
                if candidate_host in seen_hosts:
                    continue
                selected_providers.append(candidate)
                seen_hosts.add(candidate_host)
                if len(selected_providers) >= 3:
                    break
        else:
            selected_providers = self.router.select_for_request(
                preferred=selected_provider.name if selected_provider else None,
                require_vision=is_multimodal,
                max_attempts=1,
            ) or self.providers[:1]
        tasks = [
            asyncio.to_thread(self._chat_completion, provider, messages, max_tokens)
            for provider in selected_providers
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        answers: List[Dict[str, str]] = []
        errors: List[Dict[str, str]] = []
        for provider, result in zip(selected_providers, results):
            if isinstance(result, Exception):
                err_str = str(result)
                errors.append({"model": provider.name, "error": err_str,
                               "kind": getattr(result, "kind", "error")})
                # record_result sets the real cooldown for this provider, which
                # replaces the reservation. No separate release is needed here.
                self.router.record_result(
                    provider.name, success=False, error=err_str,
                    retry_after=getattr(result, "retry_after", None),
                )
            else:
                answers.append({"model": provider.name, "answer": result})
                # Success clears both the failure counter and the reservation,
                # so the provider is immediately usable by the next request
                # instead of staying parked for the full reservation window.
                self.router.record_result(provider.name, success=True)

        # Ordinary chat uses one primary model for speed, but a failed primary
        # must not take down the whole assistant when another provider is configured.
        # Image requests may only fail over to providers explicitly marked vision-capable.
        if not answers and selected_provider is None:
            # Prefer providers that are currently available according to circuit breaker
            available = self.router.available_providers()
            fallback_pool = [p for p in available if p in (vision_providers if is_multimodal else self.providers)]
            if not fallback_pool:
                fallback_pool = vision_providers if is_multimodal else self.providers
            attempted = {p.name for p in selected_providers}
            attempted_hosts = {
                (urlparse(p.base_url).hostname or "").lower() for p in selected_providers
            }
            # Prefer a genuinely independent provider before trying another model
            # behind the same gateway and consuming the same shared quota.
            fallback_order = [
                p for p in fallback_pool
                if p.name not in attempted
                and (urlparse(p.base_url).hostname or "").lower() not in attempted_hosts
            ] + [
                p for p in fallback_pool
                if p.name not in attempted
                and (urlparse(p.base_url).hostname or "").lower() in attempted_hosts
            ]
            for provider in fallback_order:
                if provider.name in attempted:
                    continue
                try:
                    fallback_answer = await asyncio.to_thread(
                        self._chat_completion, provider, messages, max_tokens
                    )
                except Exception as err:
                    errors.append({"model": provider.name, "error": str(err),
                                   "kind": getattr(err, "kind", "error")})
                    self.router.record_result(
                        provider.name, success=False, error=str(err),
                        retry_after=getattr(err, "retry_after", None),
                    )
                    continue
                answers.append({"model": provider.name, "answer": fallback_answer})
                break

        if not answers:
            # Every selected provider failed; record_result already replaced its
            # reservation with a real cooldown, so nothing is left parked.
            raise NexusCoreError(
                "All models failed: "
                + "; ".join(item["model"] + ": " + item["error"] for item in errors)
            )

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
            (
                p
                for p in self.providers
                if p.name == self.judge_provider and any(a["model"] == p.name for a in answers)
            ),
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
        except Exception as err:
            best = self._pick_best_worker_answer(answers)
            final_answer = best["answer"]
            synthesis_model = None
            errors.append({"model": "nexus-synthesis", "error": str(err)})

        return {
            "answer": final_answer,
            "models_used": [item["model"] for item in answers],
            "model_answers": answers,
            "synthesis_model": synthesis_model,
            "errors": errors,
            "free_tier_notice": _FREE_TIER_NOTICE,
        }
