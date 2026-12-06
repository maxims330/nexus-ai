import unittest

from ghost_intents import (
    classify_ghost_intent,
    is_capability_question,
    is_feature_request,
    is_repair_request,
    needs_ghost_hand,
)


class GhostIntentTests(unittest.TestCase):
    def test_capability_questions_are_informational_not_executable(self):
        questions = (
            "Czy masz wbudowaną funkcję auto-naprawy?",
            "Czy potrafisz samodzielnie poprawiać błędy w swoim kodzie?",
            "Co potrafi Ghost Hand?",
            "Jak działa Ghost Hand?",
            "Czy NEXUS ma automatyczną naprawę?",
        )
        for message in questions:
            with self.subTest(message=message):
                self.assertEqual(classify_ghost_intent(message), "capability")
                self.assertFalse(needs_ghost_hand(message))

    def test_explicit_software_repairs_are_detected(self):
        repairs = (
            "NEXUS, napraw błąd w czacie",
            "Mam błąd w aplikacji Android",
            "Backend NEXUS nie działa",
            "Napraw crash w APK",
            "Proszę naprawić problem w workflow build",
        )
        for message in repairs:
            with self.subTest(message=message):
                self.assertTrue(is_repair_request(message))
                self.assertTrue(needs_ghost_hand(message))

    def test_everyday_repair_language_is_not_captured(self):
        ordinary = (
            "Jak naprawić rower?",
            "Czy mi pomożesz naprawić relację?",
            "Opowiedz o automatycznym naprawianiu samochodów",
            "Naprawa kranu zajmie godzinę",
            "Mam błąd w przepisie na ciasto",
        )
        for message in ordinary:
            with self.subTest(message=message):
                self.assertFalse(needs_ghost_hand(message))

    def test_explicit_software_feature_requests_are_detected(self):
        features = (
            "NEXUS, dodaj funkcję eksportu rozmów do aplikacji",
            "Zaimplementuj moduł diagnostyczny w backendzie",
            "Dodaj endpoint do API NEXUS",
        )
        for message in features:
            with self.subTest(message=message):
                self.assertTrue(is_feature_request(message))
                self.assertTrue(needs_ghost_hand(message))

    def test_everyday_add_requests_are_not_captured(self):
        self.assertFalse(needs_ghost_hand("Dodaj mleko do listy zakupów"))
        self.assertFalse(needs_ghost_hand("Stwórz listę zakupów"))

    def test_only_exact_plan_confirmation_is_executable(self):
        self.assertEqual(
            classify_ghost_intent("potwierdź plan_id: 9188d18d65b1"),
            "confirmation",
        )
        self.assertFalse(needs_ghost_hand("Potwierdź, że to działa"))
        self.assertFalse(needs_ghost_hand("Co to jest plan_id w API?"))

    def test_unrelated_chat_is_not_routed(self):
        self.assertIsNone(classify_ghost_intent("Cześć, jak się masz?"))
        self.assertFalse(needs_ghost_hand("Opowiedz mi o planie naprawy miasta"))


if __name__ == "__main__":
    unittest.main()
