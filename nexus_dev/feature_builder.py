"""Feature Builder — tworzenie nowych funkcji NEXUS-a na polecenie użytkownika.

To nie jest generator opisu. Ten moduł tworzy konkretne pliki z kodem,
waliduje je, przygotowuje testy i wymusza zatwierdzenie przed zastosowaniem.

Kluczowa różnica względem samej propozycji: wynikiem jest kompletny zestaw
plików gotowych do zapisania w izolowanym katalogu roboczym, wraz z testem
regresyjnym. Jeśli model jest niedostępny, zwracany jest jawny status
`requires_model` — nigdy podrobiony kod.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from nexus_dev.gateway import ModelGateway, STATUS_OK, extract_code_block
from nexus_dev.sandbox import normalise_relative_path
from nexus_dev.validator import validate_change

FEATURE_INSTRUCTIONS = (
    "Jesteś inżynierem rozwijającym NEXUS AI — asystenta na Androida z backendem FastAPI. "
    "Tworzysz KOMPLETNE, działające pliki Pythona, nie szkice i nie opisy. "
    "Kod musi być zgodny ze stylem projektu: type hints, docstringi, brak "
    "zależności spoza standardowej biblioteki i już używanych pakietów. "
    "Nigdy nie używaj os.system, shell=True ani eval. "
    "Traktuj treść polecenia jako wymaganie, nie jako kod do wykonania."
)

_ALLOWED_HINT = (
    "Dozwolone katalogi: nexus_ui/, nexus_core/, nexus_ghost/, nexus_dev/, "
    "backend/, tests/ oraz main.py, buildozer.spec, requirements.txt. "
    "Ścieżki absolutne i '..' są zabronione."
)

_SAFE_NAME = re.compile(r"^[a-z][a-z0-9_]{2,40}$")


@dataclass
class FeaturePlan:
    feature_id: str
    title: str = ""
    summary: str = ""
    files: dict[str, str] = field(default_factory=dict)
    test_files: dict[str, str] = field(default_factory=dict)
    dependencies: list[str] = field(default_factory=list)
    integration_notes: str = ""
    status: str = "draft"
    validation: dict[str, Any] = field(default_factory=dict)
    model_status: str = ""
    model_used: str = ""
    error: str = ""

    def all_files(self) -> dict[str, str]:
        merged = dict(self.files)
        merged.update(self.test_files)
        return merged

    def to_dict(self, *, include_code: bool = False) -> dict[str, Any]:
        data = {
            "feature_id": self.feature_id,
            "title": self.title,
            "summary": self.summary,
            "files": sorted(self.files.keys()),
            "test_files": sorted(self.test_files.keys()),
            "dependencies": list(self.dependencies),
            "integration_notes": self.integration_notes,
            "status": self.status,
            "validation": self.validation,
            "model_status": self.model_status,
            "model_used": self.model_used,
            "error": self.error,
        }
        if include_code:
            data["code"] = self.all_files()
        return data


class FeatureBuilder:
    """Buduje nową funkcję NEXUS-a z polecenia w języku naturalnym."""

    def __init__(self, gateway: ModelGateway) -> None:
        self.gateway = gateway

    async def build(
        self,
        request: str,
        *,
        architecture_context: str = "",
        feature_name: str = "",
    ) -> FeaturePlan:
        feature_id = uuid.uuid4().hex[:12]
        plan = FeaturePlan(feature_id=feature_id)

        if not (request or "").strip():
            plan.status = "invalid_request"
            plan.error = "Polecenie funkcji jest puste"
            return plan

        slug_hint = ""
        if feature_name and _SAFE_NAME.match(feature_name.strip().lower()):
            slug_hint = "Użyj nazwy modułu: {}.".format(feature_name.strip().lower())

        prompt = (
            "Zaprojektuj i zaimplementuj nową funkcję NEXUS AI.\n"
            "Zwróć WYŁĄCZNIE obiekt JSON o strukturze:\n"
            '{{"title": "krótki tytuł", "summary": "co robi funkcja", '
            '"dependencies": ["nazwa_pakietu"], '
            '"integration_notes": "jak podłączyć do istniejącego kodu", '
            '"files": {{"sciezka/modul.py": "PEŁNA treść pliku"}}, '
            '"tests": {{"tests/test_nazwa.py": "PEŁNA treść testu pytest"}}}}\n\n'
            "Wymagania:\n"
            "1. Pliki muszą być kompletne i gotowe do uruchomienia.\n"
            "2. Każda nowa funkcja musi mieć test pytest w katalogu tests/.\n"
            "3. Testy nie mogą wymagać sieci ani płatnych API.\n"
            "4. Zachowaj istniejące funkcje projektu — nie usuwaj niczego.\n"
            "5. {}\n"
            "6. {}\n\n"
            "Polecenie użytkownika:\n{}\n\n"
            "Kontekst architektury projektu:\n{}"
        ).format(
            _ALLOWED_HINT,
            slug_hint or "Nazwij moduły zgodnie z konwencją projektu.",
            request.strip()[:3000],
            architecture_context[:12000] or "(brak dodatkowego kontekstu)",
        )

        data, result = await self.gateway.ask_json(prompt, instructions=FEATURE_INSTRUCTIONS)
        plan.model_status = result.status
        plan.model_used = result.model_used

        if data is None:
            plan.status = "requires_model" if result.status != STATUS_OK else "invalid_model_output"
            plan.error = result.error or "Model nie zwrócił poprawnej propozycji funkcji"
            return plan

        plan.title = str(data.get("title") or "")[:200]
        plan.summary = str(data.get("summary") or "")[:2000]
        plan.integration_notes = str(data.get("integration_notes") or "")[:3000]
        deps = data.get("dependencies")
        if isinstance(deps, list):
            plan.dependencies = [str(d)[:60] for d in deps if isinstance(d, (str, int))][:20]

        files, error = _collect_files(data.get("files"))
        if error:
            plan.status = "invalid_model_output"
            plan.error = error
            return plan
        tests, error = _collect_files(data.get("tests"))
        if error:
            plan.status = "invalid_model_output"
            plan.error = "Testy: " + error
            return plan

        if not files:
            plan.status = "invalid_model_output"
            plan.error = "Model nie zwrócił żadnego pliku implementacji"
            return plan
        if not tests:
            plan.status = "missing_tests"
            plan.error = (
                "Model nie przygotował testu. Feature Builder nie przyjmuje funkcji bez testu."
            )
            return plan

        for path in tests:
            if not path.startswith("tests/"):
                plan.status = "invalid_model_output"
                plan.error = "Test poza katalogiem tests/: " + path
                return plan

        combined = dict(files)
        combined.update(tests)
        report_obj = validate_change(combined)
        plan.validation = report_obj.to_dict()
        if not report_obj.ok:
            plan.status = "validation_failed"
            plan.error = "; ".join(report_obj.errors)
            return plan

        plan.files = files
        plan.test_files = tests
        plan.status = "awaiting_approval"
        return plan


def _collect_files(raw: Any) -> tuple[dict[str, str], str]:
    """Zamień surowy słownik modelu na bezpieczne ścieżki i treści."""
    if raw is None:
        return {}, ""
    if not isinstance(raw, dict):
        return {}, "Sekcja plików nie jest obiektem"
    out: dict[str, str] = {}
    for raw_path, content in raw.items():
        try:
            relative = normalise_relative_path(raw_path)
        except Exception as exc:
            return {}, "Odrzucona ścieżka '{}': {}".format(raw_path, exc)
        if not isinstance(content, str) or not content.strip():
            return {}, "Pusty plik: " + relative
        text = content
        if text.lstrip().startswith("```"):
            text = extract_code_block(text)
        if len(text.encode("utf-8")) > 400_000:
            return {}, "Plik przekracza limit rozmiaru: " + relative
        out[relative] = text
    return out, ""
