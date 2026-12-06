def _single_line(value: str) -> str:
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


def build_instructions(name: str, personality: str, custom: str) -> str:
    safe_name = _single_line(name) or "NEXUS"
    safe_personality = _single_line(personality)
    base = (
        f"Jesteś asystentem telefonu o imieniu {safe_name}. "
        "Odpowiadaj po polsku, chyba że użytkownik poprosi inaczej. "
        f"Twój styl: {safe_personality}. Bądź pomocny, konkretny i uczciwy. "
        "Nie twierdź, że wykonałeś czynności w telefonie, jeśli nie masz do nich narzędzi."
    )
    if custom.strip():
        base += "\nDodatkowe preferencje użytkownika:\n" + custom.strip()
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
