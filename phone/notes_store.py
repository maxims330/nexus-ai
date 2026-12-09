"""Local JSON notes + to-do list with corruption-safe persistence."""

from __future__ import annotations

import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any


def _empty() -> dict[str, Any]:
    return {"notes": [], "todos": []}


class NotesStore:
    """Small local store that never overwrites unreadable user data silently."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = _empty()
        self.load_error: str | None = None
        self.load()

    def load(self) -> None:
        self.load_error = None
        try:
            raw_text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            self.data = _empty()
            return
        except UnicodeError:
            self.data = _empty()
            self.load_error = "Plik notatek nie zawiera poprawnego UTF-8."
            return
        except OSError as exc:
            self.data = _empty()
            self.load_error = "Nie można odczytać magazynu notatek: {}".format(type(exc).__name__)
            return

        try:
            raw = json.loads(raw_text)
        except (json.JSONDecodeError, UnicodeError) as exc:
            self.data = _empty()
            self.load_error = "Plik notatek jest uszkodzony lub nie zawiera poprawnego UTF-8."
            return

        if not isinstance(raw, dict):
            self.data = _empty()
            self.load_error = "Nieprawidłowy format magazynu notatek."
            return
        notes = raw.get("notes", [])
        todos = raw.get("todos", [])
        if not isinstance(notes, list) or not isinstance(todos, list):
            self.data = _empty()
            self.load_error = "Nieprawidłowa struktura notatek lub zadań."
            return
        if any(not isinstance(item, dict) for item in notes + todos):
            self.data = _empty()
            self.load_error = "Magazyn zawiera nieprawidłowe wpisy."
            return
        self.data = {"notes": notes, "todos": todos}

    def _ensure_writable(self) -> None:
        if self.load_error:
            raise RuntimeError(
                "Zapis zablokowany, aby nie nadpisać uszkodzonego magazynu. "
                "Zachowaj oryginalny plik i odzyskaj dane przed zapisem."
            )

    def save(self) -> None:
        self._ensure_writable()
        if self.load_error:
            raise RuntimeError(
                "Zapis zablokowany, aby nie nadpisać uszkodzonego magazynu. "
                "Zachowaj oryginalny plik i odzyskaj dane przed zapisem."
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.data, ensure_ascii=False, indent=2)
        fd, temporary_name = tempfile.mkstemp(
            prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, self.path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise

    def add_note(self, text: str) -> dict[str, Any]:
        self._ensure_writable()
        text = (text or "").strip()
        if not text:
            raise ValueError("Pusta notatka.")
        item = {
            "id": uuid.uuid4().hex[:12],
            "text": text,
            "created_at": int(time.time()),
        }
        notes = self.data.setdefault("notes", [])
        notes.insert(0, item)
        try:
            self.save()
        except Exception:
            notes.pop(0)
            raise
        return item

    def add_todo(self, text: str) -> dict[str, Any]:
        self._ensure_writable()
        text = (text or "").strip()
        if not text:
            raise ValueError("Puste zadanie.")
        item = {
            "id": uuid.uuid4().hex[:12],
            "text": text,
            "done": False,
            "created_at": int(time.time()),
        }
        todos = self.data.setdefault("todos", [])
        todos.insert(0, item)
        try:
            self.save()
        except Exception:
            todos.pop(0)
            raise
        return item

    def toggle_todo(self, item_id: str) -> dict[str, Any] | None:
        self._ensure_writable()
        for item in self.data.get("todos") or []:
            if item.get("id") == item_id:
                previous = bool(item.get("done"))
                item["done"] = not previous
                try:
                    self.save()
                except Exception:
                    item["done"] = previous
                    raise
                return item
        return None

    def delete_note(self, item_id: str) -> bool:
        self._ensure_writable()
        previous = list(self.data.get("notes") or [])
        self.data["notes"] = [item for item in previous if item.get("id") != item_id]
        changed = len(self.data["notes"]) != len(previous)
        if changed:
            try:
                self.save()
            except Exception:
                self.data["notes"] = previous
                raise
        return changed

    def delete_todo(self, item_id: str) -> bool:
        self._ensure_writable()
        previous = list(self.data.get("todos") or [])
        self.data["todos"] = [item for item in previous if item.get("id") != item_id]
        changed = len(self.data["todos"]) != len(previous)
        if changed:
            try:
                self.save()
            except Exception:
                self.data["todos"] = previous
                raise
        return changed

    def format_list(self) -> str:
        if self.load_error:
            return "Nie można bezpiecznie wczytać notatek. Oryginalny plik został zachowany. Szczegóły: {}".format(self.load_error)
        notes = self.data.get("notes") or []
        todos = self.data.get("todos") or []
        lines = ["Notatki ({}):".format(len(notes))]
        if not notes:
            lines.append("• (brak)")
        else:
            for item in notes[:30]:
                lines.append("• {}".format(item.get("text") or ""))
        lines.append("")
        lines.append("Lista zadań ({}):".format(len(todos)))
        if not todos:
            lines.append("• (brak)")
        else:
            for item in todos[:40]:
                mark = "✓" if item.get("done") else "○"
                lines.append("{} {}".format(mark, item.get("text") or ""))
        return "\n".join(lines)
