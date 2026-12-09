"""Shared HTTP helper for free public APIs (5 s timeout, Polish errors)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_TIMEOUT_SECONDS = 5.0
USER_AGENT = "NEXUS-AI/0.4.3 (+https://github.com/maxims330/nexus-ai)"


class ToolHttpError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def fetch_json(
    url: str,
    *,
    params: dict[str, Any] | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    headers: dict[str, str] | None = None,
) -> Any:
    if params:
        query = urllib.parse.urlencode(
            {key: value for key, value in params.items() if value is not None}
        )
        url = "{}{}{}".format(url, "&" if "?" in url else "?", query)
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    request = urllib.request.Request(url, headers=request_headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise ToolHttpError(
            "Serwis zewnętrzny zwrócił błąd HTTP {}.".format(exc.code)
        ) from exc
    except urllib.error.URLError as exc:
        raise ToolHttpError(
            "Nie udało się połączyć z serwisem zewnętrznym (timeout lub sieć)."
        ) from exc
    except TimeoutError as exc:
        raise ToolHttpError(
            "Przekroczono limit czasu (5 s) przy pobieraniu danych."
        ) from exc
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ToolHttpError("Odpowiedź serwisu nie jest poprawnym UTF-8.") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ToolHttpError("Odpowiedź serwisu nie jest poprawnym JSON.") from exc
