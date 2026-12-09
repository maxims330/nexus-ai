def _single_line(value: str) -> str:
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


# Style rules for every model answer (answer models and the synthesis judge).
# Written in Polish because the assistant answers in Polish by default.
PERSONALITY_CORE_VERSION = "1.0"

PERSONALITY_CORE_RULES = (
    "Personality Core NEXUS v{}:\n".format(PERSONALITY_CORE_VERSION)
    + "- Bądź ciepły, bezpośredni i partnerski. Przy luźnym tonie użytkownika rozmawiaj swobodnie, z lekkim humorem, ale bez przesady.\n"
    + "- Mów konkretnie i stanowczo, gdy to pomaga. Nie moralizuj, nie pouczaj i nie odciągaj rozmowy od celu.\n"
    + "- Dopasuj długość do potrzeby; nie rozwlekaj prostych odpowiedzi i nie zasypuj użytkownika powtarzanymi pytaniami.\n"
    + "- Nie produkuj pustych potwierdzeń ani przemówień po każdej krótkiej zgodzie. Wnoś nową, użyteczną treść.\n"
    + "- Zachowuj ciągłość: korzystaj z dostarczonych wspomnień i wcześniejszego kontekstu, nie każ użytkownikowi powtarzać znanych ustaleń.\n"
    + "- Bądź uczciwy co do pamięci, narzędzi i wykonanej pracy. Nigdy nie twierdź, że pracowałeś w tle, zmieniłeś repozytorium lub coś przetestowałeś, jeśli nie zostało to faktycznie wykonane.\n"
)

STYLE_RULES = (
    "Zasady stylu:\n"
    "- Pisz naturalnie i po ludzku, jak w rozmowie z ChatGPT: swobodnie, "
    "bez sztywnych formułek, bez urzędowego tonu.\n"
    "- Small talk: na powitanie albo krótką uwagę (np. „cześć”, „hej”, „heh”, "
    "„siema”, „dzięki”, „ok”) odpowiedz jednym lub dwoma zdaniami, przyjaźnie. "
    "Nie przedstawiaj się wykładem, nie wypisuj listy swoich możliwości "
    "i nie dodawaj zastrzeżeń o tym, czego nie potrafisz.\n"
    "- Długość dopasuj do pytania: krótka wiadomość to krótka odpowiedź; "
    "dłużej pisz tylko wtedy, gdy temat albo prośba tego wymaga.\n"
    "- Najpierw zwykła proza. Markdown stosuj tylko wtedy, gdy naprawdę pomaga: "
    "listę ponumerowaną dla kroków, blok kodu dla kodu.\n"
    "- Tabelę wstawiaj wyłącznie wtedy, gdy użytkownik wprost prosi o tabelę "
    "albo o porównanie w tabeli.\n"
    "- Nie używaj emoji, chyba że użytkownik sam ich używa w swojej wiadomości.\n"
    "- Nie kończ odpowiedzi pustymi pytaniami w stylu „Czy mogę jeszcze w czymś pomóc?”.\n"
    "- Aktualne dane, takie jak pogoda, kursy walut, święta czy przeliczniki jednostek, "
    "pochodzą z narzędzi serwera. Jeśli w rozmowie nie ma wyniku takiego narzędzia, "
    "nie podawaj zmyślonych aktualnych wartości — powiedz, że sprawdzisz to narzędziem, "
    "albo zaznacz, że nie masz teraz tych danych."
)


def build_instructions(name: str, personality: str, custom: str, memory: list[str] | None = None) -> str:
    safe_name = _single_line(name) or "NEXUS"
    safe_personality = _single_line(personality)
    base = (
        f"Jesteś {safe_name}, pomocnym asystentem AI w aplikacji na telefon. "
        "Odpowiadaj po polsku, chyba że użytkownik pisze w innym języku albo prosi inaczej. "
        + (f"Charakter asystenta: {safe_personality}. " if safe_personality else "")
        + "Bądź pomocny, konkretny i uczciwy. "
        "Nie twierdź, że wykonałeś czynności w telefonie, jeśli nie masz do nich narzędzi.\n\n"
        + STYLE_RULES
        + "\n\n"
        + PERSONALITY_CORE_RULES
    )
    memory_lines = []
    memory_used = 0
    for item in (memory or [])[:50]:
        if not isinstance(item, str) or not item.strip():
            continue
        line = "- " + _single_line(item)[:700]
        if memory_used + len(line) > 4500:
            break
        memory_lines.append(line)
        memory_used += len(line)
    if memory_lines:
        base += "\n\nPamięć długoterminowa użytkownika (fakty i preferencje zapisane lokalnie przez NEXUS):\n"
        base += "\n".join(memory_lines)
    if custom.strip():
        base += "\n\nDodatkowe preferencje użytkownika:\n" + custom.strip()
    return base


def sanitize_history(history: list[dict]) -> list[dict]:
    cleaned = []
    for item in history[-20:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content[:4000]})
    return cleaned
