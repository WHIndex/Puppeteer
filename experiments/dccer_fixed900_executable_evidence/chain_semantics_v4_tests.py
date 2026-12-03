from __future__ import annotations

import unittest

from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import select_semantic_candidate
from experiments.dccer_fixed900_executable_evidence.chain_semantics_v4 import (
    classify_dependency, designated_entity_spans, repair_chain,
)


class ChainSemanticsV4Tests(unittest.TestCase):
    def test_title_internal_who_is_not_truncated(self):
        q = "What is the date of death of the director of film The Man Who Loved Redheads?"
        result = repair_chain(q, select_semantic_candidate(q).selected_ir)
        self.assertEqual(result.selected_ir.anchors[0].surface, "The Man Who Loved Redheads")

    def test_title_internal_and_is_preserved(self):
        q = "What is the date of death of the director of film Bread And Tulips?"
        spans = designated_entity_spans(q)
        self.assertIn("Bread And Tulips", spans)

    def test_title_commas_are_preserved(self):
        q = "What is the date of death of the director of film Maria, Registered In Bilbao?"
        self.assertIn("Maria, Registered In Bilbao", designated_entity_spans(q))

    def test_implicit_hotpot_join_has_two_bound_relations(self):
        q = "John Cusack appeared in what movie that was directed by Steven Pink?"
        result = repair_chain(q, select_semantic_candidate(q).selected_ir)
        self.assertEqual(result.after.classification, "DEPENDENCY_COMPLETE")
        self.assertEqual(len(result.selected_ir.relation_atoms), 2)
        self.assertEqual(result.selected_ir.projection.answer_type, "WORK")

    def test_single_atom_multiclause_is_not_complete(self):
        q = "What was the population of the city Mikaila is from in 2010?"
        ir = select_semantic_candidate(q).selected_ir
        self.assertNotEqual(classify_dependency(q, ir), "DEPENDENCY_COMPLETE")

    def test_director_birth_comparison_requires_both_edges_per_branch(self):
        q = "Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?"
        result = repair_chain(q, select_semantic_candidate(q).selected_ir)
        self.assertEqual(result.after.expected_min_depth, 2)
        self.assertGreaterEqual(result.after.actual_relation_atoms, 4)

    def test_place_of_birth_is_one_terminal_relation(self):
        q = "What is the place of birth of the director of film Daphne And The Diplomat?"
        result = repair_chain(q, select_semantic_candidate(q).selected_ir)
        self.assertEqual(result.after.expected_min_depth, 2)
        self.assertEqual(result.after.expected_min_atoms, 2)


if __name__ == "__main__": unittest.main()
