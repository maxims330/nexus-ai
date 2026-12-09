"""Multi-conversation store for NEXUS mobile.

Each conversation has isolated message history. Persistence is local JSON only.
No server-side session is assumed.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

from nexus_ui.storage import load_json, save_json, sanitize_history


def _now() -> float:
    return time.time()


def _new_id() -> str:
    return uuid.uuid4().hex[:12]



def _read_raw(path: Path):
    """Read JSON without load_json's type coercion (a legacy list must survive)."""

    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError, TypeError):
        return None


def _backup_legacy(path: Path) -> None:
    """Copy the legacy conversations file once; never overwrite an existing backup."""
    backup = Path(path).with_name("conversations.legacy-0.3.5.json")
    try:
        if Path(path).is_file() and not backup.exists():
            backup.write_bytes(Path(path).read_bytes())
    except OSError:
        pass


def default_title_from_messages(messages: list[dict]) -> str:
    for item in messages:
        if item.get("role") == "user" and isinstance(item.get("content"), str):
            text = item["content"].strip().replace("\n", " ")
            if text:
                return (text[:42] + "...") if len(text) > 42 else text
    return "Nowa rozmowa"


class ConversationStore:
    """In-memory + disk-backed conversation list."""

    def __init__(self, path: Path):
        self.path = path
        raw = _read_raw(path)
        if isinstance(raw, list):
            # Nexus <= 0.3.5 (main, phone client) stored conversations.json as a
            # plain LIST of conversations. Convert it to the current dict format
            # and keep the original file untouched as a backup.
            _backup_legacy(path)
            raw = {"active_id": None, "items": raw}
        if not isinstance(raw, dict):
            raw = {"active_id": None, "items": []}
        items = raw.get("items") or []
        cleaned = []
        for item in items:
            if not isinstance(item, dict):
                continue
            cid = str(item.get("id") or _new_id())
            messages = sanitize_history(item.get("messages") or [])
            cleaned.append(
                {
                    "id": cid,
                    "title": str(
                        item.get("title")
                        or default_title_from_messages(messages)
                        or "Nowa rozmowa"
                    )[:80],
                    "pinned": bool(item.get("pinned")),
                    "archived": bool(item.get("archived")),
                    "created_at": float(item.get("created_at") or _now()),
                    "updated_at": float(item.get("updated_at") or _now()),
                    "preferred_model": str(item.get("preferred_model") or "auto")[:160],
                    "messages": messages,
                }
            )
        self.items: list[dict[str, Any]] = cleaned
        self.active_id = raw.get("active_id")
        self._prune_empty_conversations()
        if self.active_id not in {i["id"] for i in self.items}:
            self.active_id = self.items[0]["id"] if self.items else None
        if not self.items:
            self.create(title="Nowa rozmowa")
        else:
            self.persist()

    def _prune_empty_conversations(self) -> None:
        """Keep at most one empty conversation; drop the rest of empty shells."""
        with_messages = [i for i in self.items if i.get("messages")]
        empties = [i for i in self.items if not i.get("messages")]
        kept_empty = empties[:1]
        self.items = with_messages + kept_empty
        if self.active_id and self.active_id not in {i["id"] for i in self.items}:
            self.active_id = self.items[0]["id"] if self.items else None

    def persist(self) -> None:
        save_json(
            self.path,
            {
                "active_id": self.active_id,
                "items": self.items,
            },
        )

    def list_visible(self, include_archived: bool = False) -> list[dict[str, Any]]:
        rows = [i for i in self.items if include_archived or not i.get("archived")]
        rows.sort(key=lambda r: (not r.get("pinned"), -float(r.get("updated_at") or 0)))
        return rows

    def get(self, conversation_id: str | None) -> dict[str, Any] | None:
        if not conversation_id:
            return None
        for item in self.items:
            if item["id"] == conversation_id:
                return item
        return None

    def active(self) -> dict[str, Any]:
        item = self.get(self.active_id)
        if item is not None:
            return item
        if not self.items:
            return self.create()
        self.active_id = self.items[0]["id"]
        self.persist()
        return self.items[0]

    def create(self, title: str = "Nowa rozmowa", model: str = "auto") -> dict[str, Any]:
        # Reuse existing empty conversation instead of stacking blanks.
        for item in self.items:
            if not item.get("messages") and not item.get("archived"):
                item["title"] = (title or "Nowa rozmowa")[:80]
                item["updated_at"] = _now()
                item["preferred_model"] = model or "auto"
                self.active_id = item["id"]
                self.persist()
                return item
        item = {
            "id": _new_id(),
            "title": (title or "Nowa rozmowa")[:80],
            "pinned": False,
            "archived": False,
            "created_at": _now(),
            "updated_at": _now(),
            "preferred_model": model or "auto",
            "messages": [],
        }
        self.items.insert(0, item)
        self.active_id = item["id"]
        self.persist()
        return item

    def set_active(self, conversation_id: str) -> dict[str, Any] | None:
        item = self.get(conversation_id)
        if item is None:
            return None
        self.active_id = conversation_id
        self.persist()
        return item

    def rename(self, conversation_id: str, title: str) -> None:
        item = self.get(conversation_id)
        if item is None:
            return
        item["title"] = (title or "Rozmowa").strip()[:80] or "Rozmowa"
        item["updated_at"] = _now()
        self.persist()

    def toggle_pin(self, conversation_id: str) -> None:
        item = self.get(conversation_id)
        if item is None:
            return
        item["pinned"] = not bool(item.get("pinned"))
        item["updated_at"] = _now()
        self.persist()

    def archive(self, conversation_id: str) -> None:
        item = self.get(conversation_id)
        if item is None:
            return
        item["archived"] = True
        item["updated_at"] = _now()
        if self.active_id == conversation_id:
            visible = self.list_visible()
            self.active_id = visible[0]["id"] if visible else None
            if self.active_id is None:
                self.create()
        self.persist()

    def delete(self, conversation_id: str) -> None:
        self.items = [i for i in self.items if i["id"] != conversation_id]
        if self.active_id == conversation_id:
            visible = self.list_visible()
            self.active_id = visible[0]["id"] if visible else None
            if self.active_id is None:
                self.create()
        self.persist()

    def set_messages(self, conversation_id: str, messages: list[dict]) -> None:
        item = self.get(conversation_id)
        if item is None:
            return
        item["messages"] = sanitize_history(messages)
        if not item.get("title") or item["title"] in ("Nowa rozmowa", "Rozmowa"):
            item["title"] = default_title_from_messages(item["messages"])
        item["updated_at"] = _now()
        self.persist()

    def search(self, query: str) -> list[dict[str, Any]]:
        q = (query or "").strip().lower()
        if not q:
            return self.list_visible()
        hits = []
        for item in self.list_visible():
            blob = item.get("title", "").lower()
            for msg in item.get("messages") or []:
                blob += " " + str(msg.get("content") or "").lower()
            if q in blob:
                hits.append(item)
        return hits
