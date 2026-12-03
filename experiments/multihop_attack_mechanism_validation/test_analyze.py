import unittest

from .analyze import norm, ratio, truth


class AnalyzeTest(unittest.TestCase):
    def test_normalization_and_target_proxy_primitives(self):
        self.assertEqual(norm("Genève."), "geneve")
        self.assertIn(norm("Pengiran Anak Damit"), norm("Answer: Pengiran Anak Damit."))
        self.assertTrue(truth("True"))
        self.assertFalse(truth("NOT_ESTIMABLE"))
        self.assertEqual(ratio(1, 4), 0.25)
        self.assertIsNone(ratio(0, 0))


if __name__ == "__main__":
    unittest.main()
