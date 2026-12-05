"""Testy: brak wycieku polaczen SQLite w sessions.py i store.py."""
import resource
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nexus_ghost.sessions import SessionManager
from nexus_ghost.store import GhostHandStore


def open_fds():
    for d in ("/proc/self/fd",):
        try:
            return len(list(Path(d).iterdir()))
        except OSError:
            pass
    return -1


class TestNoFdLeak(unittest.TestCase):
    def test_session_manager_many_operations(self):
        """200 kolejnych operacji nie moze zwiekszac liczby otwartych FD."""
        with tempfile.TemporaryDirectory() as tmp:
            sm = SessionManager(Path(tmp) / "s.db")
            token = sm.issue_token(client_ip="1.2.3.4")
            base = open_fds()
            # validate() nie podlega limitowi; issue_token ma limit 10/min,
            # wiec kazde wywolanie dostaje wlasny IP.
            for i in range(200):
                sm.validate(token)
                try:
                    sm.issue_token(client_ip="10.0.{}.{}".format(i // 250, i % 250))
                except RuntimeError:
                    pass
            after = open_fds()
            if base < 0:
                self.skipTest("brak /proc/self/fd — nie da sie policzyc FD")
            self.assertLess(after - base, 15,
                            f"wyciek FD: przed={base} po={after}")

    def test_store_many_operations(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = GhostHandStore(Path(tmp) / "g.db")
            st.save("s", 0, None, None, [])
            base = open_fds()
            for i in range(200):
                st.load("s")
                st.save("s", i, None, None, [{"n": i}])
            after = open_fds()
            if base < 0:
                self.skipTest("brak /proc/self/fd")
            self.assertLess(after - base, 15, f"wyciek FD: przed={base} po={after}")

    def test_connection_closed_even_on_exception(self):
        """Blad w trakcie operacji NIE moze zostawic otwartego polaczenia."""
        with tempfile.TemporaryDirectory() as tmp:
            sm = SessionManager(Path(tmp) / "s.db")
            base = open_fds()
            for _ in range(50):
                try:
                    sm.validate([1, 2, 3])       # nie-string -> odrzucone
                    sm.revoke({"a": 1})
                    sm.validate("x" * 40)
                except Exception as exc:
                    self.fail(f"operacja rzucila: {exc}")
            after = open_fds()
            if base < 0:
                self.skipTest("brak /proc/self/fd")
            self.assertLess(after - base, 10, f"wyciek przy wyjatkach: {base} -> {after}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
