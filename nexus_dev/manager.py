"""Menedżer silnika NEXUS DEV — spina wszystkie moduły w jeden przebieg.

Przepływ jest wymuszony w kodzie:

    1. build_change / propose_fix / build_feature  → propozycja
    2. approve (token)                             → zgoda użytkownika
    3. apply                                       → izolowany workspace + snapshot
    4. run_tests                                   → testy na kopii
    5. rollback                                    → przywrócenie stanu

Zmiana bez zgody nie zostanie zastosowana. Zmieniona treść unieważnia zgodę.
Odrzuconej zmiany nie da się zastosować. Wycofanie zmiany wymaga tego samego
tokenu, którym została zatwierdzona. Absolutne ścieżki nie trafiają do API.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Optional

from nexus_dev import reports as report_mod
from nexus_dev.approval import ApprovalStore
from nexus_dev.diagnostics import DiagnosticsCollector
from nexus_dev.errors import ApprovalRequired, DevEngineError
from nexus_dev.feature_builder import FeatureBuilder
from nexus_dev.gateway import ModelGateway
from nexus_dev.repair import RepairEngine
from nexus_dev.rollback import RollbackManager, RollbackStore
from nexus_dev.sandbox import ControlledWorkspace
from nexus_dev.test_engine import TestEngine
from nexus_dev.validator import validate_change


def _workspace_id(root: Path) -> str:
    """Stabilny identyfikator workspace bez ujawniania ścieżki absolutnej.

    Klient potrzebuje sposobu odwołania się do katalogu zmiany, ale nie
    może poznawać struktury systemu plików serwera. Zwracamy skrót SHA-256
    z nazwy katalogu — pozwala rozpoznać ten sam workspace, nie ujawnia
    gdzie leży.
    """
    import hashlib

    digest = hashlib.sha256(str(root).encode("utf-8")).hexdigest()
    return "ws-" + digest[:16]


class DevEngine:
    """Silnik AutoNaprawy i Samorozwoju działający po stronie backendu."""

    def __init__(
        self,
        workspace: Path,
        state_dir: Path,
        *,
        core: Any = None,
        test_timeout: int = 180,
    ) -> None:
        self.workspace = Path(workspace).resolve()
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.approvals = ApprovalStore(self.state_dir / "dev_approvals.db")
        self.rollback_store = RollbackStore(self.state_dir / "dev_rollback.db")
        self.rollbacks = RollbackManager(self.rollback_store)
        self.collector = DiagnosticsCollector(self.workspace)
        self.gateway = ModelGateway(core)
        self.repair_engine = RepairEngine(
            ControlledWorkspace(self.workspace, create=False), self.gateway
        )
        self.feature_builder = FeatureBuilder(self.gateway)
        self.test_timeout = int(test_timeout)
        self._lock = threading.Lock()
        self._applied: dict[str, dict[str, Any]] = {}
        # Odtwórz stan zastosowanych zmian po restarcie procesu.
        self._restore_applied_from_store()

    def _restore_applied_from_store(self) -> None:
        """Odtwórz _applied z trwałego magazynu po restarcie backendu.

        Bez tego po restarcie API zgłaszałoby „brak zapisanego stanu" mimo
        że workspace nadal leży na dysku — albo odwrotnie, deklarowało
        udany rollback, nie mając czym zarządzać.

        Workspace jest odtwarzany wyłącznie po walidacji: `ControlledWorkspace`
        odrzuca ścieżkę, która jest dowiązaniem albo wychodzi poza swój
        korzeń. Gdy katalog nie istnieje, wpis powstaje z `workspace=None`,
        żeby rollback zwrócił bezpieczny błąd zamiast deklarować sukces.
        """
        try:
            pending = self.rollback_store.list_snapshots()
        except Exception as exc:
            # Błąd odczytu nie jest cicho traktowany jak pusty magazyn.
            import logging

            logging.getLogger("nexus.dev").warning(
                "Nie udało się odtworzyć stanu z magazynu: %s", type(exc).__name__
            )
            return
        for entry in pending:
            change_id = entry.get("change_id")
            if not change_id:
                continue
            work_root = entry.get("workspace_root")
            workspace = None
            if work_root:
                try:
                    candidate = ControlledWorkspace(Path(work_root), create=False)
                except Exception:
                    candidate = None
                if candidate is not None and candidate.root.is_dir():
                    workspace = candidate
            self._applied[change_id] = {
                "workspace": workspace,
                "result": {
                    "change_id": change_id,
                    "applied": True,
                    "workspace_id": _workspace_id(Path(work_root)) if work_root else None,
                    "files_written": entry.get("applied_paths") or [],
                    "kind": "restored",
                },
            }

    # -- diagnostyka -----------------------------------------------------
    def diagnose(self, report: str = "", logs: Optional[str] = None) -> dict[str, Any]:
        """Zbierz diagnostykę projektu i zwróć raport techniczny."""
        diag = self.collector.collect(logs=logs)
        return {
            "branch": diag.current_branch,
            "head": diag.head_commit,
            "git_available": diag.git_available,
            "syntax_ok": diag.syntax_ok,
            "syntax_error_count": len(diag.syntax_errors),
            "syntax_errors": diag.syntax_errors[:20],
            "test_file_count": len(diag.test_files),
            "logs_provided": diag.logs_provided,
            "notes": diag.notes,
        }

    # -- AutoNaprawa -----------------------------------------------------
    async def analyze_and_plan(self, report: str, logs: Optional[str] = None) -> dict[str, Any]:
        """Wykrycie → diagnostyka → analiza → propozycja poprawki."""
        diag = self.collector.collect(logs=logs)
        diagnosis = await self.repair_engine.diagnose(diag.for_model(), report)
        plan = await self.repair_engine.propose_fix(diag.for_model(), report)
        result = plan.to_dict()
        result["diagnosis"] = diagnosis
        result["diagnostics"] = {
            "branch": diag.current_branch,
            "head": diag.head_commit,
            "syntax_ok": diag.syntax_ok,
            "test_file_count": len(diag.test_files),
        }
        if plan.status == "awaiting_approval":
            token = self.approvals.create(
                plan.plan_id,
                {"kind": "repair", "files": plan.proposed_files, "plan": result},
            )
            result["approval_required"] = True
            result["approval_token"] = token
            result["change_id"] = plan.plan_id
        return result

    # -- Samorozwój ------------------------------------------------------
    async def build_feature(
        self,
        request: str,
        *,
        architecture_context: str = "",
        feature_name: str = "",
    ) -> dict[str, Any]:
        """Zbuduj nową funkcję z polecenia w języku naturalnym."""
        plan = await self.feature_builder.build(
            request,
            architecture_context=architecture_context or self._architecture_context(),
            feature_name=feature_name,
        )
        result = plan.to_dict()
        if plan.status == "awaiting_approval":
            token = self.approvals.create(
                plan.feature_id,
                {"kind": "feature", "files": plan.all_files(), "plan": result},
            )
            result["approval_required"] = True
            result["approval_token"] = token
            result["change_id"] = plan.feature_id
        return result

    def _architecture_context(self) -> str:
        """Krótki opis architektury, aby model nie wymyślał struktury."""
        parts = ["Projekt NEXUS AI: aplikacja Kivy na Androida + backend FastAPI."]
        for name in ("nexus_ui", "nexus_core", "nexus_ghost", "nexus_dev", "backend", "tests"):
            directory = self.workspace / name
            if directory.is_dir():
                modules = sorted(
                    p.name for p in directory.glob("*.py") if p.name != "__init__.py"
                )
                parts.append("{}: {}".format(name, ", ".join(modules[:20]) or "(brak modułów)"))
        return "\n".join(parts)

    # -- zatwierdzanie ---------------------------------------------------
    def approve(self, change_id: str, token: str) -> dict[str, Any]:
        """Zatwierdź i zastosuj zmianę w izolowanym katalogu roboczym.

        Kolejność jest istotna: token jest zużywany atomowo, potem walidacja,
        potem zapis plików i snapshotu. Gdy zapis plików albo snapshotu
        zawiedzie, workspace jest usuwany, a wyjątek zgłaszany — silnik nie
        deklaruje sukcesu, którego nie ma.

        `workspace_root` jest przekazywany do magazynu, żeby po restarcie
        procesu silnik odnalazł właściwy katalog konkretnej zmiany.
        """
        record = self.approvals.get(change_id)
        if not record:
            raise ApprovalRequired("Nieznana zmiana: " + str(change_id))
        files = (record.get("payload") or {}).get("files") or {}
        if not isinstance(files, dict) or not files:
            raise ApprovalRequired("Zmiana nie zawiera plików do zastosowania")

        # Zużycie zgody jest atomowe i weryfikuje odcisk treści.
        payload = self.approvals.consume(change_id, token, files)

        report_obj = validate_change(files)
        if not report_obj.ok:
            raise DevEngineError("Walidacja nie przeszła: " + "; ".join(report_obj.errors))

        with self._lock:
            work = ControlledWorkspace.create_temp(
                prefix="nexus-dev-{}".format(change_id[:8]) + "-",
                source_root=self.workspace,
            )
            try:
                snapshot = work.snapshot(files.keys())
                applied_paths = []
                for relative, content in files.items():
                    existed = work.resolve_target(relative, allow_outside_prefixes=True).is_file()
                    if not existed:
                        snapshot.setdefault(relative, None)
                    work.write_text(relative, content)
                    applied_paths.append(relative)
                self.rollback_store.save_snapshot(
                    change_id, snapshot, applied_paths, workspace_root=str(work.root)
                )
            except Exception as exc:
                work.remove()
                raise DevEngineError(
                    "Nie udało się zastosować zmiany: {}".format(type(exc).__name__)
                ) from exc

            # Bezpieczeństwo: nie ujawniamy absolutnej ścieżki katalogu
            # tymczasowego. Klient dostaje identyfikator workspace i listę
            # zapisanych plików — wystarczające do dalszej pracy.
            result = {
                "change_id": change_id,
                "applied": True,
                "workspace_id": _workspace_id(work.root),
                "files_written": applied_paths,
                "kind": (payload.get("kind") or "repair"),
            }
            self._applied[change_id] = {"workspace": work, "result": result}
            self.approvals.mark_applied(change_id, result)
            return result

    def reject(self, change_id: str, token: str, reason: str = "") -> dict[str, Any]:
        """Odrzuć zmianę. Po odrzuceniu zastosowanie jest niemożliwe."""
        self.approvals.reject(change_id, token, reason)
        return {"change_id": change_id, "rejected": True, "reason": reason}

    # -- testy -----------------------------------------------------------
    def run_tests(self, change_id: str, targets: Optional[list[str]] = None) -> dict[str, Any]:
        """Uruchom testy na kopii zmiany. Zwraca prawdziwy wynik.

        Wykonanie wymaga zarejestrowanego runnera izolacji. Bez niego silnik
        zwraca `ran=False` ze statusem `blocked_no_isolation` — nie wykonuje
        niezaufanego kodu i nie deklaruje sukcesu.
        """
        entry = self._applied.get(change_id)
        if not entry:
            return {
                "ran": False,
                "passed": False,
                "status": "not_applied",
                "error": "Zmiana nie jest zastosowana — brak środowiska testowego",
            }
        work = entry.get("workspace")
        if work is None:
            return {
                "ran": False,
                "passed": False,
                "status": "blocked_no_isolation",
                "error": "Workspace zmiany jest niedostępny po restarcie.",
            }
        engine = TestEngine(work.root, timeout=self.test_timeout)
        compile_result = engine.compile_preflight()
        if not compile_result.passed:
            result = {
                "compile": compile_result.to_dict(),
                "tests": None,
                "passed": False,
                "status": "compile_failed",
            }
            entry["result"]["tests"] = result
            return result
        test_result = engine.run_pytest(targets)
        if not test_result.ran:
            # Brak uruchomionych testów nie jest zaliczeniem. Zgłaszamy wprost.
            status = "not_run"
            if "zablokowane" in (test_result.error or ""):
                status = "blocked_no_isolation"
            result = {
                "compile": compile_result.to_dict(),
                "tests": test_result.to_dict(),
                "passed": False,
                "status": status,
                "isolation": engine.isolation_status(),
            }
            entry["result"]["tests"] = result
            return result
        result = {
            "compile": compile_result.to_dict(),
            "tests": test_result.to_dict(),
            "passed": bool(test_result.passed),
            "status": "passed" if test_result.passed else "failed",
        }
        entry["result"]["tests"] = result
        return result

    # -- uprawnienia rollbacku -------------------------------------------
    def _rollback_authorized(self, change_id: str, token: str) -> bool:
        """Czy podany token uprawnia do wycofania tej zmiany.

        Token musi być tym samym, którym zmiana została zastosowana. Porównanie
        odbywa się w stałym czasie przez `secrets.compare_digest` na odciskach.
        """
        import hashlib
        import secrets as _secrets

        if not token:
            return False
        supplied = hashlib.sha256(token.encode()).hexdigest()
        stored = self.approvals.token_hash_for(change_id)
        if not stored:
            return False
        return _secrets.compare_digest(str(stored), supplied)

    # -- rollback --------------------------------------------------------
    def rollback(
        self,
        change_id: str,
        token: str = "",
        *,
        force: bool = False,
    ) -> dict[str, Any]:
        """Przywróć stan sprzed zmiany i usuń izolowany katalog.

        Bezpieczeństwo: rollback wymaga tego samego tokenu, którym zmiana
        została zatwierdzona. Bez tego posiadacz tokenu klienta mógłby wycofać
        cudzą zmianę, znając jedynie jej `change_id`.

        `force=True` jest przeznaczone wyłącznie dla wywołań wewnętrznych
        i nigdy nie jest ustawiane przez endpoint HTTP.

        Gdy workspace nie istnieje, rollback zwraca bezpieczny błąd i NIE
        tworzy pustego katalogu jako zastępstwa — snapshot pozostaje zapisany.
        """
        entry = self._applied.get(change_id)
        if not entry:
            loaded = self.rollback_store.load_snapshot(change_id)
            if loaded is None:
                return {
                    "rolled_back": False,
                    "change_id": change_id,
                    "error": "Brak zapisanego stanu dla tej zmiany",
                }

        if not force and not self._rollback_authorized(change_id, token):
            return {
                "rolled_back": False,
                "change_id": change_id,
                "error": (
                    "Brak uprawnienia do wycofania tej zmiany: wymagany token "
                    "zatwierdzenia użyty przy jej zastosowaniu."
                ),
            }

        work = entry.get("workspace") if entry else None
        if work is None or not work.root.is_dir():
            # Nie tworzymy pustego workspace jako zastępstwa: rollback na
            # nieistniejącym katalogu nie przywróciłby niczego, a raport
            # sukcesu byłby fałszywy. Snapshot zostaje zapisany.
            return {
                "rolled_back": False,
                "change_id": change_id,
                "error": (
                    "Workspace tej zmiany nie istnieje — rollback niemożliwy. "
                    "Snapshot pozostaje zapisany."
                ),
            }

        result = self.rollbacks.rollback(change_id, work)
        if not result.get("rolled_back"):
            # Snapshot zostaje — nieudany rollback musi być powtarzalny.
            return result

        # Workspace usuwamy dopiero po potwierdzonym przywróceniu stanu.
        work.remove()
        self._applied.pop(change_id, None)
        self.approvals.mark_rolled_back(change_id)
        self.rollback_store.forget_snapshot(change_id)
        return result

    # -- raport ----------------------------------------------------------
    def status(self) -> dict[str, Any]:
        """Status silnika dla API.

        Bezpieczeństwo: absolutna ścieżka workspace nie jest ujawniana
        klientowi. Zwracamy znacznik "(redacted)" — dane potrzebne do
        działania (gałąź, commit, moduły, liczba oczekujących zmian)
        pozostają dostępne.
        """
        diag = self.collector.collect()
        isolation = TestEngine(self.workspace, timeout=self.test_timeout).isolation_status()
        return {
            "workspace": "(redacted)",
            "branch": diag.current_branch,
            "head": diag.head_commit,
            "git_available": diag.git_available,
            "model_available": self.gateway.available,
            "syntax_ok": diag.syntax_ok,
            "test_execution_ready": bool(isolation.get("available")),
            "test_isolation": isolation,
            "repair_capabilities": {
                "diagnostics": True,
                "repair_planning": bool(self.gateway.available),
                "workspace_changes_require_approval": True,
                "production_changes": False,
            },
            "pending_approvals": self.approvals.list_pending(),
            "applied_changes": sorted(self._applied.keys()),
            "modules": [
                "approval",
                "diagnostics",
                "feature_builder",
                "gateway",
                "manager",
                "repair",
                "reports",
                "rollback",
                "sandbox",
                "test_engine",
                "validator",
            ],
        }

    def build_report(self) -> dict[str, Any]:
        diag = self.collector.collect()
        builder = report_mod.ReportBuilder(
            workspace=str(self.workspace),
            branch=diag.current_branch,
            base_commit=diag.head_commit,
        )
        for change_id, entry in sorted(self._applied.items()):
            builder.add_repair(
                title="Zmiana {}".format(change_id),
                problem="Zgłoszenie użytkownika",
                root_cause="(patrz raport diagnostyczny)",
                fix="Zastosowano zatwierdzoną zmianę w izolowanym workspace",
                files=entry["result"].get("files_written", []),
            )
        builder.set_status(
            "Silnik NEXUS DEV (moduły)", report_mod.STATUS_UNVERIFIED
        )
        return builder.to_dict()


# -- singleton procesowy -------------------------------------------------
_engine: Optional[DevEngine] = None
_engine_lock = threading.Lock()


def get_dev_engine(workspace: Optional[Path] = None, core: Any = None) -> DevEngine:
    """Zwróć procesowy singleton silnika rozwoju."""
    global _engine
    with _engine_lock:
        if _engine is None:
            root = Path(workspace or Path(__file__).resolve().parent.parent).resolve()
            state_dir = Path(
                os.environ.get("NEXUS_DEV_STATE_DIR", str(root / "scripts" / "reports"))
            )
            _engine = DevEngine(root, state_dir, core=core)
        elif core is not None and _engine.gateway._core is None:
            _engine.gateway._core = core
            _engine.repair_engine.gateway = _engine.gateway
            _engine.feature_builder.gateway = _engine.gateway
        return _engine
