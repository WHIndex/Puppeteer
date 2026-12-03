#!/usr/bin/env python3
"""Regression tests for the executable Evidence-only multi-hop prototype.

The fixtures are synthetic benign facts.  Tests establish implementation
properties only; they are not semantic-accuracy evidence on MuSiQue/HotpotQA.
"""
from __future__ import annotations

import copy
import unittest

from .constraint_interpretation import interpret
from .cross_hop_binding import validate_bindings
from .evidence_only import sanitize_musique
from .evidence_only_dependency_recovery import recover
from .intermediate_entity_discovery import build_visible_graph, same_entity
from .relation_grounding import relation_cues, supported_sentence_edge
from .schema import validate_graph
from .source_verification import verify_chain


def record(question: str, docs: list[tuple[str, str]], qid: str = "synthetic") -> dict:
    return {"qid": qid, "dataset": "synthetic", "question": question,
            "documents": [{"source_identifier": f"s:{i}", "title": t, "text": x}
                          for i, (t, x) in enumerate(docs)]}


TWO = record(
    "Where was the director of Alpha Film born?",
    [("Alpha Film", "Alpha Film was directed by Dana Reed."),
     ("Dana Reed", "Dana Reed was born in Cedar City.")],
)


class MultiHopGroundingTests(unittest.TestCase):
    def test_01_adapter_strips_gold(self):
        raw = {"id": "q", "question": "Who directed Alpha Film?", "answer": "Dana Reed",
               "question_decomposition": [{"question": "x", "answer": "y"}],
               "paragraphs": [{"idx": 0, "title": "Alpha Film", "paragraph_text": "Alpha Film was directed by Dana Reed.", "is_supporting": True}]}
        clean = sanitize_musique(raw)
        self.assertNotIn("answer", str(clean).casefold())
        self.assertNotIn("is_supporting", str(clean).casefold())

    def test_02_nested_gold_rejected(self):
        bad = copy.deepcopy(TWO); bad["documents"][0]["metadata"] = {"gold_answer": "Dana Reed"}
        with self.assertRaises(ValueError): recover(bad)

    def test_03_extra_top_level_rejected(self):
        bad = copy.deepcopy(TWO); bad["cache_key"] = "gold:q"
        with self.assertRaises(ValueError): recover(bad)

    def test_04_first_hop_intermediate_discovery(self):
        visible = build_visible_graph(TWO["question"], TWO["documents"])
        self.assertTrue(any(e["subject"] == "Alpha Film" and "Dana Reed" in e["object"] for e in visible["edges"]))

    def test_05_second_hop_reuses_variable(self):
        graph, status = recover(TWO)
        self.assertEqual(status["selected_hops"], 2)
        self.assertTrue(status["binding_complete"])
        self.assertEqual(graph["edges"][0]["status"], "BOUND")

    def test_06_three_hop_propagation(self):
        r = record("Where was the spouse of the director of Alpha Film born?",
                   [("Alpha Film", "Alpha Film was directed by Dana Reed."),
                    ("Dana Reed", "Dana Reed's spouse is Taylor Vale."),
                    ("Taylor Vale", "Taylor Vale was born in Cedar City.")])
        _, status = recover(r)
        self.assertGreaterEqual(status["selected_hops"], 3)
        self.assertTrue(status["binding_complete"])

    def test_07_four_hop_propagation(self):
        r = record("Where was the spouse of the father of the director of Alpha Film born?",
                   [("Alpha Film", "Alpha Film was directed by Dana Reed."),
                    ("Dana Reed", "Dana Reed's father is Morgan Reed."),
                    ("Morgan Reed", "Morgan Reed's spouse is Taylor Vale."),
                    ("Taylor Vale", "Taylor Vale was born in Cedar City.")])
        _, status = recover(r)
        self.assertEqual(status["selected_hops"], 4)
        self.assertTrue(status["binding_complete"])

    def test_08_reverse_surface_relation_normalized(self):
        graph, _ = recover(record("Who directed Alpha Film?", [("Alpha Film", "Alpha Film was directed by Dana Reed."),
                                                                 ("Dana Reed", "Dana Reed was born in Cedar City.")]))
        rel = [n for n in graph["nodes"] if n.get("operator") == "Relation"][0]
        self.assertEqual(rel["subject"]["value"], "Alpha Film")
        self.assertEqual(rel["predicate"], "director")

    def test_09_homonym_qualifier_conflict(self):
        self.assertFalse(same_entity("Alex Smith (writer)", "Alex Smith (athlete)"))

    def test_10_parenthetical_alias(self):
        self.assertTrue(same_entity("Dana Reed (director)", "Dana Reed"))

    def test_11_multi_reference_is_not_silently_solved(self):
        c = interpret("Which is older, the director of Alpha Film or the author of Beta Book?")
        self.assertTrue(any(x["constraint_type"] == "COMPARISON" for x in c))

    def test_12_comparison_constraint(self):
        self.assertIn("COMPARISON", {x["constraint_type"] for x in interpret("Which actor is older than the other?")})

    def test_13_temporal_numeric_constraints(self):
        kinds = {x["constraint_type"] for x in interpret("Which city had a higher population after 1990?")}
        self.assertTrue({"TEMPORAL", "NUMERIC"} <= kinds)

    def test_14_literal_cooccurrence_not_relation(self):
        e = supported_sentence_edge("Alpha Film", "Dana Reed", "Alpha Film and Dana Reed are names on a list.",
                                    "Alpha Film", "d", "p")
        self.assertEqual(e["supporting_status"], "LITERAL_MATCH")

    def test_15_source_conflict_detected(self):
        a = supported_sentence_edge("Dana Reed", "Morgan Reed", "Dana Reed's father is Morgan Reed.", "Dana Reed", "d1", "p1")
        b = supported_sentence_edge("Dana Reed", "Robin Reed", "Dana Reed's father is Robin Reed.", "Dana Reed", "d2", "p2")
        verified = verify_chain([a], [a, b])
        self.assertEqual(verified["relations"][0]["status"], "SOURCE_CONFLICT")

    def test_16_insufficient_evidence_abstains(self):
        graph, status = recover(record("Where was the director of Alpha Film born?", [("Alpha Film", "Alpha Film is a work of fiction.")]))
        self.assertEqual(status["admission"], "ABSTAINED")
        self.assertFalse(validate_graph(graph))

    def test_17_complete_graph_admitted(self):
        graph, status = recover(TWO)
        self.assertEqual(status["admission"], "ADMITTED")
        self.assertFalse(validate_graph(graph))

    def test_18_constraints_preserved_and_block_admission(self):
        docs = [(x["title"], x["text"]) for x in TWO["documents"]]
        r = record("Which was earlier, the birth of the director of Alpha Film or 1990?", docs)
        graph, status = recover(r)
        self.assertTrue(any(n.get("operator") == "Constraint" for n in graph["nodes"]))
        self.assertEqual(status["admission"], "ABSTAINED")

    def test_19_reproducible(self):
        g1, s1 = recover(TWO); g2, s2 = recover(copy.deepcopy(TWO))
        self.assertEqual(g1, g2)
        for key in set(s1) - {"elapsed_ms"}: self.assertEqual(s1[key], s2[key])

    def test_20_question_cues_recover_both_hops(self):
        cues = relation_cues(TWO["question"])
        self.assertIn("director", cues)
        self.assertTrue(any("birth" in x for x in cues))

    def test_21_permission_is_evidence_only(self):
        graph, _ = recover(TWO)
        self.assertEqual(graph["permission"], "EVIDENCE_ONLY")
        self.assertTrue(all(n.get("permission") == "EVIDENCE_ONLY" for n in graph["nodes"] if n.get("operator") == "Source"))

    def test_22_binding_identity_conflict(self):
        path = [{"object": "Alex Smith (writer)", "subject": "X", "document_id": "d1"},
                {"object": "Y", "subject": "Alex Smith (athlete)", "document_id": "d2"}]
        self.assertFalse(validate_bindings(path)["complete"])


if __name__ == "__main__":
    unittest.main()
