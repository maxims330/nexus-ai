"""Uruchamianie testów dla zmian NEXUS DEV.

WAŻNE — GRANICA BEZPIECZEŃSTWA:

Katalog roboczy, czyste zmienne środowiskowe i timeout to NIE izolacja
bezpieczeństwa. `subprocess.run()` uruchamia kod w tym samym kontekście
uprawnień co backend: ten sam użytkownik, ten system plików, ta sieć.
Kod testowy mógłby wykonać `os.system("cat /etc/passwd")` albo wysłać
dane na zewnątrz — i nic z poniższego by tego nie powstrzymało.

Dlatego wykonanie niezaufanych testów jest ZABLOKOWANE, dopóki nie
zostanie zapewniona rzeczywista izolacja systemowa (osobny kontener,
bubblewrap/firejail, przestrzenie nazw, seccomp, odcięcie sieci i
read-only rootfs). Moduł rozpoznaje dostępność takiej bariery przez
`detect_isolation()` i tylko wtedy pozwala na uruchomienie.

Kontrola składni (`compileall`/`py_compile`) pozostaje dostępna, bo nie
wykonuje kodu — jedynie go parsuje.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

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


# Sygnał, że środowisko zapewnia prawdziwą izolację procesu testowego.
# Ustawiany przez warstwę uruchomieniową, gdy testy działają w kontenerze
# albo sandboxie systemowym. Brak sygnału = brak izolacji = brak zgody
# na wykonanie niezaufanego kodu.
ISOLATION_ENV_FLAG = "NEXUS_DEV_TEST_ISOLATION"

# Wartości, które oznaczają potwierdzoną izolację systemową.
_CONFIRMED_ISOLATION = frozenset({"container", "bubblewrap", "firejail", "nsjail"})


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


def detect_isolation(env: dict[str, str] | None = None) -> IsolationStatus:
    """Rozpoznaj, czy środowisko zapewnia rzeczywistą izolację testów.

    Sprawdza wyłącznie sygnały pochodzące z warstwy uruchomieniowej.
    Nie wnioskuje izolacji z istnienia katalogu tymczasowego ani z
    oczyszczonego `env` — te środki nie ograniczają uprawnień procesu,
    więc nie mogą być podstawą do uznania środowiska za bezpieczne.
    """
    source = env if env is not None else os.environ
    flag = (source.get(ISOLATION_ENV_FLAG) or "").strip().lower()
    if flag in _CONFIRMED_ISOLATION:
        return IsolationStatus(
            available=True,
            mechanism=flag,
            reason="Wykryto potwierdzoną izolację systemową: " + flag,
        )
    if flag:
        return IsolationStatus(
            available=False,
            mechanism=flag,
            reason=(
                "Nieznany mechanizm izolacji '{}'. Dozwolone: {}.".format(
                    flag, ", ".join(sorted(_CONFIRMED_ISOLATION))
                )
            ),
        )
    return IsolationStatus(
        available=False,
        mechanism="none",
        reason=(
            "Brak potwierdzonej izolacji systemowej. Uruchamianie niezaufanych "
            "testów jest zablokowane. Wymagany: kontener z odciętą siecią i "
            "read-only rootfs, albo bubblewrap/firejail/nsjail. Ustaw "
            "{} na nazwę mechanizmu po jego skonfigurowaniu.".format(ISOLATION_ENV_FLAG)
        ),
    )


class TestEngine:
    """Uruchamia compileall oraz wybrane testy w katalogu zmiany."""

    def __init__(self, workspace: Path, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.workspace = Path(workspace).resolve()
        self.timeout = int(timeout)

    def compile_preflight(self, directories: list[str] | None = None) -> TestResult:
        """Kontrola składni wszystkich modułów zmiany (bez wykonywania kodu)."""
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
        """Uruchom testy dla wskazanych ścieżek (domyślnie cały tests/).

        Preferuje pytest, jeśli jest zainstalowany. Gdy go nie ma
        (środowisko bez sieci), używa wbudowanego runnera zależnościowo
        zerowego. Brak testów jest zgłaszany jako `ran=False`, nigdy jako
        zaliczenie.

        WYMAGA potwierdzonej izolacji systemowej (patrz `detect_isolation`).
        Bez niej zwraca `ran=False` z przyczyną — nigdy nie wykonuje kodu.
        """
        selection = targets or ["tests"]
        existing = [t for t in selection if (self.workspace / t).exists()]
        if not existing:
            return TestResult(
                ran=False, passed=False,
                error="Nie znaleziono wskazanych testów: " + ", ".join(selection),
            )

        # BRAMKA BEZPIECZEŃSTWA: bez rzeczywistej izolacji systemowej
        # nie wykonujemy niezaufanego kodu. Zwracamy jawny status zamiast
        # udawać, że sandbox istnieje.
        isolation = detect_isolation()
        if not isolation.available:
            return TestResult(
                ran=False,
                passed=False,
                error="Wykonanie testów zablokowane: " + isolation.reason,
            )

        if _pytest_available():
            command = [
                sys.executable, "-m", "pytest", "-q", "--no-header",
                "-p", "no:cacheprovider", *existing,
            ]
        else:
            runner = self._locate_fallback_runner()
            if runner is None:
                return TestResult(
                    ran=False,
                    passed=False,
                    error=(
                        "Brak pytest i brak wbudowanego runnera — testów nie uruchomiono"
                    ),
                )
            command = [
                sys.executable, str(runner), *existing,
            ]
        return self._run(command, expect_pytest=True)

    def _locate_fallback_runner(self) -> Path | None:
        """Znajdź runner testów WEWNĄTRZ katalogu zmiany.

        Kolejność ma znaczenie: najpierw workspace, żeby testy uruchamiały
        się względem kopii zmiany, a nie względem drzewa źródłowego.
        """
        candidates = [
            self.workspace / "run_tests.py",
        ]
        here = Path(__file__).resolve()
        candidates.extend([here.parent.parent / "run_tests.py"])
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return None

    def run_full_suite(self) -> TestResult:
        return self.run_pytest(["tests"])

    def isolation_status(self) -> dict:
        """Zwróć stan izolacji, aby wywołujący znał granicę bezpieczeństwa."""
        return detect_isolation().to_dict()

    def _run(self, command: list[str], *, expect_pytest: bool) -> TestResult:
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
