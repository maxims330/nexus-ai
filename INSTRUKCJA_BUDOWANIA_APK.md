# Instrukcja budowania APK

**Nie buduj APK, dopoki CI nie przejdzie.** Sam udany build nie oznacza,
ze aplikacja dziala.

## Warunek wstepny — komplet modulow

`buildozer.spec` ma `source.exclude_dirs` bez `nexus_ui`, wiec katalog
klienta trafia do APK. Przed buildem sprawdz:

```bash
for f in main.py nexus_ui/app.py nexus_ui/app_base.py nexus_ui/runtime_fixes.py \
         nexus_ui/kv_layout.py nexus_ui/widgets.py nexus_ui/storage.py \
         assets/nexus_icon.png; do
  [ -f "$f" ] || echo "BRAK: $f"
done
```

Test `tests/test_apk_completeness.py` robi to automatycznie i **failuje**,
gdy czegos brakuje. Nie omijaj go.

## Wymagane zasoby

`buildozer.spec` wymaga dwoch plikow, ktorych **nie ma w tej paczce**:
- `assets/nexus_icon.png`
- `assets/nexus_background.png` (presplash)

Bez nich build zakonczy sie bledem. Archiwum `nexus_ai_phone_build.zip`
**nie zawiera katalogu `assets/`** — sprawdzone. Trzeba je dostarczyc.

## Toolchain

| Element | Wersja | Uwaga |
|---|---|---|
| Python | 3.11 | workflow CI uzywa 3.11 |
| Kivy | 2.3.2 | w `buildozer.spec` |
| Buildozer | 1.6.0 | |
| Java | 17 | temurin, wymagane przez p4a |
| Android API | 35 (min 24) | |
| ABI | arm64-v8a | |
| p4a | branch `develop` | |

## Build lokalny

```bash
pip install buildozer==1.6.0 Cython==0.29.34
buildozer android debug
```

## Build w GitHub Actions

Workflow `build-apk.yml` w repo. **Musi byc poprawiony** — obecnie buduje
z ZIP-a i kopiuje katalog, w ktorym lezy `main.py`. Skoro ZIP nie ma
`nexus_ui/`, a `cp -an` nie dociaga brakujacych plikow, APK wychodzi
niekompletny. Docelowo build ma isc z repo, a krok weryfikacyjny
(patrz `tests/test_apk_completeness.py`) ma wywalac build przy braku modulu.

## Adres backendu

Domyslny adres **nie moze** byc `http://10.0.2.2:8000` — to host emulatora
i na fizycznym telefonie nie zadziala. `nexus_ui/storage.py` wymaga HTTPS
przez `is_valid_backend_url()`. Ustaw w Ustawieniach aplikacji po instalacji.
