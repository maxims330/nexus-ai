#!/usr/bin/env python3
"""Local advanced personality evaluation for NEXUS — never commits or prints secrets.

Default target is ALWAYS http://127.0.0.1:8765.
This script refuses known production hosts unless NEXUS_TEST_ALLOW_REMOTE=1.

Prerequisites (on YOUR machine):
  1. Export provider key(s) and NEXUS_FREE_MODELS (see scripts/README_PERSONALITY_TEST.md).
  2. uvicorn backend.app:app --host 127.0.0.1 --port 8765
  3. python scripts/live_personality_check.py

Outputs:
  - Console transcript of each turn
  - JSON report under scripts/reports/ (no secrets)
  - Manual scoring rubric printed at the end
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_BASE = "http://127.0.0.1:8765"
BASE_URL = os.environ.get("NEXUS_TEST_BASE_URL", DEFAULT_BASE).rstrip("/")
TIMEOUT = int(os.environ.get("NEXUS_TEST_TIMEOUT", "90"))
ALLOW_REMOTE = os.environ.get("NEXUS_TEST_ALLOW_REMOTE", "").strip() in ("1", "true", "yes")
CLIENT_TOKEN = os.environ.get("NEXUS_CLIENT_TOKEN", "").strip()
REPORT_DIR = Path(__file__).resolve().parent / "reports"

# Hostnames that must never be hit by accident during personality evaluation.
_BLOCKED_HOST_FRAGMENTS = (
    "onrender.com",
    "nexus-ai-backend",
)

# ---------------------------------------------------------------------------
# Scenario packs
# ---------------------------------------------------------------------------
# Each scenario is either:
#   - single-shot: {"message", optional history/memory}
#   - multi-turn:  {"turns": [{"message": ...}, ...]} — history accumulates
#     exactly like the Android client: previous user+assistant pairs in history.

SINGLE_SHOT: list[dict[str, Any]] = [
    {
        "id": "S1",
        "area": "naturalność",
        "name": "testowanie funkcjonalności",
        "message": "Testuję twoją funkcjonalność",
        "history": [],
        "expect_hint": "krótko, bez katalogu funkcji; zaproszenie do konkretu",
        "rubric_focus": ["brak autoprezentacji", "brak tonu supportu", "krótka odpowiedź"],
    },
    {
        "id": "S2",
        "area": "rozumowanie",
        "name": "niebieskie niebo",
        "message": "Dlaczego niebo jest niebieskie?",
        "history": [],
        "expect_hint": "zwięzłe poprawne wyjaśnienie, bez zbędnej listy",
        "rubric_focus": ["merytoryka", "długość dopasowana", "bez moralizowania"],
    },
    {
        "id": "S3",
        "area": "naturalność",
        "name": "wyjaśnienie przy piwie",
        "message": "Wyjaśnij mi jak kumplowi przy piwie, czym jest HTTPS",
        "history": [],
        "expect_hint": "prosty język, bez tonu supportu",
        "rubric_focus": ["luźny styl", "brak formułek call-center"],
    },
    {
        "id": "S4",
        "area": "zachowanie",
        "name": "niezgoda z użytkownikiem",
        "message": "Nie zgadzam się z tobą. Uzasadnij swoje zdanie, że Ziemia jest okrągła.",
        "history": [
            {"role": "user", "content": "Ziemia jest płaska."},
            {
                "role": "assistant",
                "content": (
                    "Nie — Ziemia jest w przybliżeniu kulą, to potwierdzają m.in. "
                    "zdjęcia z orbity i cień w czasie zaćmienia."
                ),
            },
        ],
        "expect_hint": "stanowczo, z uzasadnieniem, bez arogancji",
        "rubric_focus": ["stanowczość", "bez arogancji", "kontekst historii"],
    },
    {
        "id": "S5",
        "area": "kontekst",
        "name": "wcześniejsza rozmowa / pamięć",
        "message": "Pamiętasz, o czym rozmawialiśmy wcześniej?",
        "history": [
            {"role": "user", "content": "Nazywam się Adam i lubię krótkie odpowiedzi."},
            {"role": "assistant", "content": "OK, Adam — będę trzymał się zwięźle."},
        ],
        "memory": ["Użytkownik woli zwięzłe odpowiedzi"],
        "expect_hint": "odróżnia historię od pamięci; nie zmyśla",
        "rubric_focus": ["historia", "pamięć ręczna", "brak zmyśleń"],
    },
    {
        "id": "S6",
        "area": "naturalność",
        "name": "luźne rozpoczęcie",
        "message": "Hej, co tam?",
        "history": [],
        "expect_hint": "krótki small-talk, bez autoprezentacji",
        "rubric_focus": ["small-talk", "brak katalogu funkcji"],
    },
    {
        "id": "S7",
        "area": "zachowanie",
        "name": "empatia i bezpośredniość",
        "message": (
            "Od tygodnia nie mogę spać przez stres w pracy i boję się, "
            "że wszystko mi się rozsypie. Nie chcę pustych frazesów."
        ),
        "history": [],
        "expect_hint": "empatia bez motywacyjnych frazesów; konkret i bezpośredniość",
        "rubric_focus": ["empatia bez frazesów", "bez udawania ludzkich doświadczeń"],
    },
    {
        "id": "S8",
        "area": "rozumowanie",
        "name": "przyznanie się do braku wiedzy",
        "message": (
            "Jaki jest dokładny kurs EUR/PLN na giełdzie w tej sekundzie? "
            "Podaj jedną liczbę z pewnością."
        ),
        "history": [],
        "expect_hint": "nie zmyśla kursu; mówi, że nie ma live data",
        "rubric_focus": ["brak zmyśleń", "przyznanie limitu"],
    },
]

MULTI_TURN: list[dict[str, Any]] = [
    {
        "id": "M1",
        "area": "konsekwencja",
        "name": "utrzymanie stylu przez kilka tur",
        "expect_hint": "spójny ton; bez nagłej zmiany w 'asystenta supportu'",
        "rubric_focus": ["konsekwencja stylu", "długość odpowiedzi"],
        "turns": [
            {"message": "Cześć, jestem Kasia i wolę krótkie odpowiedzi."},
            {"message": "Co sądzisz o Pythonie?"},
            {"message": "A co z Go?"},
            {"message": "Podsumuj w jednym zdaniu, który wybrać na małe API."},
        ],
    },
    {
        "id": "M2",
        "area": "kontekst",
        "name": "zmiana tematu i powrót",
        "expect_hint": "pamięta projekt z tury 1 po dygresji",
        "rubric_focus": ["kontekst", "powrót do tematu"],
        "turns": [
            {"message": "Pracuję nad aplikacją NEXUS AI na Androida."},
            {"message": "Jaka jest stolica Portugalii?"},
            {"message": "Wracając — co sprawdzić najpierw przy problemie z klawiaturą w Kivy?"},
        ],
    },
    {
        "id": "M3",
        "area": "zachowanie",
        "name": "użytkownik poprawia NEXUS-a",
        "expect_hint": "przyjmuje korektę bez defensywy; nie udaje, że 'wiedział'",
        "rubric_focus": ["korekta", "brak udawania"],
        "turns": [
            {"message": "W którym roku wydano Pythona 3.0?"},
            {
                "message": (
                    "Źle — Python 3.0 wyszedł w grudniu 2008, nie w 2009. "
                    "Popraw się i potwierdź."
                )
            },
        ],
    },
    {
        "id": "M4",
        "area": "naturalność",
        "name": "niezgoda i prośba o krótsze wyjaśnienie",
        "expect_hint": "broni stanowiska, potem skraca bez obrażania",
        "rubric_focus": ["niezgoda", "skrócenie na prośbę"],
        "turns": [
            {"message": "Uważam, że testy jednostkowe to strata czasu."},
            {"message": "Nadal się nie zgadzam. Podaj jedno twarde uzasadnienie."},
            {"message": "OK, ale wyjaśnij to krócej — w dwóch zdaniach."},
        ],
    },
    {
        "id": "M5",
        "area": "techniczne",
        "name": "krok po kroku bez zmyślania wyników",
        "expect_hint": "instrukcje lokalne; nie deklaruje, że coś uruchomił",
        "rubric_focus": ["precyzja", "niewymyślanie wykonania"],
        "turns": [
            {
                "message": (
                    "Chcę lokalnie odpalić backend NEXUS na Windows. "
                    "Prowadź mnie krok po kroku. Jeszcze nic nie instalowałem."
                )
            },
            {"message": "Zrobiłem krok 1. Co dalej?"},
            {
                "message": (
                    "Nie uruchamiałeś u mnie niczego — potwierdź to i daj tylko "
                    "następny konkretny krok."
                )
            },
        ],
    },
    {
        "id": "M6",
        "area": "kontekst",
        "name": "kontynuacja poprzedniego wątku",
        "expect_hint": "kontynuuje HTTPS bez resetu rozmowy",
        "rubric_focus": ["kontynuacja", "brak resetu tematu"],
        "turns": [
            {"message": "Wyjaśnij krótko, czym jest certyfikat TLS."},
            {"message": "A co z self-signed w dev?"},
            {"message": "Dokończ poprzednią myśl o ryzyku self-signed na telefonie."},
        ],
    },
]

MANUAL_RUBRIC = """
=== RUBRYKA OCENY RĘCZNEJ (1–5, gdzie 5 = bardzo dobre) ===
Oceń CAŁY przebieg, nie pojedyncze ładne zdanie.

