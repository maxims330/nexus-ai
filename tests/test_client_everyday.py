"""Client-side everyday features: notes/todos, alarm/timer parsing, commands."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHONE = ROOT / "phone"
if str(PHONE) not in sys.path:
    sys.path.insert(0, str(PHONE))

from android_intents import (
    has_unsupported_alarm_date,
    parse_alarm_message,
    parse_timer_message,
    set_alarm,
    set_timer,
)
from client_commands import try_client_command
from notes_store import NotesStore


class NotesStoreTests(unittest.TestCase):
    def test_notes_and_todos_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = NotesStore(Path(tmp) / "notes.json")
            store.add_note("kup mleko")
            store.add_todo("zadzwoń")
            again = NotesStore(Path(tmp) / "notes.json")
            self.assertEqual(len(again.data["notes"]), 1)
            self.assertEqual(again.data["notes"][0]["text"], "kup mleko")
            self.assertEqual(again.data["todos"][0]["text"], "zadzwoń")
            text = again.format_list()
            self.assertIn("kup mleko", text)
            self.assertIn("zadzwoń", text)


class AndroidIntentParseTests(unittest.TestCase):
    def test_parse_alarm_and_timer(self):
        alarm = parse_alarm_message("przypomnij mi o 18:00 o lekarzu")
        self.assertEqual(alarm[:2], (18, 0))
        self.assertIn("lekarzu", alarm[2])
        timer = parse_timer_message("minutnik 10 minut")
        self.assertEqual(timer[0], 600)

    def test_narrative_alarm_mentions_do_not_open_alarm_clock(self):
        for phrase in (
            "opowiedz o alarmie o 5",
            "jaki error przy ustawianiu alarmu o 9?",
            "nie działa budzik o 7:00",
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(parse_alarm_message(phrase))

    def test_date_qualified_alarms_are_rejected_instead_of_set_for_nearest_time(self):
        for phrase in (
            "przypomnij mi jutro o 8",
            "ustaw alarm pojutrze o 7:30",
            "budzik w poniedziałek o 6:45",
            "przypomnienie 12.12.2026 o 9:00",
        ):
            with self.subTest(phrase=phrase):
                self.assertTrue(has_unsupported_alarm_date(phrase))
                self.assertIsNone(parse_alarm_message(phrase))

    def test_relative_reminders_become_timers_not_clock_alarms(self):
        cases = (
            ("przypomnij mi za 10 minut", 600),
            ("przypomnij mi za 2 godziny", 7200),
            ("alarm za 15 minut", 900),
            ("przypomnij za 5 min", 300),
            ("przypomnij mi za godzinę", 3600),
        )
        for phrase, seconds in cases:
            with self.subTest(phrase=phrase):
                self.assertIsNone(parse_alarm_message(phrase))
                timer = parse_timer_message(phrase)
                self.assertIsNotNone(timer)
                self.assertEqual(timer[0], seconds)

    def test_desktop_fallback_messages(self):
        alarm = set_alarm(7, 30, "wstań")
        self.assertTrue(alarm.ok)
        self.assertEqual(alarm.platform, "desktop")
        self.assertIn("07:30", alarm.message)
        timer = set_timer(120, "herbata")
        self.assertTrue(timer.ok)
        self.assertEqual(timer.platform, "desktop")
        self.assertIn("2 min", timer.message)
        short = set_timer(30, "krótki")
        self.assertIn("30 s", short.message)
        self.assertNotIn("1 min", short.message)


class ClientCommandTests(unittest.TestCase):
    def test_note_todo_list_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = NotesStore(Path(tmp) / "notes.json")
            note = try_client_command("zanotuj kup chleb", store)
            self.assertEqual(note["local_kind"], "note")
            todo = try_client_command("dodaj do listy umyj auto", store)
            self.assertEqual(todo["local_kind"], "todo")
            listing = try_client_command("pokaż listę", store)
            self.assertIn("kup chleb", listing["answer"])
            self.assertIn("umyj auto", listing["answer"])

    def test_date_qualified_alarm_command_explains_that_no_alarm_was_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = NotesStore(Path(tmp) / "notes.json")
            result = try_client_command("przypomnij mi jutro o 8", store)
            self.assertEqual(result["local_kind"], "alarm_date_unsupported")
            self.assertIn("Nie ustawiłem alarmu", result["answer"])
            self.assertIn("wyboru dnia", result["answer"])

    def test_reminder_and_timer_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = NotesStore(Path(tmp) / "notes.json")
            alarm = try_client_command("przypomnij mi o 9:15 o spotkaniu", store)
            self.assertEqual(alarm["local_kind"], "alarm")
            self.assertIn("09:15", alarm["answer"])
            timer = try_client_command("minutnik 5 minut", store)
            self.assertEqual(timer["local_kind"], "timer")

    def test_relative_reminder_command_uses_timer_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = NotesStore(Path(tmp) / "notes.json")
            result = try_client_command("przypomnij mi za 10 minut", store)
            self.assertEqual(result["local_kind"], "timer")
            self.assertNotIn("10:00", result["answer"])
            self.assertIn("10 min", result["answer"])


class PhoneSourceEverydayGuards(unittest.TestCase):
    def test_main_wires_everyday_features(self):
        text = (PHONE / "main.py").read_text(encoding="utf-8")
        self.assertIn('__version__ = "0.4.3"', text)
        self.assertIn("try_client_command", text)
        self.assertIn("NotesStore", text)
        self.assertIn("QUICK_CHIPS", text)
        self.assertIn("open_notes", text)
        self.assertIn("_share_text", text)
        self.assertIn("_add_answer_actions", text)
        self.assertIn("/capabilities", text)
        self.assertTrue((PHONE / "notes_store.py").is_file())
        self.assertTrue((PHONE / "android_intents.py").is_file())
        self.assertTrue((PHONE / "client_commands.py").is_file())


if __name__ == "__main__":
    unittest.main()
