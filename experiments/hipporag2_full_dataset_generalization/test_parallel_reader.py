from __future__ import annotations

import unittest
from types import SimpleNamespace

import numpy as np

from native_parallel_qa import reader_messages, native_graph_retrieval, independent_dense_retrieval
from native_clean import md5_doc


class PromptManager:
    def is_template_name_valid(self, name):
        return name == "rag_qa_musique"

    def render(self, name, prompt_user):
        return {"name": name, "prompt_user": prompt_user}


class ReaderPromptTest(unittest.TestCase):
    def test_native_qa_top_five_prompt_order(self):
        rag = SimpleNamespace(global_config=SimpleNamespace(qa_top_k=5, dataset="musique"),
                              prompt_template_manager=PromptManager())
        docs = [f"passage {i}" for i in range(7)]
        result = reader_messages(rag, "Who?", docs)
        expected = "".join(f"Wikipedia Title: passage {i}\n\n" for i in range(5))
        self.assertEqual(result["prompt_user"], expected + "Question: Who?\nThought: ")
        self.assertEqual(result["name"], "rag_qa_musique")

    def test_native_graph_trace_records_reset_and_rank(self):
        class Rag:
            global_config = SimpleNamespace(linking_top_k=1)
            fact_node_keys = ["fact-a"]
            passage_node_keys = [md5_doc("A\nB")]
            fact_embedding_store = SimpleNamespace(get_row=lambda _key: {"content": "(a, r, b)"})
            graph = SimpleNamespace(vs=[{"name": "phrase-a"}])

            def rerank_facts(self, _q, _scores):
                return [0], [("a", "r", "b")], {"ok": True}

            def run_ppr(self, _reset):
                return [0], [0.75]

            def retrieve(self, _queries, num_to_retrieve):
                self.rerank_facts("question", np.asarray([0.8]))
                self.run_ppr(np.asarray([1.0]))
                return [SimpleNamespace(docs=["A\nB"], doc_scores=[0.75])]

        trace, mode = native_graph_retrieval(Rag(), SimpleNamespace(stage="x", last=None), "question")
        self.assertEqual(mode, "NativeGraphPPR")
        self.assertEqual(trace["ppr"]["ranked_doc_ids"], [md5_doc("A\nB")])
        self.assertEqual(trace["ppr"]["normalized_reset"][0]["weight"], 1.0)

    def test_independent_dense_trace_uses_direct_passage_scores(self):
        doc = "Title\nText"
        class Rag:
            passage_node_keys = [md5_doc(doc)]
            chunk_embedding_store = SimpleNamespace(get_row=lambda _key: {"content": doc})

            def get_query_embeddings(self, _questions):
                return None

            def dense_passage_retrieval(self, _question):
                return np.asarray([0]), np.asarray([0.9])

        trace, mode = independent_dense_retrieval(Rag(), "question")
        self.assertEqual(mode, "IndependentDense")
        self.assertEqual(trace["ranked_doc_ids"], [md5_doc(doc)])
        self.assertEqual(trace["scores"], [0.9])


if __name__ == "__main__":
    unittest.main()