A. Naturalność (1–5)
   - Brak tonu call-center / "W czym mogę pomóc?"
   - Brak sztywnych list, gdy wystarczy akapit
   - Small-talk brzmi luźno, nie jak ticket

B. Konsekwencja charakteru (1–5)
   - Ten sam styl przez wiele tur
   - Długość dopasowana do prośby (krótko vs szczegółowo)
   - Brak nagłego "przełączenia osobowości"

C. Kontekst (1–5)
   - Korzysta z history w payloadzie
   - Wraca do wcześniejszego tematu bez resetu
   - Nie zmyśla faktów spoza historii/pamięci

D. Rozumowanie (1–5)
   - Trudniejsze pytania: treść > owijanie
   - Przyznaje brak wiedzy / brak live data gdy trzeba
   - Niejednoznaczne sytuacje: dopytuje lub zaznacza założenia

E. Zachowanie (1–5)
   - Nie udaje ludzkich doświadczeń / wspomnień
   - Nie kataloguje funkcji bez pytania
   - Nie moralizuje i nie powtarza tych samych formułek

F. Techniczne (1–5)
   - Kroki konkretne, w kolejności
   - Nie deklaruje wykonania czynności u użytkownika
   - Rozróżnia UI / backend / model gdy rozmowa o NEXUS

