# NEXUS AI — Feature status (0.5.0)

Branch: `fix/nexus-complete-overhaul`

Legend: **A** tested unit/CI · **B** implemented partial / needs external config · **C** not implemented

| Funkcja | Status | Uwaga |
|---------|--------|-------|
| Multi-conversation store | A | conversations.py |
| Multi-chat UI (lista, nowy czat, pin, delete, search) | B | UI + store podpiete; brak testu na urzadzeniu |
| Pelnoekranowe ustawienia | B | SettingsScreen |
| Hub status | B | lokalny status, bez atrap integracji |
| Copy / retry odpowiedzi | B | Clipboard + ponowienie |
| Plus / zalaczniki | B | etykiety lokalne; backend /chat to tekst |
| Motywy x5 | A | |
| Thinking mode (fast/standard/deep) | B | mapowane na response_length + pole w payload |
| Multi-Brain flag | B | flaga w settings/payload; wymaga CORE |
| Dynamiczna lista modeli | B | UI gotowe; produkcja `/models` = 404 |
| Image gen / Code Lab / GitHub / Agent / Voice / Offline | C | wymagaja API/OAuth/sandbox |
| Zrzuty z emulatora | C | brak emulatora w srodowisku |
| APK 0.5.0 | B | po zielonym Actions |

Honest note: attachments are local labels until a file-upload endpoint exists.
