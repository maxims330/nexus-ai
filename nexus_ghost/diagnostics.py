"""STAGE 1 Ghost Hand diagnostics — analyze only, never mutate systems."""
from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


_SECRET_RE = re.compile(
    r"(?i)(bearer\s+[a-z0-9._\-]+|api[_-]?key\s*[:=]\s*[^\s,;]+|"
    r"gsk_[a-z0-9]+|sk-[a-z0-9]+|xai-[a-z0-9]+|cf_[a-z0-9]+)"
)

_DIAG_INTENT = re.compile(
    r"(?i)\b("
    r"zdiagnozuj|diagnoz|raport diagnostyczny|ghost hand|"
    r"sprawdź nexus|sprawdz nexus|status provider"
    r")\b"
)


@dataclass
class DiagnosticReport:
    ok: bool
    summary: str
    findings: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    provider_health: Dict[str, Any] = field(default_factory=dict)
    models_configured: bool = False
    auth_required: bool = False
    stage: str = "diagnostics-only"

    def as_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def as_chat_reply(self) -> str:
        lines = [
            "NEXUS Ghost Hand — raport diagnostyczny (tryb tylko do odczytu).",
            self.summary,
            "",
            "Ustalenia:",
        ]
        for item in self.findings:
            lines.append("- " + item)
        if self.recommendations:
            lines.append("")
            lines.append("Rekomendacje:")
            for item in self.recommendations:
                lines.append("- " + item)
        lines.append("")
        lines.append(
            "Naprawy automatyczne (patch/publish) nie są włączone na tej gałęzi głównej. "
            "Pełny AutoRepair pozostaje na feature/nexus-models-ghost-hand."
        )
        return "\n".join(lines)


def is_diagnostic_intent(message: str) -> bool:
    return bool(_DIAG_INTENT.search(message or ""))


def redact(text: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", text or "")


def _provider_inventory() -> List[str]:
    """List configured provider names/models without exposing secrets."""
    import json

    raw = os.environ.get("NEXUS_FREE_MODELS", "[]")
    try:
        entries = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if not isinstance(entries, list):
        return []
    rows = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip() or "?"
        model = str(item.get("model") or "").strip() or "?"
        key_env = str(item.get("api_key_env") or "").strip()
        key_present = bool(key_env and os.environ.get(key_env))
        rows.append(
            "{} → {} (sekret {}: {})".format(
                name,
                model,
                key_env or "brak",
                "obecny" if key_present else "BRAK",
            )
        )
    return rows


def run_diagnostics(client_notes: str = "") -> DiagnosticReport:
    """Inspect local process configuration without shelling out or mutating git."""
    findings: List[str] = []
    recommendations: List[str] = []

    from backend.security import configured_api_key, models_configured, rate_limit_per_minute
    from nexus_core.health import GLOBAL_PROVIDER_HEALTH

    configured = models_configured()
    auth_required = bool(configured_api_key())
    health = GLOBAL_PROVIDER_HEALTH.snapshot()

    inventory = _provider_inventory()
    if inventory:
        findings.append("Skonfigurowani providerzy: " + "; ".join(inventory))
    else:
        findings.append("Brak czytelnej listy providerów w NEXUS_FREE_MODELS.")

    if configured:
        findings.append("Konfiguracja NEXUS_FREE_MODELS ładuje się poprawnie.")
    else:
        findings.append("Brak poprawnej konfiguracji modeli (NEXUS_FREE_MODELS / klucze).")
        recommendations.append(
            "Ustaw NEXUS_FREE_MODELS, GROQ_API_KEY i CLOUDFLARE_API_TOKEN w panelu Render."
        )

    if auth_required:
        findings.append("Ochrona /chat przez NEXUS_API_KEY jest włączona.")
    else:
        findings.append("NEXUS_API_KEY nie jest ustawiony — /chat jest otwarty dla posiadaczy URL.")
        recommendations.append(
            "Przed publicznym URL ustaw NEXUS_API_KEY i wpisz ten sam klucz w ustawieniach APK."
        )

    findings.append(
        "Limit żądań: {} / minutę na klucz klienta.".format(rate_limit_per_minute())
    )

    open_circuits = [name for name, info in health.items() if info.get("open")]
    if open_circuits:
        findings.append(
            "Otwarte bezpieczniki providerów (tymczasowo pomijane): "
            + ", ".join(open_circuits)
        )
        recommendations.append(
            "Odczekaj cooldown lub sprawdź limity free-tier u dostawców."
        )
    else:
        findings.append("Brak otwartych bezpieczników providerów w tym procesie.")

    notes = redact(client_notes).strip()
    if notes:
        findings.append("Notatki klienta (zredagowane): " + notes[:500])

    # Honest statement about Grok.
    findings.append(
        "Grok (api.x.ai) nie jest na allowliście free-tier — API jest płatne; "
        "subskrypcja konsumencka nie daje darmowego endpointu serwerowego."
    )

    ok = configured
    summary = (
        "Backend wygląda na gotowy do rozmów."
        if ok
        else "Backend działa, ale rozmowy /chat będą niedostępne bez konfiguracji modeli."
    )
    return DiagnosticReport(
        ok=ok,
        summary=summary,
        findings=findings,
        recommendations=recommendations,
        provider_health=health,
        models_configured=configured,
        auth_required=auth_required,
    )


def diagnostics_enabled() -> bool:
    raw = (os.environ.get("NEXUS_GHOST_DIAGNOSTICS") or "1").strip().lower()
    return raw not in {"0", "false", "no"}
