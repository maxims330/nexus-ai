import unittest

from nexus_ui.ghost_intents import is_feature_request, is_repair_request, needs_ghost_hand


class GhostIntentTests(unittest.TestCase):
    def test_repair_with_assistant_prefix_is_detected(self):
        self.assertTrue(is_repair_request("NEXUS, napraw błąd w czacie"))
        self.assertTrue(needs_ghost_hand("NEXUS, napraw błąd w czacie"))

    def test_feature_requests_are_detected(self):
        self.assertTrue(is_feature_request("NEXUS, dodaj funkcję eksportu rozmów"))
        self.assertTrue(is_feature_request("Zaimplementuj moduł automatycznej naprawy"))
        self.assertTrue(needs_ghost_hand("NEXUS, dodaj funkcję eksportu rozmów"))

    def test_normal_chat_is_not_routed(self):
        self.assertFalse(needs_ghost_hand("Cześć, jak się masz?"))
        self.assertFalse(needs_ghost_hand("Dodaj mleko do listy zakupów"))
        self.assertFalse(needs_ghost_hand("Czy możesz potwierdzić, że to działa?"))

    def test_only_exact_plan_confirmation_is_routed(self):
        self.assertTrue(needs_ghost_hand("potwierdź plan_id: 9188d18d65b1"))
        self.assertFalse(needs_ghost_hand("potwierdź, że to działa"))


if __name__ == "__main__":
    unittest.main()
