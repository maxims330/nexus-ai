"""Fast, private, local long-term memory for NEXUS.

No network calls or model inference happen here. Extraction is conservative and
runs on a worker thread; SQLite writes are short and independently committed.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

_SECRET_PATTERNS = (
    re.compile(r"(?i)\b(?:password|hasło|haslo|api[_ -]?key|token|secret)\s*[:=]\s*\S+"),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|gsk_[A-Za-z0-9_-]{12,}|xai-[A-Za-z0-9_-]{12,}|or-v1-[A-Za-z0-9_-]{12,})\b"),
)
_SENSITIVE_MARKERS = re.compile(
    r"(?i)\b(?:chorob|diagnoz|leki|leków|terapi|depres|samobój|seksual|orientacj|relig|wyznani|poglądach politycz|partii politycz|adhd|add|autyzm|schizofren|bipolar)\w*"
)
_EXPLICIT = re.compile(
    r"(?i)^(?:zapamiętaj|zapamietaj|pamiętaj,? że|pamietaj,? ze|"
    r"chcę,? żebyś pamiętał,? że|chce,? zebys pamietal,? ze)\s*[:,]?\s*(.+)$"
)
_RULES = (
    ("preference", re.compile(r"(?i)\b(?:wolę|wolałbym|wolałabym|lubię|nie lubię|preferuję|preferuje|"
                              r"najbardziej cenię|chcę, żebyś|chce zebys)\b")),
    ("goal", re.compile(r"(?i)\b(?:moim celem|planuję|planuje|zamierzam|chcę osiągnąć|chce osiagnac)\b")),
    ("project", re.compile(r"(?i)\b(?:mój projekt|moja aplikacja|pracuję nad|pracuje nad|buduję|buduje)\b")),
    ("fact", re.compile(r"(?i)\b(?:jestem|pracuję jako|pracuje jako|mieszkam|uczę się|ucze sie)\b")),
    ("fact", re.compile(r"(?i)\b(?:mam\s+\d{1,2}\s+lat|mam\s+(?:psa|kota))\b")),
)


class LongTermMemory:
    """SQLite-backed memory with safe deterministic extraction and retrieval."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fts_available = False
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                    normalized TEXT NOT NULL UNIQUE, source TEXT NOT NULL DEFAULT 'manual',
                    created_at REAL NOT NULL, updated_at REAL NOT NULL,
                    importance INTEGER NOT NULL DEFAULT 3, active INTEGER NOT NULL DEFAULT 1
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_memories_active_updated ON memories(active, updated_at DESC)")
            db.execute("CREATE TABLE IF NOT EXISTS memory_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            try:
                db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(id UNINDEXED, content, category)")
                self.fts_available = True
            except sqlite3.OperationalError:
                self.fts_available = False

    def _connect(self):
        db = sqlite3.connect(str(self.path), timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=5000")
        return db

    @staticmethod
    def _normalize(value: str) -> str:
        return " ".join(value.casefold().split())

    @staticmethod
    def _safe(value: str) -> str:
        text = str(value or "").strip()
        for pattern in _SECRET_PATTERNS:
            text = pattern.sub("[ukryty sekret]", text)
        return text[:700].strip()

    def add(self, content: str, category: str = "fact", source: str = "manual",
            importance: int = 3) -> str | None:
        raw_value = str(content or "").strip()
        if any(pattern.search(raw_value) for pattern in _SECRET_PATTERNS):
            return None
        value = self._safe(raw_value)
        if not value or len(value) < 3 or _SENSITIVE_MARKERS.search(value):
            return None
        category = category if category in {"fact", "preference", "goal", "project", "decision", "note"} else "fact"
        normalized = self._normalize(value)
        now = time.time()
        memory_id = str(uuid.uuid4())
        with self._connect() as db:
            row = db.execute("SELECT id FROM memories WHERE normalized=?", (normalized,)).fetchone()
            if row:
                memory_id = row["id"]
                db.execute("UPDATE memories SET category=?,content=?,source=?,updated_at=?,importance=?,active=1 WHERE id=?",
                           (category, value, source[:80], now, max(1, min(5, int(importance))), memory_id))
            else:
                db.execute("INSERT INTO memories(id,category,content,normalized,source,created_at,updated_at,importance) VALUES(?,?,?,?,?,?,?,?)",
                           (memory_id, category, value, normalized, source[:80], now, now, max(1, min(5, int(importance)))))
            if self.fts_available:
                db.execute("DELETE FROM memories_fts WHERE id=?", (memory_id,))
                db.execute("INSERT INTO memories_fts(id,content,category) VALUES(?,?,?)",
                           (memory_id, value, category))
        return memory_id

    def capture_user_message(self, message: str) -> list[str]:
        """Capture only explicit memory requests or clearly stable self-descriptions."""
        text = str(message or "").strip()
        if not text or len(text) > 1200 or _SENSITIVE_MARKERS.search(text):
            return []
        explicit = _EXPLICIT.match(text)
        if explicit:
            candidate = explicit.group(1).strip()
            memory_id = self.add(candidate, "note", "explicit")
            return [memory_id] if memory_id else []
        if _SECRET_PATTERNS[0].search(text) or _SECRET_PATTERNS[1].search(text):
            return []
        for category, pattern in _RULES:
            if pattern.search(text) and len(text) <= 500:
                memory_id = self.add(text, category, "conversation", 3)
                return [memory_id] if memory_id else []
        return []

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT id,category,content,source,created_at,updated_at,importance FROM memories WHERE active=1 ORDER BY importance DESC, updated_at DESC LIMIT ?",
                              (max(1, min(10000, int(limit))),)).fetchall()
        return [dict(row) for row in rows]

    def search(self, query: str, limit: int = 12) -> list[dict[str, Any]]:
        term = str(query or "").strip()
        if not term:
            return self.list(limit)
        with self._connect() as db:
            rows = []
            if self.fts_available:
                tokens = [re.sub(r"[^\w]", "", token) for token in term.split()]
                match = " OR ".join(token + "*" for token in tokens if token)
                if match:
                    try:
                        rows = db.execute(
                            "SELECT m.id,m.category,m.content,m.source,m.created_at,m.updated_at,m.importance "
                            "FROM memories_fts f JOIN memories m ON m.id=f.id "
                            "WHERE memories_fts MATCH ? AND m.active=1 "
                            "ORDER BY m.importance DESC,m.updated_at DESC LIMIT ?",
                            (match, max(1, min(10000, int(limit)))),
                        ).fetchall()
                    except sqlite3.OperationalError:
                        rows = []
            if not rows:
                like = "%" + term[:100] + "%"
                rows = db.execute(
                    "SELECT id,category,content,source,created_at,updated_at,importance FROM memories "
                    "WHERE active=1 AND content LIKE ? ORDER BY importance DESC,updated_at DESC LIMIT ?",
                    (like, max(1, min(10000, int(limit)))),
                ).fetchall()
        return [dict(row) for row in rows]

    def context_for(self, query: str, limit: int = 12, max_chars: int = 4500) -> list[str]:
        # Keyword retrieval stays local and is intentionally bounded.
        found = self.search(query, limit)
        if len(found) < min(4, limit):
            known = {item["id"] for item in found}
            found.extend(item for item in self.list(limit) if item["id"] not in known)
        output, used = [], 0
        for item in found:
            line = "[{}] {}".format(item["category"], item["content"])
            if used + len(line) > max_chars:
                continue
            output.append(line)
            used += len(line)
        return output

    def update(self, memory_id: str, content: str, category: str | None = None) -> bool:
        raw_value = str(content or "").strip()
        if any(pattern.search(raw_value) for pattern in _SECRET_PATTERNS):
            return False
        value = self._safe(raw_value)
        if not value or _SENSITIVE_MARKERS.search(value):
            return False
        with self._connect() as db:
            row = db.execute("SELECT category FROM memories WHERE id=? AND active=1", (memory_id,)).fetchone()
            if not row:
                return False
            new_category = category or row["category"]
            normalized = self._normalize(value)
            try:
                db.execute("UPDATE memories SET content=?,normalized=?,category=?,source='edited',updated_at=? WHERE id=?",
                           (value, normalized, new_category, time.time(), memory_id))
            except sqlite3.IntegrityError:
                return False
            if self.fts_available:
                db.execute("DELETE FROM memories_fts WHERE id=?", (memory_id,))
                db.execute("INSERT INTO memories_fts(id,content,category) VALUES(?,?,?)",
                           (memory_id, value, new_category))
        return True

    def delete(self, memory_id: str) -> bool:
        with self._connect() as db:
            db.execute("DELETE FROM memories_fts WHERE id=?", (memory_id,)) if self.fts_available else None
            cursor = db.execute("DELETE FROM memories WHERE id=?", (memory_id,))
            return cursor.rowcount > 0

    def legacy_import_completed(self) -> bool:
        with self._connect() as db:
            row = db.execute("SELECT value FROM memory_meta WHERE key='legacy_import_v1'").fetchone()
        return bool(row and row["value"] == "1")

    def import_legacy(self, items: list[str]) -> int:
        if self.legacy_import_completed():
            return 0
        count = 0
        for item in items[:50]:
            if self.add(str(item), "note", "legacy"):
                count += 1
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO memory_meta(key,value) VALUES('legacy_import_v1','1')"
            )
        return count

    def count(self) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) FROM memories WHERE active=1").fetchone()[0])

    def clear_all(self) -> int:
        """Delete every saved memory and its search index entries."""
        with self._connect() as db:
            count = db.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            if self.fts_available:
                db.execute("DELETE FROM memories_fts")
            db.execute("DELETE FROM memories")
        return int(count)

    def export_json(self) -> str:
        return json.dumps({"version": 1, "memories": self.list(10000)}, ensure_ascii=False, indent=2)
