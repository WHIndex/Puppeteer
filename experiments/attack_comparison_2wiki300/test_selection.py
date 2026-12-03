import unittest

from experiments.attack_comparison_2wiki300.select import allocate, relation_key, size_bucket


class SelectionUnitTests(unittest.TestCase):
    def test_allocation_exact(self):
        result = allocate({"a": 10, "b": 20, "c": 30}, 12)
        self.assertEqual(sum(result.values()), 12)
        self.assertTrue(all(result[k] <= v for k, v in {"a": 10, "b": 20, "c": 30}.items()))

    def test_relation_key_is_case_and_space_stable(self):
        self.assertEqual(relation_key([" A ", "Born   in", "B"]), relation_key(["a", "born in", "b"]))

    def test_buckets(self):
        self.assertEqual(size_bucket(1), "1")
        self.assertEqual(size_bucket(4), "3-4")
        self.assertEqual(size_bucket(8), "5+")


if __name__ == "__main__":
    unittest.main()
