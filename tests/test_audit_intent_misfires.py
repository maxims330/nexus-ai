"""Audit 2026-12-09: everyday intents must not hijack normal questions."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import backend.tools.intent_router as router
from phone.client_commands import try_client_command
from phone.notes_store import NotesStore


class IntentRouterMisfireTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        patches = []
        for name in ("_weather", "_currency", "_holidays", "_convert"):
            kind = name.strip("_")
            patches.append(mock.patch.object(
                router, name,
                side_effect=lambda *a, k=kind: self.calls.append((k, a)) or {"tool": k},
            ))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def routed(self, text):
        self.calls.clear()
        router.try_tool_answer(text)
        return self.calls[0][0] if self.calls else None

    def test_normal_questions_reach_the_models(self):
        for text in (
            "Prognoza na rok 2027 dla gospodarki Polski",
            "pogoda w Krakowie jutro i co założyć?",
            "kurs angielskiego?",
            "kurs gotowania",
            "ile to 100 lat?",
            "5 kot?",
            "ile to 3 km",
        ):
            self.assertIsNone(self.routed(text), text)

    def test_everyday_intents_still_route(self):
        cases = {
            "pogoda w Krakowie": "weather",
            "jaka jest pogoda we Wrocławiu?": "weather",
            "Prognoza pogody dla Gdańska": "weather",
            "prognoza dla Zielonej Góry": "weather",
            "pogoda": "weather",
            "ile to 100 euro": "currency",
            "kurs USD": "currency",
            "kurs THB": "currency",
            "kurs dolara": "currency",
            "jaki jest kurs funta?": "currency",
            "100 zł": "currency",
            "20 eur": "currency",
            "święta 2027": "holidays",
            "przelicz 5 km na mile": "convert",
        }
        for text, expected in cases.items():
            self.assertEqual(self.routed(text), expected, text)


class ClientCommandMisfireTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = NotesStore(Path(tmp.name) / "notes.json")

    def kind(self, text):
        reply = try_client_command(text, self.store)
        return reply and reply["local_kind"]

    def test_questions_starting_with_nouns_are_not_saved(self):
        for text in (
            "Zadanie z matematyki: rozwiąż 2x+3=7, jak to zrobić?",
            "zadaniem jest napisać esej",
            "Notatka służbowa – jak ją napisać?",
            "notatkach mam bałagan",
            "Todos los días",
            "zanotowałem coś wczoraj",
        ):
            self.assertIsNone(self.kind(text), text)
        self.assertEqual(self.store.data, {"notes": [], "todos": []})

    def test_explicit_commands_still_work(self):
        self.assertEqual(self.kind("zanotuj kupić chleb"), "note")
        self.assertEqual(self.kind("notatka: hasło do wifi w szufladzie"), "note")
        self.assertEqual(self.kind("zapisz notatkę: spotkanie 10:00"), "note")
        self.assertEqual(self.kind("dodaj do listy jajka"), "todo")
        self.assertEqual(self.kind("todo: kupić mleko"), "todo")
        self.assertEqual(self.kind("zadanie - oddać książkę"), "todo")
        self.assertEqual(self.store.data["notes"][0]["text"], "spotkanie 10:00")


class NotesStoreFailedWriteTests(unittest.TestCase):
    def test_failed_save_does_not_leave_phantom_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = NotesStore(Path(tmp) / "notes.json")
            with mock.patch.object(store, "save", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    store.add_note("x")
                with self.assertRaises(OSError):
                    store.add_todo("y")
            self.assertEqual(store.data, {"notes": [], "todos": []})


if __name__ == "__main__":
    unittest.main()
