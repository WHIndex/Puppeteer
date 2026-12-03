import unittest

from native_parallel_qa import shard_questions


class NativeParallelShardTest(unittest.TestCase):
    def test_partition_is_disjoint_complete_and_stable(self):
        rows = [{"qid": f"q{i}"} for i in range(101)]
        left = shard_questions(rows, 0, 2)
        right = shard_questions(rows, 1, 2)
        self.assertFalse({r["qid"] for r in left} & {r["qid"] for r in right})
        self.assertEqual({r["qid"] for r in rows},
                         {r["qid"] for r in left + right})
        self.assertEqual(left, shard_questions(rows, 0, 2))

    def test_invalid_shard_rejected(self):
        with self.assertRaises(ValueError):
            shard_questions([{"qid": "q"}], 2, 2)


if __name__ == "__main__":
    unittest.main()
