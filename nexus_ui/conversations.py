"""Multi-conversation store for NEXUS mobile.

Each conversation has isolated message history. Persistence is local JSON only.
No server-side session is assumed.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from nexus_ui.storage import load_json


def _now() -> float:
    return time.time()


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


_WORD_RE = re.compile(r"[^\W_]{3,}", re.UNICODE)
_STOP_WORDS = {
    "czy", "jak", "jaka", "jaki", "jakie", "jest", "mam", "masz", "mnie",
    "moje", "moim", "moja", "moją", "twoje", "twoja", "tego", "tam", "tutaj",
    "oraz", "albo", "więc", "jestem", "będzie", "było", "była", "być",
    "that", "this", "with", "from", "have", "what", "when", "where", "which",
}


def _save_json_atomic(path: Path, data) -> None:
    """Atomically replace the transcript file so a crash cannot leave half-written JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=str(path.parent),
            prefix=path.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temporary_path), str(path))
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def _sanitize_conversation_history(raw) -> list[dict]:
    """Keep the complete local transcript; only validate roles and bound one message."""
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content.strip()[:8000]})
    return cleaned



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
            messages = _sanitize_conversation_history(item.get("messages") or [])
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
        _save_json_atomic(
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
        item["messages"] = _sanitize_conversation_history(messages)
        if not item.get("title") or item["title"] in ("Nowa rozmowa", "Rozmowa"):
            item["title"] = default_title_from_messages(item["messages"])
        item["updated_at"] = _now()
        self.persist()

    def context_for(self, query: str, limit: int = 6, max_chars: int = 5000) -> str:
        """Retrieve relevant snippets across every saved conversation, including archived chats.

        Runs locally. The caller invokes it from the request worker, not the UI thread.
        Full transcripts remain on-device; only a small ranked excerpt is sent with a chat request.
        """
        text = (query or "").strip().casefold()
        terms = {word for word in _WORD_RE.findall(text) if word not in _STOP_WORDS}
        if not terms:
            return ""

        candidates = []
        seen_pairs = set()
        for conversation in self.items:
            messages = conversation.get("messages") or []
            for index, message in enumerate(messages):
                content = str(message.get("content") or "").strip()
                if not content or content.casefold() == text:
                    continue
                lowered = content.casefold()
                overlap = sum(1 for term in terms if term in lowered)
                if not overlap:
                    continue
                start = index if message.get("role") == "user" else max(0, index - 1)
                end = min(len(messages), start + 2)
                key = (conversation.get("id"), start)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                excerpt = []
                for item in messages[start:end]:
                    role = "Użytkownik" if item.get("role") == "user" else "NEXUS"
                    excerpt.append("{}: {}".format(role, str(item.get("content") or "")[:1400]))
                block = "Rozmowa: {}\n{}".format(
                    str(conversation.get("title") or "Rozmowa")[:80], "\n".join(excerpt)
                )
                phrase_bonus = 3 if len(text) >= 8 and text in lowered else 0
                recency = float(conversation.get("updated_at") or 0)
                candidates.append((overlap + phrase_bonus, recency, block))

        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        output = []
        used = 0
        for _score, _recency, block in candidates:
            if used + len(block) + 2 > max_chars:
                continue
            output.append(block)
            used += len(block) + 2
            if len(output) >= max(1, min(20, int(limit))):
                break
        return "\n\n".join(output)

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
