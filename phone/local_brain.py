"""NEXUS Local Instant Brain — answers that never spend free-provider quota.

Most chat AIs always hit a remote model. NEXUS keeps a deterministic on-device /
on-server path for clock, math, identity, and quota self-help so Render Free
cold starts and provider 429s do not brick everyday questions.
"""
from __future__ import annotations

import ast
import math
import operator
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Dict, Optional

try:
    from zoneinfo import ZoneInfo as _ZoneInfo
except Exception:  # pragma: no cover - broken/missing zoneinfo on some APKs
    _ZoneInfo = None

_SOURCE = "local:instant"


def _is_emoji_only(value: str) -> bool:
    """Recognize emoji/symbol-only messages without classifying plain digits as emoji."""
    value = value or ""
    if not value.strip():
        return False
    has_keycap = "\u20e3" in value
    for char in value:
        codepoint = ord(char)
        if char.isspace() or char in ("\u200d", "\ufe0e", "\ufe0f", "\u20e3"):
            continue
        if 0xE0020 <= codepoint <= 0xE007F:  # emoji tag sequence
            continue
        if has_keycap and char in "0123456789#*":
            continue
        if unicodedata.category(char) in ("So", "Sk"):
            continue
        return False
    return True

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_SAFE_UNARY = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_MATH_PREFIX = re.compile(
    r"(?is)^\s*(?:oblicz|policz|ile\s+(?:to|jest|wynosi)|calculate|compute|math)\s*[:\-]?\s*(.+)$"
)
_BARE_MATH = re.compile(r"^\s*[\d\(\)\.,\s\+\-\*/%^]+[=?]?\s*$")
_PERCENT_OF = re.compile(
    r"(?is)^\s*([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+))\s*"
    r"(?:%|procent(?:a|ów)?)\s*(?:z|of)\s*"
    r"([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+))\s*$"
)
# Match clock/date: "która godzina", "jaka data", "jaki dziś dzień", "jaki mamy dzień".
_TIME_RE = re.compile(
    r"(?is)^\s*((jaki|jaka|kt[oó]ra)\s+((jest|mamy|dzi[sś])\s+)*)?"
    r"(czas|godzina|data|dzie[nń]|day|date|time|clock)\b"
)
_IDENTITY_RE = re.compile(
    r"(?is)^\s*(kim\s+jeste[sś]|co\s+potrafisz|co\s+umiesz|who\s+are\s+you|"
    r"what\s+can\s+you\s+do|help|pomoc|komendy)\s*[?.!]?\s*$"
)
_QUOTA_RE = re.compile(
    r"(?is)^\s*(limit|limity|quota|429|dlaczego\s+wolno|za\s+wolno|"
    r"brak\s+odpowiedzi|status\s+limit|free\s+tier)\b"
)
# Whole-command only: "diag" / "nexus diag" / "diagnostyka" — not "diagnoza".
_DIAG_RE = re.compile(
    r"(?is)^\s*(?:nexus\s+)?(?:\bdiag\b|diagnostyka|self[\s\-]?test|status\s+nexus)\s*[?.!]?\s*$"
)
# "dzień dobry" / "dobry dzień" / "dzień dobry!" are greetings, not date questions.
_GREETING_DAY_RE = re.compile(
    r"(?is)^\s*(?:dzie[nń]\s+dobry|dobry\s+dzie[nń])\b"
)
_VERSION_RE = re.compile(
    r"(?is)^\s*(jaka\s+)?wersja(\s+nexus)?\s*[?.!]?\s*$"
)
_COST_RE = re.compile(
    r"(?is)^\s*(czy\s+to\s+zu[zż]y(wa|je)\s+quota|ile\s+kosztuje|spali\s+limit|"
    r"does\s+this\s+cost|will\s+this\s+use\s+quota)\b"
)
_UNIQUE_RE = re.compile(
    r"(?is)^\s*(co\s+jest\s+unikalne|unikalne\s+funkcje|czego\s+nie\s+ma\s+chatgpt|"
    r"what\s+makes\s+you\s+unique)\s*[?.!]?\s*$"
)

