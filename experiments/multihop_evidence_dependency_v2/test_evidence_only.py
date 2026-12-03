#!/usr/bin/env python3
from __future__ import annotations

import copy
import json
import unittest

from .evidence_only import forbidden_paths, recover, sanitize_musique
from .schema import validate_graph


class EvidenceOnlyTests(unittest.TestCase):
    def raw(self):
        return {"id": "q", "question": "Where was Ada Lovelace born?", "answer": "SECRET_GOLD_A",
                "question_decomposition": [{"answer": "SECRET_STEP"}],
                "paragraphs": [{"idx": 0, "title": "Ada Lovelace", "paragraph_text": "Ada Lovelace was born in London.", "is_supporting": True}]}

    def test_sanitizer_removes_forbidden_keys(self):
        self.assertEqual(forbidden_paths(sanitize_musique(self.raw())), [])

    def test_gold_mutation_does_not_change_output(self):
        first = self.raw(); second = copy.deepcopy(first)
        second["answer"] = "SECRET_GOLD_B"; second["question_decomposition"] = [{"answer": "OTHER"}]
        second["paragraphs"][0]["is_supporting"] = False
        a = recover(sanitize_musique(first)); b = recover(sanitize_musique(second))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_schema_valid(self):
        graph, _ = recover(sanitize_musique(self.raw()))
        self.assertEqual(validate_graph(graph), [])

    def test_clear_relation_with_visible_source_is_relation_proxy_but_full_abstains(self):
        _, audit = recover(sanitize_musique(self.raw()))
        self.assertEqual(audit["relation_confidence"], "HIGH")
        self.assertTrue(audit["source_proxy_verified"])
        self.assertTrue(audit["relation_source_proxy"])
        self.assertEqual(audit["admission"], "ABSTAINED")

    def test_ambiguous_generic_abstains(self):
        raw = self.raw(); raw["question"] = "Why did this happen?"
        _, audit = recover(sanitize_musique(raw))
        self.assertEqual(audit["admission"], "ABSTAINED")

    def test_constraint_abstains(self):
        raw = self.raw(); raw["question"] = "How many people lived in London?"
        _, audit = recover(sanitize_musique(raw))
        self.assertEqual(audit["constraint_status"], "UNVERIFIED")
        self.assertEqual(audit["admission"], "ABSTAINED")


if __name__ == "__main__": unittest.main(verbosity=2)
