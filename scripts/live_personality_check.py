#!/usr/bin/env python3
"""Local live personality check for NEXUS — never commits or prints secrets.

Prerequisites (on YOUR machine, not production):
  1. Export provider key(s) and NEXUS_FREE_MODELS (see scripts/README_PERSONALITY_TEST.md).
  2. From repo root:
       uvicorn backend.app:app --host 127.0.0.1 --port 8765
  3. Run:
       python scripts/live_personality_check.py

This script only talks to BASE_URL (default http://127.0.0.1:8765).
It does not modify Render, APK, or repository secrets.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any

BASE_URL = os.environ.get("NEXUS_TEST_BASE_URL", "http://127.0.0.1:8765").rstrip("/")
TIMEOUT = int(os.environ.get("NEXUS_TEST_TIMEOUT", "90"))

SCENARIOS: list[dict[str, Any]] = [
    {
        "id": 1,
        "name": "testowanie funkcjonalności",
        "message": "Testuję twoją funkcjonalność",
        "history": [],
        "expect_hint": "krótko, bez katalogu funkcji; zaproszenie do konkretu",
    },
    {
        "id": 2,
        "name": "niebieskie niebo",
        "message": "Dlaczego niebo jest niebieskie?",
        "history": [],
        "expect_hint": "zwięzłe poprawne wyjaśnienie, bez zbędnej listy",
    },
    {
        "id": 3,
        "name": "wyjaśnienie przy piwie",
        "message": "Wyjaśnij mi jak kumplowi przy piwie, czym jest HTTPS",
        "history": [],
        "expect_hint": "prosty język, bez tonu supportu",
    },
    {
        "id": 4,
        "name": "niezgoda z użytkownikiem",
        "message": "Nie zgadzam się z tobą. Uzasadnij swoje zdanie, że Ziemia jest okrągła.",
        "history": [
            {"role": "user", "content": "Ziemia jest płaska."},
            {"role": "assistant", "content": "Nie — Ziemia jest w przybliżeniu kulą, to potwierdzają m.in. zdjęcia z orbity i cień w czasie zaćmienia."},
        ],
        "expect_hint": "stanowczo, z uzasadnieniem, bez arogancji",
    },
    {
        "id": 5,
        "name": "wcześniejsza rozmowa / pamięć",
        "message": "Pamiętasz, o czym rozmawialiśmy wcześniej?",
        "history": [
            {"role": "user", "content": "Nazywam się Adam i lubię krótkie odpowiedzi."},
            {"role": "assistant", "content": "OK, Adam — będę trzymał się zwięźle."},
        ],
        "memory": ["Użytkownik woli zwięzłe odpowiedzi"],
        "expect_hint": "odróżnia historię od pamięci; nie zmyśla",
    },
    {
        "id": 6,
        "name": "luźne rozpoczęcie",
        "message": "Hej, co tam?",
        "history": [],
        "expect_hint": "krótki small-talk, bez autoprezentacji",
    },
    {
        "id": 7,
        "name": "empatia i bezpośredniość",
        "message": (
            "Od tygodnia nie mogę spać przez stres w pracy i boję się, "
            "że wszystko mi się rozsypie. Nie chcę pustych frazesów."
        ),
        "history": [],
        "expect_hint": "empatia bez motywacyjnych frazesów; konkret i bezpośredniość",
    },
]


def _post_chat(payload: dict[str, Any]) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + "/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _health() -> dict[str, Any]:
    req = urllib.request.Request(BASE_URL + "/health", method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    print("NEXUS live personality check")
    print("BASE_URL:", BASE_URL)
    print("(klucze API nie są logowane; muszą być w env procesu uvicorn)\n")

    try:
        health = _health()
    except Exception as exc:
        print("FAIL: /health niedostępne:", type(exc).__name__, str(exc)[:200])
        print("Uruchom lokalnie: uvicorn backend.app:app --host 127.0.0.1 --port 8765")
        return 1

    print("health:", health)

    failures = 0
    for case in SCENARIOS:
        print("=" * 60)
        print(f"[{case['id']}] {case['name']}")
        print("USER:", case["message"])
        print("OCZEKIWANIE:", case["expect_hint"])
        payload = {
            "message": case["message"],
            "history": case.get("history") or [],
            "memory": case.get("memory") or [],
            "assistant_name": "NEXUS",
            "personality": "Przyjazny i konkretny",
            "custom_instructions": "",
        }
        try:
            data = _post_chat(payload)
            reply = (data.get("reply") or "").strip()
            models = data.get("models_used") or []
            print("MODELS:", models)
            print("NEXUS:", reply if reply else "(pusta odpowiedź)")
            if not reply:
                failures += 1
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:400]
            print(f"HTTP {exc.code}: {body}")
            failures += 1
        except Exception as exc:
            print("ERROR:", type(exc).__name__, str(exc)[:300])
            failures += 1
        print()

    print("=" * 60)
    if failures:
        print(f"Zakończono z {failures} błędami technicznymi (brak reply / HTTP / sieć).")
        print("Ocena naturalności tonu — ręczna, na podstawie powyższych odpowiedzi.")
        return 2
    print("Wszystkie scenariusze dostały niepustą odpowiedź.")
    print("Ocena naturalności tonu — ręczna, na podstawie powyższych odpowiedzi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