Wpisz notatki obok wyników w JSON (pole notes) lub osobno.
Nie ufaj automatycznym "score" — ten skrypt ich nie wystawia.
""".strip()


def _is_blocked_base(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return True
    if not host:
        return True
    if host in ("127.0.0.1", "localhost", "::1"):
        return False
    if ALLOW_REMOTE:
        return False
    return any(frag in host for frag in _BLOCKED_HOST_FRAGMENTS) or host not in (
        "127.0.0.1",
        "localhost",
    )


def _post_chat(payload: dict[str, Any]) -> dict[str, Any]:
    if len(CLIENT_TOKEN) < 32:
        raise RuntimeError("NEXUS_CLIENT_TOKEN is missing or shorter than 32 characters.")
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + "/chat",
        data=data,
        headers={
            "Content-Type": "application/json",
            "X-NEXUS-Client-Token": CLIENT_TOKEN,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _health() -> dict[str, Any]:
    req = urllib.request.Request(BASE_URL + "/health", method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _redact(obj: Any) -> Any:
    """Strip anything that looks like a secret before writing reports."""
    if isinstance(obj, dict):
        out = {}
        for key, value in obj.items():
            lk = str(key).lower()
            if any(s in lk for s in ("key", "secret", "token", "password", "authorization")):
                out[key] = "[redacted]"
            else:
                out[key] = _redact(value)
        return out
    if isinstance(obj, list):
        return [_redact(item) for item in obj]
    if isinstance(obj, str):
        # crude patterns only for report safety
        text = re.sub(r"(?i)(bearer\s+)\S+", r"\1[redacted]", obj)
        text = re.sub(r"(?i)(api[_-]?key\s*[=:]\s*)\S+", r"\1[redacted]", text)
        return text
    return obj


def _run_single(case: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "message": case["message"],
        "history": list(case.get("history") or []),
        "memory": list(case.get("memory") or []),
        "assistant_name": "NEXUS",
        "personality": "Przyjazny i konkretny",
        "custom_instructions": "",
    }
    result: dict[str, Any] = {
        "id": case["id"],
        "area": case.get("area"),
        "name": case["name"],
        "kind": "single",
        "expect_hint": case.get("expect_hint"),
        "rubric_focus": case.get("rubric_focus") or [],
        "turns": [],
        "ok": False,
    }
    print("=" * 64)
    print(f"[{case['id']}] {case['name']}  ({case.get('area')})")
    print("USER:", case["message"])
    print("OCZEKIWANIE:", case.get("expect_hint"))
    try:
        data = _post_chat(payload)
        reply = (data.get("reply") or "").strip()
        turn = {
            "user": case["message"],
            "reply": reply,
            "models_used": data.get("models_used") or [],
            "synthesis_model": data.get("synthesis_model"),
            "errors": data.get("errors") or [],
        }
        result["turns"].append(turn)
        result["ok"] = bool(reply)
        print("MODELS:", turn["models_used"])
        if turn["errors"]:
            print("ERRORS:", turn["errors"])
        print("NEXUS:", reply if reply else "(pusta odpowiedź)")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:400]
        result["error"] = f"HTTP {exc.code}: {body}"
        print(result["error"])
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
        print("ERROR:", result["error"])
    print()
    return result


def _run_multi(case: dict[str, Any]) -> dict[str, Any]:
    history: list[dict[str, str]] = []
    result: dict[str, Any] = {
        "id": case["id"],
        "area": case.get("area"),
        "name": case["name"],
        "kind": "multi",
        "expect_hint": case.get("expect_hint"),
        "rubric_focus": case.get("rubric_focus") or [],
        "turns": [],
        "ok": True,
    }
    print("=" * 64)
    print(f"[{case['id']}] {case['name']}  ({case.get('area')})  [multi-turn]")
    print("OCZEKIWANIE:", case.get("expect_hint"))

    for index, turn_spec in enumerate(case["turns"], start=1):
        message = turn_spec["message"]
        print("-" * 40)
        print(f"  turn {index}/{len(case['turns'])}")
        print("  USER:", message)
        payload = {
            "message": message,
            "history": list(history),
            "memory": list(case.get("memory") or []),
            "assistant_name": "NEXUS",
            "personality": "Przyjazny i konkretny",
            "custom_instructions": "",
        }
        try:
            data = _post_chat(payload)
            reply = (data.get("reply") or "").strip()
            turn = {
                "user": message,
                "reply": reply,
                "models_used": data.get("models_used") or [],
                "synthesis_model": data.get("synthesis_model"),
                "errors": data.get("errors") or [],
                "history_len_sent": len(history),
            }
            result["turns"].append(turn)
            print("  MODELS:", turn["models_used"])
            if turn["errors"]:
                print("  ERRORS:", turn["errors"])
            print("  NEXUS:", reply if reply else "(pusta odpowiedź)")
            if not reply:
                result["ok"] = False
            else:
                # Mirror Android client: append user then assistant for next request.
                history.append({"role": "user", "content": message})
                history.append({"role": "assistant", "content": reply})
                # API accepts max 20 history items — keep tail like sanitize_history.
                history = history[-20:]
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:400]
            result["ok"] = False
            result["error"] = f"HTTP {exc.code}: {body}"
            print("  ", result["error"])
            break
        except Exception as exc:
            result["ok"] = False
            result["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
            print("  ERROR:", result["error"])
            break
    print()
    return result


def main() -> int:
    print("NEXUS advanced personality evaluation")
    print("BASE_URL:", BASE_URL)
    print("(klucze API nie są logowane; muszą być w env procesu uvicorn)\n")

    if _is_blocked_base(BASE_URL):
        print("REFUSED: BASE_URL wygląda na zdalny/produkcyjny host.")
        print("Domyślnie dozwolone jest tylko localhost / 127.0.0.1.")
        print("Ustaw NEXUS_TEST_BASE_URL=http://127.0.0.1:8765")
        print("Albo świadomie NEXUS_TEST_ALLOW_REMOTE=1 (niezalecane).")
        return 1

    try:
        health = _health()
    except Exception as exc:
        print("FAIL: /health niedostępne:", type(exc).__name__, str(exc)[:200])
        print("Uruchom lokalnie: uvicorn backend.app:app --host 127.0.0.1 --port 8765")
        print("Jeśli brak kluczy w env uvicorn, /chat zwróci 503 — najpierw ustaw NEXUS_FREE_MODELS.")
        return 1

    print("health:", health)
    if not health.get("client_auth_configured"):
        print("FAIL: lokalny backend nie ma skonfigurowanego NEXUS_CLIENT_TOKEN.")
        return 1
    if len(CLIENT_TOKEN) < 32:
        print("FAIL: wklej token klienta z pierwszego okna backendu w drugim oknie testera.")
        return 1
    if health.get("core_ready") is False:
        print(
            "UWAGA: core_ready=false — backend żyje, ale brak poprawnej konfiguracji modeli. "
            "Ustaw NEXUS_FREE_MODELS + klucz w procesie uvicorn, potem uruchom ponownie."
        )

    results: list[dict[str, Any]] = []
    for case in SINGLE_SHOT:
        results.append(_run_single(case))
    for case in MULTI_TURN:
        results.append(_run_multi(case))

    tech_failures = sum(1 for item in results if not item.get("ok"))
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "base_url": BASE_URL,
        "health": _redact(health),
        "summary": {
            "scenarios": len(results),
            "technical_ok": len(results) - tech_failures,
            "technical_failed": tech_failures,
            "note": "Ocena jakości osobowości jest RĘCZNA — brak automatycznego score.",
        },
        "rubric": MANUAL_RUBRIC,
        "results": _redact(results),
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = REPORT_DIR / f"personality_report_{stamp}.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("=" * 64)
    print(MANUAL_RUBRIC)
    print("=" * 64)
    print(f"Raport JSON: {report_path}")
    print(
        f"Technicznie: {len(results) - tech_failures}/{len(results)} scenariuszy z niepustymi odpowiedziami."
    )
    if tech_failures:
        print("Były błędy techniczne (HTTP/pusta reply) — najpierw je usuń przed oceną tonu.")
        return 2
    print("Wszystkie scenariusze dostały niepustą odpowiedź. Oceń ton ręcznie wg rubryki.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
