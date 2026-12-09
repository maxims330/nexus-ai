"""Polish public holidays (incl. Easter-based) and a small nameday table."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

# Compact sample of popular Polish namedays (month-day → names).
_NAMEDAYS: dict[tuple[int, int], tuple[str, ...]] = {
    (1, 1): ("Mieczysław", "Maria"),
    (1, 6): ("Kacper", "Melchior", "Baltazar"),
    (2, 14): ("Walenty", "Metody"),
    (3, 8): ("Beata", "Jan"),
    (3, 19): ("Józef", "Bogdan"),
    (4, 1): ("Grażyna", "Irena"),
    (5, 3): ("Maria", "Aleksander"),
    (5, 18): ("Eryk", "Aleksandra"),
    (6, 1): ("Jakub", "Konrad"),
    (6, 24): ("Jan", "Danuta"),
    (7, 15): ("Henryk", "Włodzimierz"),
    (8, 15): ("Maria", "Napoleon"),
    (9, 1): ("Bronisław", "Idzi"),
    (9, 29): ("Michał", "Gabriel", "Rafał"),
    (10, 4): ("Franciszek", "Rozalia"),
    (10, 16): ("Ambroży", "Gall"),
    (11, 1): ("Andrzej", "Seweryn"),
    (11, 11): ("Marcin", "Bartłomiej"),
    (11, 30): ("Andrzej", "Konstanty"),
    (12, 6): ("Mikołaj", "Emilian"),
    (12, 24): ("Adam", "Ewa"),
    (12, 25): ("Anastazja", "Eugeniusz"),
    (12, 26): ("Szczepan", "Dionizy"),
}


def easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm (Catholic Easter)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month = (h + el - 7 * m + 114) // 31
    day = ((h + el - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def polish_holidays(year: int) -> list[dict[str, Any]]:
    if year < 1900 or year > 2100:
        raise ValueError("Rok poza zakresem 1900–2100.")
    easter = easter_sunday(year)
    items = [
        (date(year, 1, 1), "Nowy Rok"),
        (date(year, 1, 6), "Święto Trzech Króli"),
        (easter, "Wielkanoc"),
        (easter + timedelta(days=1), "Poniedziałek Wielkanocny"),
        (date(year, 5, 1), "Święto Pracy"),
        (date(year, 5, 3), "Święto Konstytucji 3 Maja"),
        (easter + timedelta(days=49), "Zielone Świątki"),
        (easter + timedelta(days=60), "Boże Ciało"),
        (date(year, 8, 15), "Wniebowzięcie Najświętszej Maryi Panny"),
        (date(year, 11, 1), "Wszystkich Świętych"),
        (date(year, 11, 11), "Narodowe Święto Niepodległości"),
        (date(year, 12, 25), "Boże Narodzenie (pierwszy dzień)"),
        (date(year, 12, 26), "Boże Narodzenie (drugi dzień)"),
    ]
    # Wigilia became a statutory day off from 2025-02-01.
    if year >= 2025:
        items.append((date(year, 12, 24), "Wigilia Bożego Narodzenia"))
    return [
        {
            "date": day.isoformat(),
            "name": name,
            "weekday": (
                "poniedziałek",
                "wtorek",
                "środa",
                "czwartek",
                "piątek",
                "sobota",
                "niedziela",
            )[day.weekday()],
        }
        for day, name in sorted(items, key=lambda pair: pair[0])
    ]


def namedays_for(day: date) -> list[str]:
    return list(_NAMEDAYS.get((day.month, day.day), ()))


def build_holidays_payload(year: int | None = None) -> dict[str, Any]:
    today = date.today()
    year = int(year) if year is not None else today.year
    holidays = polish_holidays(year)
    return {
        "ok": True,
        "year": year,
        "holidays": holidays,
        "namedays_today": {
            "date": today.isoformat(),
            "names": namedays_for(today),
        },
        "namedays_sample_note": (
            "Bundled nameday table is a small sample for common dates — not a full calendar."
        ),
        "source": "computed+bundled",
    }


def format_namedays_reply(payload: dict[str, Any]) -> str:
    """Short reply for „imieniny” — names only, no full holiday dump."""
    namedays = payload.get("namedays_today") or {}
    names = namedays.get("names") or []
    day = namedays.get("date") or date.today().isoformat()
    if names:
        return "Imieniny dziś ({}): {}.\n(Kalendarz lokalny — skrócona próbka.)".format(
            day, ", ".join(names)
        )
    return (
        "Imieniny dziś ({}): brak w lokalnej tabeli próbek "
        "(kalendarz skrócony — nie obejmuje wszystkich dat)."
    ).format(day)


def format_holidays_reply(payload: dict[str, Any]) -> str:
    year = payload.get("year")
    lines = ["Polskie dni wolne od pracy w {}:".format(year)]
    for item in payload.get("holidays") or []:
        lines.append(
            "• {} ({}) — {}".format(
                item.get("date"),
                item.get("weekday"),
                item.get("name"),
            )
        )
    namedays = (payload.get("namedays_today") or {}).get("names") or []
    if namedays:
        lines.append(
            "Imieniny dziś ({}): {}.".format(
                (payload.get("namedays_today") or {}).get("date"),
                ", ".join(namedays),
            )
        )
    else:
        lines.append(
            "Imieniny dziś: brak w małej lokalnej tabeli próbek (kalendarz skrócony)."
        )
    return "\n".join(lines)
