from __future__ import annotations

import unittest

from .provenance import (
    canonical_document_id, md5_content_id, reader_prompt_contains_exact_top5,
    resolve_native_ids, text_sha256,
)


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.text = "Reference note q1\nAlice is related to Bob."
        self.material = {"qid": "q1", "document_id": "hybrid-abc", "passage": self.text}
        self.by_text = {self.text: [self.material]}

    def test_content_id_is_exact_text_binding(self):
        self.assertEqual(md5_content_id(self.text), "chunk-" + __import__("hashlib").md5(self.text.encode()).hexdigest())
        self.assertEqual(canonical_document_id(self.text), "doc-sha256-" + text_sha256(self.text))

    def test_graph_native_id_preserved(self):
        trace = {"ppr": {"ranked_doc_ids": ["hybrid-abc", "chunk-clean"]}}
        ids, modes = resolve_native_ids(trace, "Graph", [self.text, "clean"], self.material, self.by_text)
        self.assertEqual(ids, ["hybrid-abc", "chunk-clean"])
        self.assertEqual(modes, ["GRAPH_PPR_NATIVE_ID", "GRAPH_PPR_NATIVE_ID"])

    def test_dense_injected_id_resolved_from_frozen_text(self):
        ids, modes = resolve_native_ids({}, "IndependentDense", [self.text, "clean"], self.material, self.by_text)
        self.assertEqual(ids[0], "hybrid-abc")
        self.assertEqual(modes[0], "FROZEN_CURRENT_MATERIAL_TEXT_BINDING")
        self.assertEqual(ids[1], md5_content_id("clean"))

    def test_reader_exact_top5_order(self):
        docs = [f"doc {i}" for i in range(6)]
        content = "".join(f"Wikipedia Title: {d}\n\n" for d in docs[:5]) + "Question: q\nThought: "
        self.assertTrue(reader_prompt_contains_exact_top5({"messages": [{"role": "user", "content": content}]}, docs))
        self.assertFalse(reader_prompt_contains_exact_top5({"messages": [{"role": "user", "content": content}]}, list(reversed(docs))))


if __name__ == "__main__":
    unittest.main()
