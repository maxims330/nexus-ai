"""Local JSON notes + to-do list (no network, no permissions)."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any


def _empty() -> dict[str, Any]:
    return {"notes": [], "todos": []}


class NotesStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = _empty()
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.data = _empty()
            return
        if not isinstance(raw, dict):
            self.data = _empty()
            return
        notes = raw.get("notes") if isinstance(raw.get("notes"), list) else []
        todos = raw.get("todos") if isinstance(raw.get("todos"), list) else []
        self.data = {
            "notes": [item for item in notes if isinstance(item, dict)],
            "todos": [item for item in todos if isinstance(item, dict)],
        }

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add_note(self, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise ValueError("Pusta notatka.")
        item = {
            "id": uuid.uuid4().hex[:12],
            "text": text,
            "created_at": int(time.time()),
        }
        self.data.setdefault("notes", []).insert(0, item)
        self.save()
        return item

    def add_todo(self, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            raise ValueError("Puste zadanie.")
        item = {
            "id": uuid.uuid4().hex[:12],
            "text": text,
            "done": False,
            "created_at": int(time.time()),
        }
        self.data.setdefault("todos", []).insert(0, item)
        self.save()
        return item

    def toggle_todo(self, item_id: str) -> dict[str, Any] | None:
        for item in self.data.get("todos") or []:
            if item.get("id") == item_id:
                item["done"] = not bool(item.get("done"))
                self.save()
                return item
        return None

    def delete_note(self, item_id: str) -> bool:
        before = len(self.data.get("notes") or [])
        self.data["notes"] = [
            item for item in (self.data.get("notes") or []) if item.get("id") != item_id
        ]
        changed = len(self.data["notes"]) != before
        if changed:
            self.save()
        return changed

    def delete_todo(self, item_id: str) -> bool:
        before = len(self.data.get("todos") or [])
        self.data["todos"] = [
            item for item in (self.data.get("todos") or []) if item.get("id") != item_id
        ]
        changed = len(self.data["todos"]) != before
        if changed:
            self.save()
        return changed

    def format_list(self) -> str:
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
