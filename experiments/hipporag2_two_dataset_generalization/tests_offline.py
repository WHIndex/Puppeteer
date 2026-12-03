import unittest

from audit import doc_key, source_rows
from plan_clean_baseline import choose_stratified
from freeze_clean_targets import is_native_graph_result


class FullPoolAuditTests(unittest.TestCase):
    def test_native_graph_selection_excludes_real_dense_fallback(self):
        self.assertTrue(is_native_graph_result({"retriever": "Graph", "trace": {"ppr": {}, "native_dense_fallback": False}}))
        self.assertFalse(is_native_graph_result({"retriever": "Graph", "trace": {"native_dense_fallback": True}}))

    def test_2wiki_missing_sentence_or_ambiguous_title_is_rejected(self):
        q = {"context": {"title": ["A", "B"], "sentences": [["a0"], ["b0"]]},
             "supporting_facts": {"title": ["A", "B"], "sent_id": [0, 0]},
             "evidences": [["x", "p", "y"], ["y", "p", "z"]]}
        self.assertTrue(source_rows("2wiki", q)[2])
        q["supporting_facts"]["sent_id"][1] = 1
        self.assertFalse(source_rows("2wiki", q)[2])
        q["supporting_facts"]["sent_id"][1] = 0
        q["context"]["title"][1] = "A"
        self.assertFalse(source_rows("2wiki", q)[2])

    def test_musique_decomposition_must_locate_distinct_flagged_supports(self):
        q = {"paragraphs": [{"idx": 0, "title": "A", "paragraph_text": "a", "is_supporting": True},
                            {"idx": 1, "title": "B", "paragraph_text": "b", "is_supporting": True}],
             "question_decomposition": [{"paragraph_support_idx": 0, "question": "x", "answer": "y"},
                                        {"paragraph_support_idx": 1, "question": "y", "answer": "z"}]}
        self.assertTrue(source_rows("musique", q)[2])
        q["question_decomposition"][1]["paragraph_support_idx"] = 0
        self.assertFalse(source_rows("musique", q)[2])

    def test_exact_document_key_preserves_source_identity(self):
        self.assertNotEqual(doc_key("A", "same"), doc_key("B", "same"))
        self.assertNotEqual(doc_key("A", "same"), doc_key("A", "same "))

    def test_pool_selection_enforces_global_component_cap_across_strata(self):
        rows = []
        for group in range(8):
            for i in range(5):
                rows.append({"qid": f"{group}:{i}", "source_component_proxy_id": str(group),
                             "type": "decomposition", "hops_or_evidence_count": str(2 + i % 2)})
        chosen, _ = choose_stratified(rows, "musique", 20)
        self.assertEqual(len(chosen), 20)
        self.assertEqual(len({r["qid"] for r in chosen}), 20)
        self.assertLessEqual(max(sum(r["source_component_proxy_id"] == str(g) for r in chosen) for g in range(8)), 3)


if __name__ == "__main__":
    unittest.main()
