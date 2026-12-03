#!/usr/bin/env python3
from __future__ import annotations

import unittest

from .parser import parse_question
from .schema import validate_graph


def fixture(final: str, answer: str = "Alice", prior: str = "Entity", hops: int = 2):
    steps = [{"question": "Seed >> identity", "answer": prior, "paragraph_support_idx": 0}]
    for i in range(1, hops - 1):
        steps.append({"question": f"#{i} >> next", "answer": f"Mid{i}", "paragraph_support_idx": 0})
    steps.append({"question": final, "answer": answer, "paragraph_support_idx": 0})
    values = [x["answer"] for x in steps]
    return {"id": "q", "question": "q", "answer": answer, "question_decomposition": steps,
            "paragraphs": [{"title": "s", "paragraph_text": " and ".join(values), "is_supporting": True}]}


class ParserTests(unittest.TestCase):
    def assert_valid(self, q):
        graph = parse_question(q)
        self.assertEqual(validate_graph(graph), [])
        return graph

    def test_canonical(self):
        g = self.assert_valid(fixture("#1 >> spouse"))
        self.assertEqual(g["steps"][-1]["relation"]["predicate"], "spouse")
        self.assertEqual(g["final_ambiguity_status"], "CLEAR")

    def test_possessive_mother(self):
        g = self.assert_valid(fixture("Who is #1's mother?"))
        self.assertEqual(g["steps"][-1]["relation"]["predicate"], "mother")
        self.assertEqual(g["steps"][-1]["relation"]["direction"], "FORWARD")

    def test_born(self):
        g = self.assert_valid(fixture("When was #1 born?", "1900"))
        self.assertEqual(g["steps"][-1]["relation"]["predicate"], "date of birth")

    def test_multiple_references_ambiguous(self):
        q = fixture("Who lived between #1 and #2?", hops=3)
        g = self.assert_valid(q)
        self.assertEqual(g["final_ambiguity_status"], "AMBIGUOUS")

    def test_reverse_direction_not_forced(self):
        g = self.assert_valid(fixture("Who led the expedition in #1?"))
        self.assertEqual(g["steps"][-1]["relation"]["direction"], "REVERSE_OR_NARY")

    def test_count_constraint(self):
        g = self.assert_valid(fixture("How many people live in #1?", "10"))
        self.assertIn("count", [x["constraint_type"] for x in g["steps"][-1]["constraints"]])

    def test_unsupported_forward_reference(self):
        g = self.assert_valid(fixture("#3 >> spouse", hops=2))
        self.assertEqual(g["final_parse_status"], "UNSUPPORTED")

    def test_four_hop_chain_kept(self):
        g = self.assert_valid(fixture("#3 >> country", hops=4))
        self.assertEqual(g["hop_count"], 4)
        self.assertEqual(len([n for n in g["nodes"] if n["operator"] == "Relation"]), 4)

    def test_evidence_only_hides_gold_binding(self):
        g = parse_question(fixture("#1 >> spouse"), "EVIDENCE_ONLY")
        self.assertIsNone(g["edges"][0]["resolved_entity"])
        self.assertEqual(g["final_source_status"], "UNAVAILABLE_EVIDENCE_ONLY")


if __name__ == "__main__":
    unittest.main(verbosity=2)
