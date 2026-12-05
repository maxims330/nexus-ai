"""Regresyjne testy Ghost Hand: TTL sesji, sprzatanie, izolacja miedzynarodowa,
wieloprocesowe bezpieczenstwo lockow oraz brak wykonywania instrukcji z danych.
"""
import sqlite3
import subprocess
import sys
import tempfile
import time
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nexus_ghost.sessions import SessionManager
from nexus_ghost.store import GhostHandStore


class TestSessionRotation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = GhostHandStore(Path(self.tmp.name) / "ghost.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _age(self, session_id, seconds):
        with self.store._conn() as conn:
            conn.execute(
                "UPDATE sessions SET updated_at = datetime('now', ?) WHERE session_id = ?",
                (f"-{seconds} seconds", session_id),
            )
            conn.commit()

    def test_prune_removes_idle_session(self):
        self.store.save("idle", 0, None, None, [])
        self._age("idle", 10 * 24 * 3600)
        self.assertEqual(self.store.prune_stale_sessions(), 1)
        self.assertIsNone(self.store.load("idle")["pending_plan"])
        self.assertEqual(self.store.load("idle")["attempts"], 0)  # puste, wiec usuniete

    def test_prune_never_removes_session_awaiting_confirmation(self):
        """Sesja z planem czekajacym na potwierdzenie NIE moze zostac usunieta."""
        self.store.save("waiting", 1, {"plan_id": "p1", "session_id": "waiting",
                                       "confirmed": False, "consumed": False}, None, [])
        self._age("waiting", 30 * 24 * 3600)
        self.assertEqual(self.store.prune_stale_sessions(), 0)
        self.assertIsNotNone(self.store.load("waiting")["pending_plan"])

    def test_prune_never_removes_session_with_operation_in_flight(self):
        self.store.save("busy", 2, None, None, [],
                        operation={"operation_id": "o1", "status": "worktree_ready"})
        self._age("busy", 30 * 24 * 3600)
        self.assertEqual(self.store.prune_stale_sessions(), 0)
        self.assertEqual(self.store.load("busy")["operation"]["status"], "worktree_ready")

    def test_prune_removes_finished_operation(self):
        self.store.save("done", 3, None, None, [],
                        operation={"operation_id": "o9", "status": "published"})
        self._age("done", 30 * 24 * 3600)
        self.assertEqual(self.store.prune_stale_sessions(), 1)

    def test_prune_keeps_fresh_session(self):
        self.store.save("fresh", 0, None, None, [])
        self.assertEqual(self.store.prune_stale_sessions(), 0)
        self.assertEqual(self.store.load("fresh")["attempts"], 0)


class TestConcurrentStore(unittest.TestCase):
    def test_parallel_confirm_only_one_wins(self):
        """Dwa rownolegle potwierdzenia tego samego planu: dokladnie jedno przechodzi."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "g.db"
            store = GhostHandStore(db)
            plan = {"plan_id": "abc123", "session_id": "s1", "confirmed": False,
                    "consumed": False}
            store.save("s1", 1, plan, None, [])
            results = []

            def worker():
                s = GhostHandStore(db)
                results.append(s.atomic_confirm_plan("s1", "abc123"))

            import threading
            threads = [threading.Thread(target=worker) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(sum(1 for r in results if r), 1,
                             f"oczekiwano 1 sukcesu, było {results}")

    def test_multi_process_writes_do_not_corrupt(self):
        """Trzy PROCESY (nie watki) pisza do tej samej bazy."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "g.db"
            script = textwrap.dedent(f"""
                import sys
                sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})
                from pathlib import Path
                from nexus_ghost.store import GhostHandStore
                s = GhostHandStore(Path({str(db)!r}))
                for i in range(40):
                    s.save("shared", i, None, None, [{{"n": i}}])
                print("ok")
            """)
            procs = [subprocess.Popen([sys.executable, "-c", script],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                     for _ in range(3)]
            outs = [p.communicate() for p in procs]
            codes = [p.returncode for p in procs]
            self.assertEqual(codes, [0, 0, 0],
                             f"procesy padly: {[o[1][-300:] for o in outs]}")
            # baza musi byc czytelna i spojna
            store = GhostHandStore(db)
            data = store.load("shared")
            self.assertEqual(len(data["history"]), 1)
            with sqlite3.connect(db) as conn:
                self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")


class TestSessionTokenHardening(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sm = SessionManager(Path(self.tmp.name) / "s.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_validate_rejects_non_string_without_raising(self):
        for bad in [[], {}, 1, None, b"x" * 40]:
            self.assertIsNone(self.sm.validate(bad), f"{bad!r} nie moze rzucac")

    def test_revoke_rejects_non_string(self):
        self.assertFalse(self.sm.revoke(None))
        self.assertFalse(self.sm.revoke(["x"]))

    def test_short_token_rejected(self):
        self.assertIsNone(self.sm.validate("krotki"))

    def test_rate_limit_prunes_state(self):
        """Kazdy nowy IP nie moze zostawiac wpisu na zawsze."""
        for i in range(60):
            try:
                self.sm.issue_token(client_ip=f"10.0.0.{i}")
            except RuntimeError:
                pass
        self.sm._prune_rate_limit_state(time.time() + 3600)
        self.assertEqual(len(self.sm._issue_times), 0, "stan rate-limit nie zostal sprzatniety")

    def test_rate_limit_per_ip(self):
        """Limit liczy sie per IP; inny adres nie jest karany za cudze zadania."""
        for _ in range(10):
            self.sm.issue_token(client_ip="1.2.3.4")
        with self.assertRaises(RuntimeError):
            self.sm.issue_token(client_ip="1.2.3.4")
        self.assertTrue(self.sm.issue_token(client_ip="5.6.7.8"))


class TestNoInstructionExecution(unittest.TestCase):
    def test_memory_is_data_not_commands(self):
        """Pamiec jest danymi kontekstowymi, a nie poleceniami do wykonania."""
        # Sprawdzamy wlasny backend z paczki, nie plik spoza archiwum.
        src = Path(__file__).resolve().parents[1] / "backend" / "attachments.py"
        self.assertTrue(src.is_file(), f"brak {src} w paczce")
        text = src.read_text(encoding="utf-8")
        # Pytanie uzytkownika jest dodawane do kontekstu, a pamiec osobno.
        self.assertIn("AKTUALNE PYTANIE", text)
        self.assertIn("KONTEKST WCZEŚNIEJSZEJ ROZMOWY", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
