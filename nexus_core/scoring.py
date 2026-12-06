"""Heuristic answer quality scoring for free multi-model routing.

This does not call paid models. Scores are deterministic and local so NEXUS can
skip an expensive synthesis round when one answer clearly dominates.
"""
from __future__ import annotations

import re
from typing import Dict, List


_HEDGE = re.compile(
    r"\b(nie wiem|nie jestem pewien|nie jestem pewna|możliwe że|prawdopodobnie|"
    r"as an ai|i don't know|i'm not sure|cannot help)\b",
    re.I,
)
_REFUSAL = re.compile(
    r"\b(nie mogę|nie potrafię|i can't|i cannot|as an ai language model)\b",
    re.I,
)
_STRUCTURE = re.compile(r"(^|\n)\s*([-*•]|\d+[.)])\s+", re.M)


def score_answer(question: str, answer: str) -> Dict[str, float]:
    """Return component scores and a total in roughly 0..100."""
    q = (question or "").strip()
    a = (answer or "").strip()
    if not a:
        return {"total": 0.0, "length": 0, "overlap": 0, "structure": 0, "confidence": 0}

    length = len(a)
    # Prefer substantive but not rambling answers.
    if length < 40:
        length_score = length / 40.0 * 15.0
    elif length <= 1200:
        length_score = 25.0
    elif length <= 2500:
        length_score = 18.0
    else:
        length_score = 10.0

    q_tokens = {t for t in re.findall(r"[a-zA-ZąćęłńóśźżĄĆĘŁŃÓŚŹŻ0-9]{3,}", q.lower())}
    a_tokens = {t for t in re.findall(r"[a-zA-ZąćęłńóśźżĄĆĘŁŃÓŚŹŻ0-9]{3,}", a.lower())}
    if q_tokens:
        overlap = 30.0 * (len(q_tokens & a_tokens) / max(1, len(q_tokens)))
    else:
        overlap = 15.0

    structure = 15.0 if _STRUCTURE.search(a) or "\n" in a else 6.0
    confidence = 20.0
    if _HEDGE.search(a):
        confidence -= 8.0
    if _REFUSAL.search(a):
        confidence -= 12.0
    if a.count("?") > 3 and length < 200:
        confidence -= 5.0
    confidence = max(0.0, confidence)

    total = length_score + overlap + structure + confidence
    return {
        "total": round(total, 2),
        "length": round(length_score, 2),
        "overlap": round(overlap, 2),
        "structure": round(structure, 2),
        "confidence": round(confidence, 2),
    }


def rank_answers(question: str, answers: List[Dict[str, str]]) -> List[Dict]:
    ranked = []
    for item in answers:
        scores = score_answer(question, item.get("answer", ""))
        ranked.append({
            "model": item.get("model", ""),
            "answer": item.get("answer", ""),
            "scores": scores,
        })
    ranked.sort(key=lambda row: row["scores"]["total"], reverse=True)
    return ranked


def should_skip_synthesis(ranked: List[Dict], margin: float = 12.0) -> bool:
    """Skip judge call when the top answer clearly beats the runner-up."""
    if not ranked:
        return False
    if len(ranked) == 1:
        return True
    top = ranked[0]["scores"]["total"]
    second = ranked[1]["scores"]["total"]
    return top >= 55.0 and (top - second) >= margin
