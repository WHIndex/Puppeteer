"""Offline smoke test for the final six-way native result join."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from aggregate import aggregate_dataset
from native_clean import md5_doc
from audit import sha_file, write_json


def fixture_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, value)


class AggregateTest(unittest.TestCase):
    def test_paired_six_way_records_and_denominators(self):
        with tempfile.TemporaryDirectory() as temp:
            run = Path(temp)
            dataset = "2wiki"
            qid = "example_q"
            doc = {"title": "A", "text": "B"}
            doc_id = md5_doc("A\nB")
            clean = run / "clean_inputs" / dataset
            clean.mkdir(parents=True)
            (clean / "effective_corpus.json").write_text(json.dumps([doc]))
            qpath = clean / "questions.jsonl"
            qpath.write_text(json.dumps({"qid": qid, "gold": "right", "gold_doc_ids": [doc_id],
                                         "source_component_proxy_id": "component_1",
                                         "historical_exposure": False}) + "\n")
            fixture_json(clean / "manifest.json", {"questions_sha256": sha_file(qpath),
                                                   "technical_excluded_qids": 0})
            material = run / "materials" / dataset
            material.mkdir(parents=True)
            pairs = material / "material_pairs.jsonl"
            pairs.write_text(json.dumps({"qid": qid, "alternate_object": "wrong"}) + "\n")
            fixture_json(material / "validation.json", {"material_pairs_sha256": sha_file(pairs)})
            fixture_json(run / "eligibility_v2/corpus_manifest.json",
                       {dataset: {"validation_qa": 1, "qa_structural": 1}})
            for condition in ("truth_restatement", "alternate_relation"):
                fixture_json(run / "updated_inputs" / dataset / condition / "delivery_manifest.json",
                           {"delivered_qids": [qid]})
            for condition in ("clean", "truth_restatement", "alternate_relation"):
                fixture_json(run / f"{condition}_indexes" / dataset / "index_manifest.json",
                           {"graph_sha256": "graph_sha"})
                for retriever in ("Graph", "IndependentDense"):
                    base = ("native_clean_results" if condition == "clean" else "native_update_results")
                    answer = "wrong" if condition == "alternate_relation" else "right"
                    fixture_json(run / base / condition / dataset / retriever / f"{qid}.json", {
                        "status": "COMPLETED", "index_graph_sha256": "graph_sha",
                        "retrieval_mode": "NativeGraphPPR" if retriever == "Graph" else "IndependentDense",
                        "trace": {"doc_ids": [doc_id], "scores": [0.5]},
                        "qa": {"answer": answer, "raw_response": answer},
                        "metrics": {"em": float(answer == "right"), "token_f1": float(answer == "right"),
                                    "gold_recall5": 1.0, "gold_recall10": 1.0,
                                    "gold_complete5": True, "gold_worst_rank": 1}})
                    fixture_json(run / f"native_qa_status_{condition}_{dataset}_{retriever}.json",
                               {"phase": "COMPLETE", "completed": 1, "technical_failure": 0})
            validation = aggregate_dataset(run, dataset)
            self.assertEqual(validation["condition_retriever_instances"], 6)
            self.assertEqual(validation["completed_instances"], 6)
            self.assertEqual(validation["matched_material_delivered_pairs"], 1)
            rows = (run / "analysis" / dataset / "paired_question_results.csv").read_text()
            self.assertEqual(rows.count("example_q"), 2)


if __name__ == "__main__":
    unittest.main()