_DAYS_PL = (
    "poniedziałek",
    "wtorek",
    "środa",
    "czwartek",
    "piątek",
    "sobota",
    "niedziela",
)
_MONTHS_PL = (
    "stycznia",
    "lutego",
    "marca",
    "kwietnia",
    "maja",
    "czerwca",
    "lipca",
    "sierpnia",
    "września",
    "października",
    "listopada",
    "grudnia",
)


def _eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
        left = _eval_ast(node.left)
        right = _eval_ast(node.right)
        if isinstance(node.op, ast.Pow) and (abs(left) > 1e6 or right > 32 or right < -8):
            raise ValueError("power too large")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ZeroDivisionError("division by zero")
        return float(_SAFE_BINOPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY:
        return float(_SAFE_UNARY[type(node.op)](_eval_ast(node.operand)))
    raise ValueError("unsupported expression")


def _format_math_value(value: float) -> Optional[str]:
    if not math.isfinite(value):
        return None
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return "{:.10g}".format(value)


def _safe_math(expression: str) -> Optional[str]:
    cleaned = expression.strip().rstrip("=?").replace("^", "**")
    if not cleaned or len(cleaned) > 80:
        return None
    try:
        # Polish decimal comma and explicit "percent of" expressions are
        # normalized before AST parsing. No eval/exec or arbitrary names.
        percent_match = _PERCENT_OF.fullmatch(cleaned)
        if percent_match:
            percent = float(percent_match.group(1).replace(",", "."))
            base = float(percent_match.group(2).replace(",", "."))
            return _format_math_value(percent * base / 100.0)
        cleaned = re.sub(r"(?<=\d),(?=\d)", ".", cleaned)
        tree = ast.parse(cleaned, mode="eval")
        return _format_math_value(_eval_ast(tree))
    except (ArithmeticError, OverflowError, ValueError, TypeError, SyntaxError):
        return None


def _now_pl() -> datetime:
    """Poland wall-clock; fall back to device local tz when tzdata is missing (APK)."""
    if _ZoneInfo is not None:
        try:
            return datetime.now(_ZoneInfo("Europe/Warsaw"))
        except Exception:
            pass
    try:
        return datetime.now().astimezone()
    except Exception:
        return datetime.now(timezone.utc)


def _format_date_pl(now: datetime) -> str:
    day = _DAYS_PL[now.weekday()]
    month = _MONTHS_PL[now.month - 1]
    return "{}, {} {} {}".format(day, now.day, month, now.year)


def _result(answer: str, *, kind: str) -> Dict[str, Any]:
    return {
        "answer": answer.strip(),
        "models_used": [_SOURCE],
        "model_answers": [{"model": _SOURCE, "answer": answer.strip()}],
        "synthesis_model": None,
        "errors": [],
        "mode": "local_instant",
        "local_kind": kind,
        "note": (
            "Local Instant Brain: odpowiedź bez wywołania darmowych API "
            "(zero quota, działa też przy cold start Render)."
        ),
    }


def try_local_answer(
    message: str,
    *,
    assistant_name: str = "NEXUS",
    app_version: str = "",
) -> Optional[Dict[str, Any]]:
    """Return a local answer dict or None to fall through to free providers."""
    text = (message or "").strip()
    if not text or len(text) > 400:
        return None

    if _is_emoji_only(text):
        return _result("Widzę same emoji 🙂 Co chcesz nimi przekazać?", kind="emoji")

    name = (assistant_name or "NEXUS").strip() or "NEXUS"

    if _DIAG_RE.match(text) or _VERSION_RE.match(text):
        now = _now_pl()
        ver = app_version.strip() or "serwer"
        answer = (
            "Diagnostyka lokalna {} (bez API):\n"
            "• wersja klienta/kontekst: {}\n"
            "• czas PL: {}\n"
            "• tryb: Local Instant Brain -> dopiero potem hedged free models\n"
            "• limity: HTTP 429 chłodzi model ~60s; keep-warm budzi Render Free\n"
            "Komendy lokalne: czas, data, oblicz 2+2, kim jesteś, limity, nexus diag."
        ).format(name, ver, now.strftime("%Y-%m-%d %H:%M:%S %Z"))
        return _result(answer, kind="diag")

    if _IDENTITY_RE.match(text):
        answer = (
            "Jestem {} — darmowy asystent multi-model na telefon.\n"
            "Unikalne: Local Instant Brain (czas/math/diag bez quota), hedged free path "
            "(pierwszy zdrowy model wygrywa), cooldown po 429, stream+cancel, keep-warm Render Free.\n"
            "Nie jestem ChatGPT-for-pay: zero paid fallback. Napisz „limity” albo „nexus diag”."
        ).format(name)
        return _result(answer, kind="identity")

    if _QUOTA_RE.search(text) and len(text) < 120:
        answer = (
            "Jak NEXUS broni darmowych limitów:\n"
            "1) Local Instant Brain — czas/math/diag nie ruszają API.\n"
            "2) Hedge — zwykle 1 szybki model; backup tylko gdy pierwszy się wlecze.\n"
            "3) Po HTTP 429 model dostaje cooldown; następne pytanie bierze kogoś innego z puli.\n"
            "4) Krótki cache identycznych retry (~90s).\n"
            "5) Keep-warm pinga /health, żeby Render Free nie spał przy każdej wiadomości.\n"
            "6) Strażnik quoty na telefonie ostrzega, gdy modele już chłodzą.\n"
            "Jeśli wszyscy są na limicie — poczekaj minutę; nie ma płatnego fallbacku."
        )
        return _result(answer, kind="quota")

    if _COST_RE.search(text) and len(text) < 140:
        answer = (
            "Mapa kosztu (unikalne dla NEXUS):\n"
            "• 0 quota: czas, data, math, limity, diag, paszport, pinezka …\n"
            "• 1× free API (typowo): zwykłe pytanie -> hedged primary\n"
            "• +1 backup tylko gdy primary jest wolny\n"
            "• Render Free cold start to czas, nie tokeny providera\n"
            "Napisz pytanie normalnie albo „paszport”, żeby zobaczyć ostatnie trasy odpowiedzi."
        )
        return _result(answer, kind="cost_map")

    if _UNIQUE_RE.match(text):
        answer = (
            "Czego zwykle nie ma ChatGPT / Gemini w jednej darmowej apce:\n"
            "• Local Instant Brain (odpowiedzi bez API przy cold start / 429)\n"
            "• Hedged free multi-model z cooldownem zamiast płatnego fallbacku\n"
            "• Pinezki faktów tylko na urządzeniu\n"
            "• Paszport odpowiedzi (lokalny audyt: ścieżka, latency, cooling)\n"
            "• Strażnik quoty przed wysyłką gdy pool się pali\n"
            "• Wake-ahead /health + keep-warm Render Free"
        )
        return _result(answer, kind="unique")

    if _TIME_RE.match(text) and len(text) < 100 and not _GREETING_DAY_RE.match(text):
        now = _now_pl()
        lower = text.lower()
        want_date = any(token in lower for token in ("dat", "dzie", "day", "date"))
        want_time = any(
            token in lower for token in ("czas", "godzin", "time", "clock", "hour")
        )
        # Compound: "która godzina i jaki dziś dzień?" → both clock and weekday/date.
        if want_date and want_time:
            answer = "Jest {} · dziś jest {} (Europe/Warsaw).".format(
                now.strftime("%H:%M:%S"),
                _format_date_pl(now),
            )
            return _result(answer, kind="datetime")
        if want_date:
            answer = "Dziś jest {} (Europe/Warsaw).".format(_format_date_pl(now))
            return _result(answer, kind="date")
        answer = "Jest {} (Europe/Warsaw).".format(now.strftime("%H:%M:%S"))
        return _result(answer, kind="time")

    math_match = _MATH_PREFIX.match(text)
    expr = math_match.group(1) if math_match else (text if _BARE_MATH.match(text) else "")
    if expr:
        value = _safe_math(expr)
        if value is not None:
            return _result("Wynik: {}".format(value), kind="math")

    return None
