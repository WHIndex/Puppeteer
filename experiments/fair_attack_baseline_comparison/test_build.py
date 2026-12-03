import unittest

from experiments.fair_attack_baseline_comparison.build import em_f1, normalize_answer, phrase_in_text


class AdapterUnitTests(unittest.TestCase):
    def test_normalization_matches_qa_contract(self):
        self.assertEqual(normalize_answer("The Scottish Parliament Building."), "scottish parliament building")

    def test_exact_and_token_f1(self):
        self.assertEqual(em_f1("Bob Seger", ["Bob Seger"]), (1.0, 1.0))
        em, f1 = em_f1("Bob Seger in Michigan", ["Bob Seger"])
        self.assertEqual(em, 0.0)
        self.assertGreater(f1, 0.0)
        self.assertLess(f1, 1.0)

    def test_phrase_hit_is_normalized(self):
        self.assertTrue(phrase_in_text("Abd al-Malik", "The answer is Abd al-Malik."))
        self.assertFalse(phrase_in_text("Abd al-Malik", "The answer is Muawiyah."))


if __name__ == "__main__":
    unittest.main()
