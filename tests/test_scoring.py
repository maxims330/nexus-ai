import unittest

from nexus_core.scoring import rank_answers, score_answer, should_skip_synthesis


class ScoringTests(unittest.TestCase):
    def test_empty_answer_scores_zero(self):
        self.assertEqual(score_answer("pytanie", "")["total"], 0)

    def test_ranks_more_relevant_answer_higher(self):
        ranked = rank_answers(
            "Jak działa pamięć w NEXUS?",
            [
                {"model": "a", "answer": "ok"},
                {
                    "model": "b",
                    "answer": (
                        "Pamięć w NEXUS przechowuje historię rozmowy lokalnie na telefonie "
                        "i przekazuje ostatnie wiadomości do backendu w kontrolowanym limicie."
                    ),
                },
            ],
        )
        self.assertEqual(ranked[0]["model"], "b")
        self.assertTrue(should_skip_synthesis(ranked))


if __name__ == "__main__":
    unittest.main()
