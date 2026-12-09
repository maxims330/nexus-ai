"""Kontrolowany katalog roboczy dla silnika NEXUS DEV.

Wszystkie zmiany plików przechodzą przez ten moduł. Jego zadania:

* odrzucać ścieżki absolutne i wychodzące poza workspace (path traversal),
* odrzucać dowiązania symboliczne — zarówno root, jak i komponenty pośrednie,
* ograniczać zapisy do jawnie dozwolonych prefiksów,
* pilnować limitu rozmiaru pojedynczego pliku i całej zmiany.

Nie wykonuje żadnych komend systemowych ani nie importuje kodu użytkownika.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from typing import Iterable

from nexus_dev.errors import WorkspaceViolation

# Katalogi, w których silnik może tworzyć i modyfikować pliki.
ALLOWED_PREFIXES: tuple[str, ...] = (
    "phone/",
    "nexus_ui/",
    "nexus_core/",
    "nexus_ghost/",
    "nexus_dev/",
    "backend/",
    "tests/",
)

# Pliki najwyższego poziomu, które silnik może modyfikować.
ALLOWED_ROOT_FILES: tuple[str, ...] = (
    "main.py",
    "app.py",
    "buildozer.spec",
    "requirements.txt",
)

MAX_FILE_BYTES = 400_000
MAX_CHANGE_BYTES = 2_000_000
MAX_FILES_PER_CHANGE = 60

_FORBIDDEN_PARTS = {".git", ".github", "__pycache__", ".venv", "node_modules"}


def normalise_relative_path(raw: str) -> str:
    """Zamień ścieżkę klienta na bezpieczną ścieżkę względną POSIX.

    Rzuca WorkspaceViolation, gdy ścieżka jest absolutna, zawiera `..`,
    jest pusta albo wskazuje na element zabroniony.
    """
    text = (raw or "").strip().replace("\\", "/")
    if not text:
        raise WorkspaceViolation("Pusta ścieżka pliku")
    if text.startswith("/") or PurePosixPath(text).is_absolute():
        raise WorkspaceViolation("Ścieżka absolutna jest niedozwolona: " + text)
    # Windows drive letters, np. C:/...
    if len(text) > 1 and text[1] == ":":
        raise WorkspaceViolation("Ścieżka dysku jest niedozwolona: " + text)
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts:
        raise WorkspaceViolation("Pusta ścieżka pliku")
    for part in parts:
        if part == "..":
            raise WorkspaceViolation("Wyjście poza katalog roboczy: " + text)
        if part in _FORBIDDEN_PARTS:
            raise WorkspaceViolation("Element zabroniony w ścieżce: " + part)
        if "\x00" in part:
            raise WorkspaceViolation("Znak NUL w ścieżce")
    return "/".join(parts)


def is_allowed_target(relative: str) -> bool:
    """Czy ścieżka względna jest w dozwolonym obszarze projektu."""
    if relative in ALLOWED_ROOT_FILES:
        return True
    return any(relative.startswith(prefix) for prefix in ALLOWED_PREFIXES)


def _reject_symlinked_components(path: Path) -> None:
    """Odrzuć ścieżkę, której dowolny istniejący komponent jest dowiązaniem.

    Sprawdza kolejne prefiksy ścieżki od korzenia systemu. Dzięki temu
    pośredni katalog będący dowiązaniem (np. /tmp/link/proj) nie przejdzie
    niezauważony, nawet jeśli sam końcowy element nie jest dowiązaniem.
    """
    stack: list[Path] = []
    probe = path
    while True:
        stack.append(probe)
        parent = probe.parent
        if parent == probe:
            break
        probe = parent
    for component in reversed(stack):
        if component.is_symlink():
            raise WorkspaceViolation(
                "Komponent ścieżki jest dowiązaniem: " + str(component)
            )


class ControlledWorkspace:
    """Izolowany katalog roboczy, w którym silnik może zapisywać pliki."""

    def __init__(self, root: Path, *, create: bool = True) -> None:
        """Utwórz kontrolowany katalog roboczy.

        Kolejność walidacji ma znaczenie: sprawdzamy ORYGINALNĄ ścieżkę,
        zanim ją rozwiążemy. Wcześniejsza wersja wołała `Path(root).resolve()`
        jako pierwsze, a `resolve()` zamienia dowiązanie na jego cel — przez
        co porównanie „real != self.root" nigdy nie wykrywało root-symlinka.
        """
        original = Path(root)
        # 1. Sprawdź oryginał, zanim cokolwiek rozwiążemy.
        if original.is_symlink():
            raise WorkspaceViolation(
                "Katalog roboczy jest dowiązaniem: " + str(original)
            )
        # 2. Sprawdź dowiązania na pośrednich komponentach oryginalnej ścieżki.
        _reject_symlinked_components(original)
        # 3. Dopiero teraz rozwiązujemy ścieżkę.
        self.root = original.resolve()
        if create:
            self.root.mkdir(parents=True, exist_ok=True)
        if not self.root.is_dir():
            raise WorkspaceViolation("Katalog roboczy nie istnieje: " + str(self.root))
        # 4. Kontrola po utworzeniu: gdyby katalog powstał jako dowiązanie.
        if self.root.is_symlink():
            raise WorkspaceViolation("Katalog roboczy jest dowiązaniem: " + str(self.root))

    @classmethod
    def create_temp(
        cls,
        prefix: str = "nexus-dev-",
        *,
        source_root: Path | None = None,
        max_total_bytes: int = 100_000_000,
        max_files: int = 20_000,
    ) -> "ControlledWorkspace":
        """Create a disposable workspace, optionally seeded from a project copy.

        The copy deliberately excludes VCS metadata, virtual environments,
        build output, symlinks, and secret-bearing files. It never follows
        symlinks and never copies credentials into the test workspace.
        """
        path = Path(tempfile.mkdtemp(prefix=prefix))
        workspace = cls(path, create=False)
        if source_root is None:
            return workspace
        try:
            workspace.copy_project(
                source_root,
                max_total_bytes=max_total_bytes,
                max_files=max_files,
            )
        except Exception:
            workspace.remove()
            raise
        return workspace

    def copy_project(
        self,
        source_root: Path,
        *,
        max_total_bytes: int = 100_000_000,
        max_files: int = 20_000,
    ) -> dict[str, int]:
        """Copy a project snapshot without secrets, symlinks, or build baggage."""
        source = Path(source_root)
        if source.is_symlink():
            raise WorkspaceViolation("Katalog źródłowy nie może być dowiązaniem")
        _reject_symlinked_components(source)
        source = source.resolve()
        if not source.is_dir() or source == self.root or _is_within(self.root, source):
            raise WorkspaceViolation("Nieprawidłowy katalog źródłowy projektu")

        excluded_dirs = {
            ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
            ".mypy_cache", ".ruff_cache", "node_modules", "build", "dist",
            ".gradle", ".idea", ".buildozer", ".kivy", "venv311", ".github",
            ".aws", ".ssh", "secrets", "credentials", "private", "certs",
            "logs", "backups", "uploads", "user_data", "storage", "reports",
        }
        excluded_suffixes = {
            ".apk", ".aab", ".so", ".dll", ".dylib", ".class", ".pyc",
            ".pyo", ".sqlite", ".sqlite3", ".db", ".zip", ".tar", ".gz",
            ".pem", ".key", ".p12", ".pfx", ".crt", ".cer", ".der",
        }
        excluded_names = {
            ".env", ".env.local", ".env.production", ".env.development",
            "id_rsa", "id_ed25519", "credentials.json", "service-account.json",
            ".npmrc", ".pypirc", ".netrc", "known_hosts", "authorized_keys",
        }
        copied = 0
        total = 0
        for current, dirs, filenames in os.walk(source, topdown=True, followlinks=False):
            current_path = Path(current)
            dirs[:] = [
                name for name in dirs
                if name not in excluded_dirs
                and not (current_path / name).is_symlink()
            ]
            for name in sorted(filenames):
                source_file = current_path / name
                if source_file.is_symlink() or name in excluded_names:
                    continue
                lower = name.lower()
                if lower.startswith(".env.") or source_file.suffix.lower() in excluded_suffixes:
                    continue
                try:
                    size = source_file.stat().st_size
                except OSError:
                    continue
                if size > 5_000_000:
                    continue
                if copied >= max_files or total + size > max_total_bytes:
                    raise WorkspaceViolation("Kopia projektu przekracza skonfigurowane limity")
                relative = source_file.relative_to(source).as_posix()
                # Skip files outside the project allowlist for workspace paths.
                target = self.root / relative
                if not _is_within(target.resolve(strict=False), self.root):
                    raise WorkspaceViolation("Plik źródłowy wychodzi poza workspace")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source_file, target, follow_symlinks=False)
                copied += 1
                total += size
        if copied == 0:
            raise WorkspaceViolation("Kopia projektu jest pusta")
        return {"files_copied": copied, "bytes_copied": total}

    def resolve_target(self, relative: str, *, allow_outside_prefixes: bool = False) -> Path:
        """Zamień ścieżkę względną na ścieżkę w workspace, sprawdzoną.

        Sprawdza też, że żaden pośredni katalog nie jest dowiązaniem
        symbolicznym wychodzącym poza workspace.
        """
        clean = normalise_relative_path(relative)
        if not allow_outside_prefixes and not is_allowed_target(clean):
            raise WorkspaceViolation(
                "Ścieżka poza dozwolonymi katalogami projektu: " + clean
            )
        target = self.root / clean
        # Sprawdź każdy istniejący komponent ścieżki pod kątem dowiązań.
        probe = self.root
        for part in clean.split("/"):
            probe = probe / part
            if probe.is_symlink():
                resolved = probe.resolve(strict=False)
                if not _is_within(resolved, self.root):
                    raise WorkspaceViolation(
                        "Dowiązanie symboliczne poza workspace: " + clean
                    )
        resolved_target = target.resolve(strict=False)
        if not _is_within(resolved_target, self.root):
            raise WorkspaceViolation("Ścieżka wychodzi poza workspace: " + clean)
        return target

    def read_text(self, relative: str, *, max_bytes: int = MAX_FILE_BYTES) -> str | None:
        target = self.resolve_target(relative, allow_outside_prefixes=True)
        if not target.is_file():
            return None
        if target.stat().st_size > max_bytes:
            raise WorkspaceViolation("Plik przekracza limit odczytu: " + relative)
        return target.read_text(encoding="utf-8", errors="replace")

    def write_text(self, relative: str, content: str) -> Path:
        if not isinstance(content, str):
            raise WorkspaceViolation("Treść pliku musi być tekstem")
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise WorkspaceViolation(
                "Plik przekracza limit {} bajtów: {}".format(MAX_FILE_BYTES, relative)
            )
        target = self.resolve_target(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Zapisz atomowo: plik tymczasowy + zamiana.
        tmp = target.with_suffix(target.suffix + ".nexus-tmp")
        tmp.write_bytes(encoded)
        os.replace(tmp, target)
        return target

    def delete_file(self, relative: str) -> bool:
        target = self.resolve_target(relative)
        if target.is_file() and not target.is_symlink():
            target.unlink()
            return True
        return False

    def snapshot(self, relative_paths: Iterable[str]) -> dict[str, str | None]:
        """Zapamiętaj treść plików przed zmianą, aby móc je przywrócić."""
        snapshot: dict[str, str | None] = {}
        for relative in relative_paths:
            clean = normalise_relative_path(relative)
            try:
                snapshot[clean] = self.read_text(clean)
            except WorkspaceViolation:
                snapshot[clean] = None
        return snapshot

    def restore(self, snapshot: dict[str, str | None]) -> list[str]:
        """Przywróć pliki ze snapshotu. Zwraca listę przywróconych ścieżek."""
        restored: list[str] = []
        for relative, content in snapshot.items():
            target = self.resolve_target(relative, allow_outside_prefixes=True)
            if content is None:
                if target.is_file():
                    target.unlink()
                    restored.append(relative)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            restored.append(relative)
        return restored

    def remove(self) -> None:
        """Usuń cały izolowany katalog roboczy."""
        if self.root.is_dir():
            shutil.rmtree(self.root, ignore_errors=True)


def _is_within(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False
