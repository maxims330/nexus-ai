# Testy na fizycznym urzadzeniu Android przez ADB

**Uwaga:** te testy NIE zostaly wykonane. Srodowisko, w ktorym pracowalem,
nie ma `adb`, `java`, `buildozera` ani dostepu do `/dev/bus/usb`, wiec nie
moglo zbudowac APK ani polaczyc sie z jakimkolwiek urzadzeniem. Ponizsze
kroki sa przygotowane dla Ciebie do wykonania na Twoim komputerze.

## 0. Sprawdz, co masz

```bash
adb devices -l
adb shell getprop ro.build.version.release   # wersja Androida
adb shell getprop ro.product.cpu.abi         # architektura (oczekiwane arm64-v8a)
adb shell cat /proc/meminfo | head -3        # dostepna pamiec
```

Jesli `adb devices` nic nie pokazuje: wlacz na telefonie Opcje programisty
i Debugowanie USB, potwierdz na ekranie telefonu.

## 1. Zabezpiecz mozliwosc powrotu

```bash
adb shell pm list packages | grep nexusai
adb pull /sdcard/Android/data/app.nexusai.mobile/files/ backup-nexus-$(date +%s)/
```

Punkt 1 uratuje Twoja historie rozmow, jesli cos pojdzie nie tak.
**Nie usuwaj danych uzytkownika** — instalacja z `-r` ich nie kasuje.

## 2. Instalacja wersji testowej

```bash
adb install -r bin/nexusai-*-debug.apk
```

## 3. Logcat od momentu startu

```bash
adb logcat -c
adb logcat > nexus-startup.log &
adb shell am start -n app.nexusai.mobile/org.kivy.android.PythonActivity
sleep 20
adb shell "ps -A | grep nexusai"
```

Co sprawdzac w `nexus-startup.log`:
- `ImportError` / `ModuleNotFoundError` → brakujacy modul w APK
- `NEXUS: startup task failed:` → krok startowy padl (sa 4: render_history,
  finish_splash, load_models, probe_backend)
- `Unhandled NEXUS runtime exception` → blad w watku glownym
- `Unhandled NEXUS worker-thread exception` → blad w watku roboczym

Logi aplikacji sa tez na urzadzeniu:
```bash
adb shell run-as app.nexusai.mobile cat files/nexus_runtime.log
adb shell run-as app.nexusai.mobile cat files/nexus-native-crash.log
```

## 4. Test czatu

1. Otworz Ustawienia (ikona zebatki), wpisz adres HTTPS backendu i token
   klienta (min. 32 znaki), zapisz.
2. Wyslij krotka wiadomosc. Oczekiwane: bąbelek uzytkownika, potem odpowiedz.
3. Sprawdz w logcat, czy nie ma `Brak polaczenia z backendem`.

## 5. Test uwierzytelniania i bledow sieci

- Wylacz Wi-Fi i dane: oczekiwany komunikat "Brak polaczenia z backendem."
- Wpisz bledny token: `/models` zwroci 401, status pokaze blad tokenu.
- Tryb samolotowy w trakcie wysylania: oczekiwany `ConnectionError`.

## 6. Trwalosc historii

```bash
adb shell am force-stop app.nexusai.mobile
adb shell am start -n app.nexusai.mobile/org.kivy.android.PythonActivity
```

Historia musi byc na miejscu. Jesli zniknela, sprawdz
`files/conversations.json` i pliki `.corrupt-*` (kwarantanna).

## 7. Ghost Hand

Wyslij wiadomosc z "mam blad" — powinien pojawic sie raport diagnostyczny
i `plan_id`. **Nic nie moze zostac wykonane bez wyslania
`potwierdz plan_id: <id>`** — to jest wlasciwe zachowanie, nie blad.

## 8. Zalaczniki

- Obraz: sprawdz, czy backend zwrocil odpowiedz (model musi miec vision).
- PDF/DOCX: tekst powinien trafic do kontekstu.
- Plik > 3 MB: oczekiwany komunikat "Za duzy plik".

## 9. Pamiec i stabilnosc

```bash
adb shell dumpsys meminfo app.nexusai.mobile | head -20
adb shell dumpsys gfxinfo app.nexusai.mobile
```

Wyslij 10 wiadomosci pod rzad i sprawdz, czy RAM nie rosnie monotonicznie.

## 10. Co przyslac do analizy

- `nexus-startup.log`
- `files/nexus_runtime.log`
- `files/nexus-native-crash.log` (jesli istnieje)
- dokladne kroki odtworzenia kazdego bledu

## Znane ograniczenia po stronie kodu

- `main.py` przy braku metody mixinu rzuca `NexusStartupError` **przed**
  uruchomieniem Kivy — to celowe, zamiast cichej awarii pozniej.
- Domyslny adres backendu musi byc HTTPS; `storage.is_valid_backend_url`
  odrzuca `http://` i adresy z portem innym niz 443.
- Multi-Brain jest zahardkodowany na `False` do czasu weryfikacji
  niezaleznych darmowych dostawcow.
