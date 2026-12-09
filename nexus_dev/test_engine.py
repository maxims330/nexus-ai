"""Uruchamianie testów dla zmian NEXUS DEV.

WAŻNE — GRANICA BEZPIECZEŃSTWA:

Katalog roboczy, czyste zmienne środowiskowe i timeout to NIE izolacja
bezpieczeństwa. `subprocess.run()` uruchamia kod w tym samym kontekście
uprawnień co backend: ten sam użytkownik, ten system plików, ta sieć.
Kod testowy mógłby wykonać `os.system("cat /etc/passwd")` albo wysłać
dane na zewnątrz — i nic z poniższego by tego nie powstrzymało.

Dlatego wykonanie niezaufanych testów jest ZABLOKOWANE. Blokady NIE da się
zdjąć zmienną środowiskową: nazwa mechanizmu nie jest dowodem jego działania,
a `NEXUS_DEV_TEST_ISOLATION=container` ustawione w zwykłym środowisku nie
tworzy żadnego sandboxa.

Odblokowanie wymaga zarejestrowania w tym module RZECZYWISTEGO runnera
izolowanego — obiektu implementującego `IsolatedRunner`, który sam wykonuje
testy w kontenerze/sandboxie systemowym. Rejestracja odbywa się wyłącznie
w kodzie (`register_isolated_runner`), nigdy przez zmienną środowiskową,
więc przypadkowe ustawienie `env` niczego nie otwiera.

KLUCZOWA ZASADA: gdy runner jest zarejestrowany, `run_pytest()` przekazuje
wykonanie WYŁĄCZNIE do niego. Nie istnieje ścieżka, w której po pozytywnym
sprawdzeniu bramki testy wracają do lokalnego `subprocess.run()` — taki
powrót oznaczałby wykonanie poza sandboxem. `_run()` jest używane tylko
przez `compile_preflight()`, które nie wykonuje kodu testowego.

Dopóki taki runner nie jest zarejestrowany, `run_pytest()` zwraca
`ran=False` i nie wykonuje kodu.

Kontrola składni (`compileall`/`py_compile`) pozostaje dostępna, bo nie
wykonuje kodu — jedynie go parsuje.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Protocol

DEFAULT_TIMEOUT = 180
MAX_OUTPUT_CHARS = 6000

_SECRET_MARKERS = (
    "API_KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH",
    "DATABASE_URL", "REDIS_URL", "POSTGRES_URL", "CONNECTION_STRING", "DSN",
    "NEXUS_MODELS", "NEXUS_FREE_MODELS", "NEXUS_JUDGE_PROVIDER",
    "NEXUS_CLIENT_TOKEN", "NEXUS_GITHUB_TOKEN",
    "LD_PRELOAD", "PYTHONSTARTUP", "PYTHONINSPECT",
)
_PROXY_MARKERS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")


@dataclass
class TestResult:
    ran: bool
    passed: bool
    command: list[str] = field(default_factory=list)
    returncode: int | None = None
    tests_run: int = 0
    tests_passed: int = 0
    tests_failed: int = 0
    tests_skipped: int = 0
    stdout_tail: str = ""
    stderr_tail: str = ""
    error: str = ""
    timed_out: bool = False

    def to_dict(self) -> dict:
        return {
            "ran": self.ran,
            "passed": self.passed,
            "command": list(self.command),
            "returncode": self.returncode,
            "tests_run": self.tests_run,
            "tests_passed": self.tests_passed,
            "tests_failed": self.tests_failed,
            "tests_skipped": self.tests_skipped,
            "stdout_tail": self.stdout_tail,
            "stderr_tail": self.stderr_tail,
            "error": self.error,
            "timed_out": self.timed_out,
        }


def _pytest_available() -> bool:
    """Czy pytest da się faktycznie uruchomić w tym interpreterze.

    `find_spec` sam nie wystarcza: runner awaryjny podmienia `pytest`
    w `sys.modules` na atrapę bez `__spec__`, co powoduje ValueError
    zamiast None. Sprawdzamy więc oba warunki i nie polegamy na tym,
    że moduł jest tylko obecny w pamięci procesu.
    """
    import importlib.util

    shim = sys.modules.get("pytest")
    if shim is not None and getattr(shim, "__spec__", None) is None:
        return False
    try:
        return importlib.util.find_spec("pytest") is not None
    except (ImportError, ValueError):
        return False


def clean_environment(base: dict[str, str] | None = None) -> dict[str, str]:
    """Kopia środowiska bez sekretów i bez proxy."""
    env = dict(base if base is not None else os.environ)
    for key in list(env):
        upper = key.upper()
        if any(marker in upper for marker in _SECRET_MARKERS):
            env.pop(key, None)
            continue
        if any(marker == upper or upper.endswith(marker) for marker in _PROXY_MARKERS):
            env.pop(key, None)
    return env


# Bramka bezpieczeństwa wykonania testów.
#
# ZASADA: nazwa mechanizmu izolacji nie jest dowodem jego działania.
# Zmienna środowiskowa może zostać ustawiona przez kogokolwiek i w żadnym
# stopniu nie tworzy sandboxa, dlatego NIE jest tu używana jako sygnał.
#
# Odblokowanie wymaga zarejestrowania obiektu `IsolatedRunner` w kodzie.
# Rejestracja jest możliwa wyłącznie przez `register_isolated_runner()`,
# a runner musi realnie wykonać testy w izolacji i zwrócić wynik.


class IsolatedRunner(Protocol):
    """Kontrakt runnera, który wykonuje testy w rzeczywistej izolacji.

    Implementacja musi uruchomić kod w kontenerze albo sandboxie systemowym
    z odciętą siecią i ograniczonym systemem plików. Zwrócenie wyniku jest
    dowodem, że wykonanie nastąpiło — nie sama nazwa mechanizmu.

    Pole `executes_isolated` musi być ustawione na True. Sam obiekt z metodą
    `run()` nie jest dowodem izolacji, dlatego rejestracja bez tej deklaracji
    jest odrzucana.
    """

    mechanism: str
    executes_isolated: bool

    def run(self, workspace: Path, targets: list[str], timeout: int) -> "TestResult":
        ...


@dataclass
class IsolationStatus:
    """Wynik rozpoznania środowiska wykonawczego testów."""

    available: bool
    mechanism: str
    reason: str

    def to_dict(self) -> dict:
        return {
            "available": self.available,
            "mechanism": self.mechanism,
            "reason": self.reason,
        }


_isolated_runner: Optional["IsolatedRunner"] = None
_runner_lock = threading.Lock()


# Mechanizmy, które NIGDY nie mogą być uznane za izolację bezpieczeństwa.
# cwd+env / zwykły subprocess to ten sam użytkownik, FS i sieć co backend.
_FORBIDDEN_ISOLATION_MECHANISMS = frozenset(
    {
        "workspace-subprocess",
        "subprocess",
        "cwd",
        "cwd-env",
        "host",
        "none",
        "local",
        "tempdir",
        "env-scrub",
    }
)


def register_isolated_runner(runner: "IsolatedRunner") -> None:
    """Zarejestruj runner wykonujący testy w rzeczywistej izolacji.

    Wywołanie należy do warstwy uruchomieniowej backendu po skonfigurowaniu
    kontenera albo sandboxa systemowego. Dopóki nie zostanie wywołane,
    wykonanie niezaufanych testów pozostaje zablokowane.

    Rejestracja odbywa się wyłącznie w kodzie — celowo nie istnieje żadna
    ścieżka przez zmienną środowiskową, żeby ustawienie `env` nie mogło
    odblokować wykonania.
    """
    if runner is None or not callable(getattr(runner, "run", None)):
        raise ValueError(
            "Runner izolacji musi implementować metodę run(workspace, targets, timeout)"
        )
    mechanism = str(getattr(runner, "mechanism", "") or "").strip()
    if not mechanism:
        raise ValueError("Runner izolacji musi deklarować nazwę mechanizmu")
    # Runner musi jawnie potwierdzić, że wykonuje kod w izolacji. Bez tej
    # deklaracji zwykły obiekt z metodą run() zostałby uznany za bezpieczny,
    # a to jest dokładnie ta pomyłka, której unikamy.
    if not bool(getattr(runner, "executes_isolated", False)):
        raise ValueError(
            "Runner izolacji musi jawnie deklarować executes_isolated = True; "
            "sam obiekt z metodą run() nie jest dowodem izolacji"
        )
    # Odrzuć znane atrapy izolacji (cwd + scrub env / host subprocess).
    if mechanism.lower() in _FORBIDDEN_ISOLATION_MECHANISMS:
        raise ValueError(
            "Mechanizm {!r} nie jest izolacją bezpieczeństwa — rejestracja odrzucona "
            "(wymagany kontener/sandbox systemowy z odciętą siecią).".format(mechanism)
        )
    with _runner_lock:
        global _isolated_runner
        _isolated_runner = runner


def clear_isolated_runner() -> None:
    """Wycofaj rejestrację runnera izolacji (np. przy zamykaniu aplikacji)."""
    with _runner_lock:
        global _isolated_runner
        _isolated_runner = None


def detect_isolation(env: dict[str, str] | None = None) -> IsolationStatus:
    """Rozpoznaj, czy dostępny jest zweryfikowany runner izolowany.

    `env` jest przyjmowane wyłącznie dla zgodności sygnatury i NIE wpływa
    na wynik. Zmienna środowiskowa nie może odblokować wykonania, bo nie
    jest dowodem istnienia sandboxa.
    """
    with _runner_lock:
        runner = _isolated_runner
    if runner is None:
        return IsolationStatus(
            available=False,
            mechanism="none",
            reason=(
                "Brak zarejestrowanego runnera izolacji. Wykonanie niezaufanych "
                "testów jest zablokowane. Zmienna środowiskowa nie odblokowuje "
                "wykonania — wymagana jest rejestracja runnera wykonującego testy "
                "w kontenerze lub sandboxie systemowym z odciętą siecią."
            ),
        )
    mechanism = str(getattr(runner, "mechanism", "unknown"))
    return IsolationStatus(
        available=True,
        mechanism=mechanism,
        reason="Zarejestrowany runner izolacji: " + mechanism,
    )


class TestEngine:
    """Kontrola składni oraz wykonanie testów przez runner izolowany."""

    def __init__(self, workspace: Path, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.workspace = Path(workspace).resolve()
        self.timeout = int(timeout)

    def compile_preflight(self, directories: list[str] | None = None) -> TestResult:
        """Kontrola składni wszystkich modułów zmiany (bez wykonywania kodu).

        Ta metoda celowo używa lokalnego `subprocess.run()`: `compileall`
        wyłącznie parsuje pliki i nie wykonuje kodu testowego, więc nie
        wymaga sandboxa.
        """
        dirs = directories or [
            name for name in ("nexus_ui", "nexus_core", "nexus_ghost", "nexus_dev",
                              "backend", "tests")
            if (self.workspace / name).is_dir()
        ]
        if not dirs:
            return TestResult(
                ran=False, passed=False,
                error="Brak katalogów źródłowych do kontroli składni",
            )
        command = [sys.executable, "-m", "compileall", "-q"] + dirs
        return self._run(command, expect_pytest=False)

    def run_pytest(self, targets: list[str] | None = None) -> TestResult:
        """Wykonaj testy WYŁĄCZNIE przez zarejestrowany runner izolacji.

        Gdy runner jest zarejestrowany, wykonanie przechodzi wyłącznie do
        `runner.run()`. Żadna ścieżka nie prowadzi stąd do `self._run()` ani
        do lokalnego `subprocess.run()` — taki powrót oznaczałby wykonanie
        niezaufanego kodu poza sandboxem.

        Bez zarejestrowanego runnera zwraca `ran=False` z przyczyną i nie
        wykonuje kodu. Brak runnera albo jego błąd nigdy nie powoduje
        cichego powrotu do zwykłego procesu.
        """
        selection = targets or ["tests"]
        existing = [t for t in selection if (self.workspace / t).exists()]
        if not existing:
            return TestResult(
                ran=False, passed=False,
                error="Nie znaleziono wskazanych testów: " + ", ".join(selection),
            )

        # BRAMKA BEZPIECZEŃSTWA: bez zarejestrowanego runnera izolacji
        # nie wykonujemy niezaufanego kodu. Zwracamy jawny status zamiast
        # udawać, że sandbox istnieje.
        isolation = detect_isolation()
        if not isolation.available:
            return TestResult(
                ran=False,
                passed=False,
                error="Wykonanie testów zablokowane: " + isolation.reason,
            )

        # Wykonanie przechodzi WYŁĄCZNIE przez zarejestrowany runner.
        with _runner_lock:
            runner = _isolated_runner
        if runner is None:
            return TestResult(
                ran=False,
                passed=False,
                error="Wykonanie testów zablokowane: brak zarejestrowanego runnera izolacji.",
            )

        try:
            outcome = runner.run(self.workspace, list(existing), self.timeout)
        except Exception as exc:
            # Błąd runnera nie może spowodować cichego powrotu do zwykłego
            # procesu — zwracamy jawny brak wykonania.
            return TestResult(
                ran=False,
                passed=False,
                error="Runner izolacji zgłosił błąd: {}".format(type(exc).__name__),
            )

        if not isinstance(outcome, TestResult):
            return TestResult(
                ran=False,
                passed=False,
                error="Runner izolacji zwrócił nieprawidłowy wynik (oczekiwano TestResult).",
            )
        if not outcome.ran:
            return TestResult(
                ran=False,
                passed=False,
                error=outcome.error or "Runner izolacji nie wykonał testów.",
            )
        return outcome

    def run_full_suite(self) -> TestResult:
        return self.run_pytest(["tests"])

    def isolation_status(self) -> dict:
        """Zwróć stan izolacji, aby wywołujący znał granicę bezpieczeństwa."""
        return detect_isolation().to_dict()

    def _run(self, command: list[str], *, expect_pytest: bool) -> TestResult:
        """Uruchom proces lokalnie — wyłącznie dla kontroli składni.

        NIE jest używane do wykonywania testów. Testy idą przez runner
        izolacji; ta metoda obsługuje `compileall`, które nie wykonuje kodu.
        """
        env = clean_environment()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONHASHSEED"] = "0"
        result = TestResult(ran=True, passed=False, command=command)
        try:
            proc = subprocess.run(
                command,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env=env,
            )
        except subprocess.TimeoutExpired:
            result.timed_out = True
            result.error = "Przekroczono limit {} s — możliwa nieskończona pętla".format(
                self.timeout
            )
            return result
        except (OSError, FileNotFoundError) as exc:
            result.error = "Nie można uruchomić procesu testowego: " + type(exc).__name__
            return result

        result.returncode = proc.returncode
        result.stdout_tail = (proc.stdout or "")[-MAX_OUTPUT_CHARS:]
        result.stderr_tail = (proc.stderr or "")[-MAX_OUTPUT_CHARS:]
        result.passed = proc.returncode == 0
        if expect_pytest:
            _parse_pytest_counts(result)
        return result


def _parse_pytest_counts(result: TestResult) -> None:
    """Wyciągnij liczby testów z podsumowania pytest."""
    import re

    text = (result.stdout_tail or "") + "\n" + (result.stderr_tail or "")
    match = re.search(r"(\d+)\s+passed", text)
    if match:
        result.tests_passed = int(match.group(1))
    match = re.search(r"(\d+)\s+failed", text)
    if match:
        result.tests_failed = int(match.group(1))
    match = re.search(r"(\d+)\s+skipped", text)
    if match:
        result.tests_skipped = int(match.group(1))
    match = re.search(r"(\d+)\s+error", text)
    errors = int(match.group(1)) if match else 0
    result.tests_run = result.tests_passed + result.tests_failed + errors
