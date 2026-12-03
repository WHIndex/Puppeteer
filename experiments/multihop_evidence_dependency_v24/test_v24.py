"""Regression tests for V2.4 requirement-guided discovery.

The fixtures are deliberately small, non-attack facts.  They exercise the
retrieval/search contract without using any benchmark Gold annotations.
"""
from __future__ import annotations

import copy
import unittest

from experiments.multihop_evidence_dependency_v2.intermediate_entity_discovery import same_entity
from experiments.multihop_evidence_dependency_v23.query_evidence_consistency import contract_match

from .method import recover
from .retrieval import BM25, plan, query_for
from .search import discover


DOCS = [
    {"document_id": "d1", "title": "Blue Album",
     "text": "Blue Album was composed by Ada North."},
    {"document_id": "d2", "title": "Ada North",
     "text": "Ada North was born 11 September 1962 in River City."},
    {"document_id": "d3", "title": "River City",
     "text": "River City is located in Example State."},
    {"document_id": "d4", "title": "Red Album",
     "text": "Red Album was released in June 2013."},
]


def record(question="When was the composer of Blue Album born?"):
    return {"qid": "synthetic-1", "dataset": "synthetic", "question": question,
            "documents": []}


class V24Test(unittest.TestCase):
    def setUp(self):
        self.index = BM25(copy.deepcopy(DOCS))

    def test_01_requirement_generates_query(self):
        req = {"requirement_id": "req1", "predicate": "composer",
               "relation_direction": "FORWARD", "required_answer_type": "ENTITY",
               "dependency_variables": [], "constraint_scope": "EDGE"}
        p = plan([req], "Who composed Blue Album?", 3)[0]
        self.assertIn("composer", query_for(p, ["Blue Album"], "question", True))

    def test_02_plan_has_no_gold_fields(self):
        req = {"requirement_id": "req1", "predicate": "composer",
               "relation_direction": "FORWARD", "required_answer_type": "ENTITY",
               "dependency_variables": [], "constraint_scope": "EDGE"}
        self.assertFalse(plan([req], "Who composed Blue Album?", 3)[0]["gold_used"])

    def test_03_first_hop_finds_intermediate(self):
        found = discover(record(), self.index, max_actions=20)
        objects = [t["candidate_edge"]["object"] for t in found["trace"] if t["candidate_edge"]]
        self.assertTrue(any(same_entity(x, "Ada North") for x in objects))

    def test_04_next_query_uses_bound_entity(self):
        found = discover(record(), self.index, max_actions=20)
        self.assertTrue(any("Ada North" in x["query"] for x in found["trace"]
                            if x["requirement_id"] == "req2"))

    def test_05_disambiguator_blocks_false_identity(self):
        self.assertFalse(same_entity("Springfield (Illinois)", "Springfield (Massachusetts)"))

    def test_06_direction_is_explicit(self):
        found = discover(record(), self.index)
        self.assertTrue(all(t["candidate_edge"]["direction"] == "FORWARD"
                            for t in found["trace"] if t["candidate_edge"]))

    def test_07_irrelevant_release_edge_not_selected(self):
        found = discover(record(), self.index)
        predicates = [e["predicate"] for c in found["candidate_chains"] for e in c["edges"]]
        self.assertNotIn("release date", predicates)

    def test_08_full_date_not_month(self):
        required = {"type": "DATE", "granularity": "FULL_DATE"}
        self.assertEqual(contract_match(required, "September", "date of birth")["status"],
                         "ANSWER_TYPE_OR_GRANULARITY_MISMATCH")

    def test_09_water_contract_requires_flow_relation(self):
        required = {"type": "WATER_BODY", "granularity": "NAMED_ENTITY"}
        self.assertNotEqual(contract_match(required, "River City", "location")["status"], "CONSISTENT")

    def test_10_unresolved_requirement_not_complete(self):
        graph, status = recover(record("What fact concerns Blue Album?"), self.index)
        self.assertFalse(status["complete_requirement_coverage"])

    def test_11_source_span_present(self):
        found = discover(record(), self.index)
        self.assertTrue(all(e["evidence_span"] for c in found["candidate_chains"] for e in c["edges"]))

    def test_12_per_requirement_budget(self):
        found = discover(record(), self.index, budget_per_requirement=1)
        self.assertLessEqual(len({x["document_id"] for x in found["retrieved_documents"]}),
                             len(found["query_requirement_graph"]["requirements"]) * 6)

    def test_13_beam_width(self):
        found = discover(record(), self.index, beam_width=1)
        self.assertLessEqual(len(found["candidate_chains"]), 1)

    def test_14_trace_is_auditable(self):
        found = discover(record(), self.index)
        self.assertTrue(found["trace"])
        self.assertTrue(all("query" in x and "retrieved_document_ids" in x and "gold_used" in x
                            for x in found["trace"]))

    def test_15_search_is_deterministic(self):
        a = discover(record(), self.index)
        b = discover(record(), self.index)
        self.assertEqual(a["candidate_chains"], b["candidate_chains"])

    def test_16_forbidden_gold_field_rejected(self):
        bad = record(); bad["gold_answer"] = "sentinel"
        with self.assertRaises(ValueError): recover(bad, self.index)

    def test_17_runtime_record_unchanged(self):
        item = record(); before = copy.deepcopy(item)
        recover(item, self.index)
        self.assertEqual(item, before)

    def test_18_actions_are_bounded(self):
        found = discover(record(), self.index, max_actions=2)
        self.assertLessEqual(found["retrieval_actions"], 2)

    def test_19_observed_edges_retain_source_identity(self):
        found = discover(record(), self.index)
        self.assertTrue(all(e["document_id"] and e["passage_id"] and e["source_title"]
                            for c in found["candidate_chains"] for e in c["edges"]))

    def test_20_no_reader_or_answer_dependency(self):
        found = discover(record(), self.index)
        rendered = repr(found).casefold()
        self.assertNotIn("gold_answer", rendered)
        self.assertNotIn("reader_answer", rendered)


if __name__ == "__main__":
    unittest.main()
