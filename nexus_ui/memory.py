"""Longer local memory for NEXUS: store many facts, send the useful ones.

The phone keeps the full list. Each chat request carries a selected slice:
profile facts, facts that match the current message, then recent facts.
The dedicated ``memory`` field is for the updated backend. The same slice is
also folded into ``custom_instructions`` so an older backend still sees it.
"""

from __future__ import annotations

import re
from typing import Iterable

MEMORY_LIMIT = 400
MEMORY_ITEM_CHARS = 500
MEMORY_SEND_ITEMS = 80
MEMORY_SEND_CHARS = 6000
RECALL_CHARS = 1800
RECALL_SNIPPETS = 5
HISTORY_STORE_LIMIT = 240

MEMORY_HEADER = "Fakty zapamiętane przez użytkownika (traktuj jako prawdę użytkownika):"

_SECRET_RE = re.compile(
    r"(?i)("
    r"has[łl]o|password|passwd|token|api[_ -]?key|secret|"
    r"bearer\s+[a-z0-9._\-+/=]{8,}|"
    r"gsk_[a-z0-9_\-]{8,}|"
    r"sk-[a-z0-9_\-]{8,}|"
    r"\bpesel\b|\bnr dowodu\b|numer karty|cvv"
    r")"
)
_TOKEN_RE = re.compile(r"[0-9a-ząćęłńóśźż]{3,}", re.IGNORECASE)
_STOP = frozenset(
    {
        "aby", "ale", "albo", "bardzo", "bez", "będzie", "być", "była", "było",
        "czy", "dla", "dlaczego", "gdzie", "gdy", "ich", "jak", "jaka", "jaki",
        "jest", "jeszcze", "już", "kiedy", "która", "które", "który", "mam",
        "masz", "mnie", "może", "moja", "moje", "mój", "nie", "oraz", "oraz",
        "pod", "przez", "przy", "się", "tak", "też", "tobie", "tylko", "tym",
        "więc", "albo", "oraz", "the", "and", "you", "for", "with",
    }
)
_PROFILE_CUES = (
    "mam na imię",
    "mam na imie",
    "nazywam się",
    "nazywam sie",
    "mieszkam",
    "pracuję",
    "pracuje jako",
    "pracuję jako",
    "uczę się",
    "ucze sie",
    "lubię",
    "lubie",
    "nie lubię",
    "nie lubie",
    "wolę",
    "wole ",
    "nienawidzę",
    "nienawidze",
    "mój ",
    "moja ",
    "moje ",
    "moi ",
    "mojego ",
    "mojej ",
    "jestem z ",
    "mów do mnie",
    "mow do mnie",
    "zwracaj się",
    "zwracaj sie",
    "odpowiadaj mi",
    "nie używaj",
    "nie uzywaj",
    "interesuję się",
    "interesuje sie",
    "mam psa",
    "mam kota",
    "mam dziecko",
    "mam żonę",
    "mam zone",
    "mam męża",
    "mam meza",
)
_EXPLICIT_RE = re.compile(
    r"^(?:zapamiętaj|zapamietaj|pamiętaj|pamietaj)"
    r"(?:\s+że|\s+ze|:)\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_LOCAL_REMEMBER_RE = re.compile(
    r"^(?:pinezka\s+|zapamiętaj:\s*|zapamietaj:\s*|"
    r"zapamiętaj\s+że\s+|zapamietaj\s+ze\s+|"
    r"pamiętaj\s+że\s+|pamietaj\s+ze\s+)(.+)$",
    re.IGNORECASE | re.DOTALL,
)


def normalize_fact(value: str) -> str:
    return " ".join(str(value or "").split()).strip()


def looks_sensitive(value: str) -> bool:
    return bool(_SECRET_RE.search(value or ""))


def tokens(value: str) -> set[str]:
    found = set()
    for raw in _TOKEN_RE.findall(value or ""):
        token = raw.lower()
        if token not in _STOP:
            found.add(token)
    return found


def is_profile_fact(value: str) -> bool:
    lowered = " " + normalize_fact(value).lower() + " "
    return any(cue in lowered for cue in _PROFILE_CUES)


def memory_query(message: str, history: Iterable[dict] | None = None) -> str:
    parts = [str(message or "")]
    for item in list(history or [])[-8:]:
        if isinstance(item, dict) and item.get("role") == "user":
            parts.append(str(item.get("content") or ""))
    return "\n".join(parts)


