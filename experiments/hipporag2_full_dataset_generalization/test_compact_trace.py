from __future__ import annotations

import unittest

from native_full import compact_trace


class TraceStorageTest(unittest.TestCase):
    def test_graph_preserves_gold_rank_and_score(self):
        trace = {"ppr": {"ranked_doc_ids": [f"chunk-{i}" for i in range(100)],
                         "scores": [1.0 / (i + 1) for i in range(100)],
                         "normalized_reset": [{"node": "seed", "weight": 1.0}]}}
        gold = compact_trace(trace, {"chunk-0", "chunk-99"})
        self.assertEqual(gold["chunk-99"]["rank"], 100)
        self.assertEqual(len(trace["ppr"]["ranked_doc_ids"]), 30)
        self.assertEqual(trace["ppr"]["ranked_total"], 100)
        self.assertEqual(trace["ppr"]["normalized_reset"][0]["node"], "seed")

    def test_native_fallback_has_explicit_top_k_scope(self):
        trace = {"doc_ids": ["chunk-a", "chunk-b"], "scores": [0.5, 0.4]}
        gold = compact_trace(trace, {"chunk-b"})
        self.assertEqual(gold["chunk-b"]["rank"], 2)
        self.assertEqual(trace["ranking_scope"], "RETURNED_TOP_K_ONLY")


if __name__ == "__main__":
    unittest.main()
