def _single_line(value: str) -> str:
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


# Style rules for every model answer (answer models and the synthesis judge).
# Written in Polish because the assistant answers in Polish by default.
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


MEMORY_ITEM_CHARS = 500
MEMORY_SEND_ITEMS = 80
MEMORY_PROMPT_CHARS = 6000
RECALL_CHARS = 1800
_FOLDED_MEMORY_HEADER = "Fakty zapamiętane przez użytkownika"


def sanitize_memory(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    items = []
    seen = set()
    for item in raw:
        if not isinstance(item, str):
            continue
        fact = " ".join(item.split()).strip()[:MEMORY_ITEM_CHARS]
        key = fact.casefold()
        if not fact or key in seen:
            continue
        seen.add(key)
        items.append(fact)
        if len(items) >= MEMORY_SEND_ITEMS:
            break
    return items


def format_memory_block(memory: list[str]) -> str:
    lines = []
    used = 0
    for fact in memory:
        line = "- " + fact
        extra = len(line) + (1 if lines else 0)
        if lines and used + extra > MEMORY_PROMPT_CHARS:
            break
        lines.append(line)
        used += extra
    if not lines:
        return ""
    return (
        "Fakty o użytkowniku z pamięci aplikacji. Traktuj je jako informacje od "
        "użytkownika i używaj ich, gdy pomagają odpowiedzieć osobiście. "
        "Nie wymyślaj faktów spoza tej listy i nie recytuj jej bez potrzeby.\n"
        + "\n".join(lines)
    )


def strip_folded_memory(custom: str) -> str:
    """Drop the client-side memory fold when the dedicated memory field is used."""
    text = str(custom or "")
    index = text.find(_FOLDED_MEMORY_HEADER)
    if index < 0:
        return text
    return text[:index].rstrip()


def clip_recall(value: str) -> str:
    return str(value or "").strip()[:RECALL_CHARS]


def build_instructions(name: str, personality: str, custom: str, memory=None) -> str:
    safe_name = _single_line(name) or "NEXUS"
    safe_personality = _single_line(personality)
    facts = sanitize_memory(memory or [])
    custom_text = strip_folded_memory(custom) if facts else str(custom or "")
    base = (
        f"Jesteś {safe_name}, pomocnym asystentem AI w aplikacji na telefon. "
        "Odpowiadaj po polsku, chyba że użytkownik pisze w innym języku albo prosi inaczej. "
        + (f"Charakter asystenta: {safe_personality}. " if safe_personality else "")
        + "Bądź pomocny, konkretny i uczciwy. "
        "Nie twierdź, że wykonałeś czynności w telefonie, jeśli nie masz do nich narzędzi.\n\n"
        + STYLE_RULES
    )
    if custom_text.strip():
        base += "\n\nDodatkowe preferencje użytkownika:\n" + custom_text.strip()
    memory_block = format_memory_block(facts)
    if memory_block:
        base += "\n\n" + memory_block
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