def select_memory_for_prompt(
    memory: Iterable[str] | None,
    query: str = "",
    *,
    max_items: int = MEMORY_SEND_ITEMS,
    max_chars: int = MEMORY_SEND_CHARS,
) -> list[str]:
    """Pick facts for one reply: matching, then profile, then recent."""
    items = []
    seen = set()
    for raw in memory or []:
        fact = normalize_fact(raw)[:MEMORY_ITEM_CHARS]
        key = fact.casefold()
        if not fact or key in seen:
            continue
        seen.add(key)
        items.append(fact)
    if not items:
        return []

    query_tokens = tokens(query)
    matched = []
    profile = []
    for index, fact in enumerate(items):
        overlap = len(query_tokens & tokens(fact)) if query_tokens else 0
        if overlap:
            matched.append((overlap, index, fact))
        elif is_profile_fact(fact):
            profile.append((index, fact))
    matched.sort(key=lambda row: (row[0], row[1]), reverse=True)

    ordered = []
    used = set()

    def add(fact: str) -> None:
        key = fact.casefold()
        if key not in used:
            ordered.append(fact)
            used.add(key)

    for _overlap, _index, fact in matched:
        add(fact)
    for _index, fact in profile:
        add(fact)
    for fact in reversed(items):
        add(fact)

    chosen = []
    chars = 0
    for fact in ordered:
        extra = len(fact) + (1 if chosen else 0)
        if chosen and chars + extra > max_chars:
            continue
        if not chosen and len(fact) > max_chars:
            chosen.append(fact[:max_chars])
            break
        chosen.append(fact)
        chars += extra
        if len(chosen) >= max_items:
            break
    return chosen


def explicit_remember_fact(message: str) -> str:
    """Return the fact from a local remember command, or ''."""
    text = normalize_fact(message)
    match = _LOCAL_REMEMBER_RE.match(text)
    if not match:
        return ""
    return normalize_fact(match.group(1))[:MEMORY_ITEM_CHARS]


def extract_memory_candidates(message: str) -> list[str]:
    """Conservative facts worth saving from an ordinary user message."""
    text = str(message or "").strip()
    if not text or looks_sensitive(text):
        return []
    found = []
    explicit = _EXPLICIT_RE.match(normalize_fact(text))
    if explicit:
        fact = normalize_fact(explicit.group(1))[:MEMORY_ITEM_CHARS]
        if fact and not looks_sensitive(fact):
            found.append(fact)
        return found

    chunks = re.split(r"(?<=[.!?])\s+|\n+", text)
    for chunk in chunks:
        sentence = normalize_fact(chunk).strip(" .")
        if len(sentence) < 8 or len(sentence) > 240:
            continue
        if sentence.endswith("?") or looks_sensitive(sentence):
            continue
        if is_profile_fact(sentence):
            found.append(sentence[:MEMORY_ITEM_CHARS])
    # Keep order, drop duplicates.
    unique = []
    seen = set()
    for fact in found:
        key = fact.casefold()
        if key not in seen:
            unique.append(fact)
            seen.add(key)
    return unique[:4]


def remember_facts(memory: list[str], facts: Iterable[str], *, limit: int = MEMORY_LIMIT) -> list[str]:
    """Append new non-sensitive facts. Returns the facts that were added."""
    added = []
    known = {normalize_fact(item).casefold() for item in memory}
    for raw in facts:
        fact = normalize_fact(raw)[:MEMORY_ITEM_CHARS]
        key = fact.casefold()
        if not fact or key in known or looks_sensitive(fact):
            continue
        if len(memory) >= limit:
            break
        memory.append(fact)
        known.add(key)
        added.append(fact)
    return added


def recall_prior_context(
    conversations: Iterable[dict] | None,
    *,
    active_id: str | None,
    history: Iterable[dict] | None,
    query: str,
    recent_limit: int = 20,
) -> str:
    """Short snippets from older turns and other chats that match the query."""
    query_tokens = tokens(query)
    if len(query_tokens) < 2:
        return ""

    recent = {
        normalize_fact(item.get("content") or "")
        for item in list(history or [])[-recent_limit:]
        if isinstance(item, dict)
    }
    scored = []
    for conv in conversations or []:
        if not isinstance(conv, dict):
            continue
        title = normalize_fact(conv.get("title") or "Rozmowa")[:42]
        messages = list(conv.get("messages") or [])
        is_active = conv.get("id") == active_id
        searchable = messages[:-recent_limit] if is_active and len(messages) > recent_limit else (
            [] if is_active else messages
        )
        # The live history is the source of truth for the open chat.
        if is_active:
            live = list(history or [])
            searchable = live[:-recent_limit] if len(live) > recent_limit else []
        for item in searchable:
            if not isinstance(item, dict):
                continue
            content = normalize_fact(item.get("content") or "")
            if not content or content in recent:
                continue
            overlap = len(query_tokens & tokens(content))
            if overlap < 2:
                continue
            role = "Ty" if item.get("role") == "user" else "NEXUS"
            snippet = content if len(content) <= 280 else content[:277] + "..."
            scored.append((overlap, "{} / {}: {}".format(title, role, snippet)))

    scored.sort(key=lambda row: row[0], reverse=True)
    lines = []
    used = 0
    seen = set()
    for _score, line in scored:
        if line in seen:
            continue
        extra = len(line) + (1 if lines else 0)
        if lines and used + extra > RECALL_CHARS:
            break
        lines.append(line)
        seen.add(line)
        used += extra
        if len(lines) >= RECALL_SNIPPETS:
            break
    if not lines:
        return ""
    return "Wcześniejsze fragmenty rozmów:\n" + "\n".join("- " + line for line in lines)
