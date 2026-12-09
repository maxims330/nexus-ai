"""NBP currency rates (api.nbp.pl) with PLN conversion."""

from __future__ import annotations

import re
from typing import Any

from backend.tools.cache import CURRENCY_TTL_SECONDS, currency_cache
from backend.tools.http_util import ToolHttpError, fetch_json

NBP_RATE_URL = "https://api.nbp.pl/api/exchangerates/rates/a/{code}/"
NBP_TABLE_A_URL = "https://api.nbp.pl/api/exchangerates/tables/a/"

# Common Polish / English aliases → ISO 4217.
_CURRENCY_ALIASES = {
    "pln": "PLN",
    "zł": "PLN",
    "zl": "PLN",
    "złoty": "PLN",
    "zloty": "PLN",
    "złotych": "PLN",
    "zlotych": "PLN",
    "złotego": "PLN",
    "zlotego": "PLN",
    "euro": "EUR",
    "eur": "EUR",
    "€": "EUR",
    "dolar": "USD",
    "dolara": "USD",
    "dolary": "USD",
    "dolarów": "USD",
    "dolarow": "USD",
    "usd": "USD",
    "$": "USD",
    "funt": "GBP",
    "funta": "GBP",
    "funty": "GBP",
    "funtów": "GBP",
    "funtow": "GBP",
    "gbp": "GBP",
    "£": "GBP",
    "frank": "CHF",
    "franka": "CHF",
    "franki": "CHF",
    "franków": "CHF",
    "frankow": "CHF",
    "chf": "CHF",
    "korona": "CZK",
    "korony": "CZK",
    "koron": "CZK",
    "koroną": "CZK",
    "czk": "CZK",
    "huf": "HUF",
    "forint": "HUF",
    "forinta": "HUF",
    "sek": "SEK",
    "nok": "NOK",
    "dkk": "DKK",
    "uah": "UAH",
    "hrywna": "UAH",
    "hrywny": "UAH",
    "cad": "CAD",
    "aud": "AUD",
    "jpy": "JPY",
    "jen": "JPY",
    "jena": "JPY",
    "cny": "CNY",
    "juan": "CNY",
    "juana": "CNY",
    "ron": "RON",
    "try": "TRY",
}


def normalize_currency_code(raw: str) -> str:
    text = (raw or "").strip().casefold()
    text = text.replace(".", "")
    if text in _CURRENCY_ALIASES:
        return _CURRENCY_ALIASES[text]
    upper = (raw or "").strip().upper()
    if re.fullmatch(r"[A-Z]{3}", upper):
        return upper
    raise ToolHttpError(
        "Nieznana waluta „{}”. Użyj kodu ISO (EUR, USD) albo nazwy (euro, dolar).".format(
            raw
        )
    )


def _fetch_table_a() -> list[dict[str, Any]]:
    cached = currency_cache.get("table:a")
    if cached is not None:
        return cached
    payload = fetch_json(NBP_TABLE_A_URL, params={"format": "json"})
    if not isinstance(payload, list) or not payload:
        raise ToolHttpError("NBP nie zwróciło tabeli kursów.")
    rates = payload[0].get("rates") if isinstance(payload[0], dict) else None
    if not isinstance(rates, list):
        raise ToolHttpError("Nieoczekiwany format tabeli NBP.")
    currency_cache.set("table:a", rates, CURRENCY_TTL_SECONDS)
    effective = payload[0].get("effectiveDate")
    if effective:
        currency_cache.set("table:a:date", effective, CURRENCY_TTL_SECONDS)
    return rates


def fetch_rate(code: str) -> dict[str, Any]:
    code = normalize_currency_code(code)
    if code == "PLN":
        return {
            "code": "PLN",
            "currency": "polski złoty",
            "mid": 1.0,
            "effective_date": currency_cache.get("table:a:date") or "",
            "table": "A",
        }
    cache_key = "rate:{}".format(code)
    cached = currency_cache.get(cache_key)
    if cached is not None:
        return cached
    try:
        payload = fetch_json(
            NBP_RATE_URL.format(code=code.lower()),
            params={"format": "json"},
        )
    except ToolHttpError:
        # Fall back to full table lookup (still free).
        rates = _fetch_table_a()
        match = next(
            (item for item in rates if str(item.get("code", "")).upper() == code),
            None,
        )
        if match is None:
            raise ToolHttpError(
                "NBP nie publikuje kursu dla {} w tabeli A.".format(code)
            )
        result = {
            "code": code,
            "currency": match.get("currency") or code,
            "mid": float(match["mid"]),
            "effective_date": currency_cache.get("table:a:date") or "",
            "table": "A",
        }
        currency_cache.set(cache_key, result, CURRENCY_TTL_SECONDS)
        return result

    if not isinstance(payload, dict):
        raise ToolHttpError("Nieoczekiwany format kursu NBP.")
    rates = payload.get("rates") or []
    if not rates:
        raise ToolHttpError("Brak kursu NBP dla {}.".format(code))
    mid = rates[0].get("mid")
    result = {
        "code": code,
        "currency": payload.get("currency") or code,
        "mid": float(mid),
        "effective_date": rates[0].get("effectiveDate") or "",
        "table": payload.get("table") or "A",
    }
    currency_cache.set(cache_key, result, CURRENCY_TTL_SECONDS)
    return result


def convert_amount(amount: float, code: str) -> dict[str, Any]:
    rate = fetch_rate(code)
    mid = float(rate["mid"])
    pln = float(amount) * mid
    return {
        "ok": True,
        "amount": float(amount),
        "code": rate["code"],
        "currency": rate.get("currency") or rate["code"],
        "mid": mid,
        "pln": round(pln, 4),
        "effective_date": rate.get("effective_date") or "",
        "table": rate.get("table") or "A",
        "source": "nbp",
    }


def build_currency_payload(code: str, amount: float | None = None) -> dict[str, Any]:
    if amount is None:
        rate = fetch_rate(code)
        return {
            "ok": True,
            "amount": 1.0,
            "code": rate["code"],
            "currency": rate.get("currency") or rate["code"],
            "mid": float(rate["mid"]),
            "pln": float(rate["mid"]),
            "effective_date": rate.get("effective_date") or "",
            "table": rate.get("table") or "A",
            "source": "nbp",
        }
    return convert_amount(float(amount), code)


def format_currency_reply(payload: dict[str, Any]) -> str:
    amount = payload.get("amount", 1)
    code = payload.get("code") or "?"
    mid = payload.get("mid")
    pln = payload.get("pln")
    date = payload.get("effective_date") or "?"
    name = payload.get("currency") or code
    if code == "PLN":
        return "{amount:g} PLN = {pln:g} PLN (waluta bazowa NBP).".format(
            amount=float(amount),
            pln=float(pln),
        )
    return (
        "{amount:g} {code} ({name}) = {pln:.4f} PLN "
        "(średni kurs NBP tabela {table}: {mid:.4f} PLN, data {date})."
    ).format(
        amount=float(amount),
        code=code,
        name=name,
        pln=float(pln),
        table=payload.get("table") or "A",
        mid=float(mid),
        date=date,
    )
