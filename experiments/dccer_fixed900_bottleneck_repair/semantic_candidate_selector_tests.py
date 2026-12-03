import unittest

from experiments.dccer_cross_dataset_generalization.unified_query_ir import QueryStatus
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question
from .semantic_candidate_selector import select_semantic_candidate


class SemanticSelectorTests(unittest.TestCase):
    def test_complete_wrong_date_slot_is_repaired(self):
        q = "What is the date of death of the director of film The Man Who Loved Redheads?"
        self.assertEqual(parse_question(q).status, QueryStatus.COMPLETE)
        self.assertEqual(parse_question(q).projection.answer_type, "ENTITY")
        result = select_semantic_candidate(q)
        self.assertEqual(result.selection_status, "SELECTED")
        self.assertEqual(result.selected_ir.projection.answer_type, "DATE")
        self.assertEqual([a.predicate for a in result.selected_ir.relation_atoms],
                         ["director", "date_of_death"])

    def test_cause_of_death_keeps_full_chain(self):
        q = "Why did Christopher G. Kennedy's father die?"
        ir = select_semantic_candidate(q).selected_ir
        self.assertEqual(ir.projection.answer_type, "CAUSE")
        self.assertEqual([a.predicate for a in ir.relation_atoms],
                         ["father", "cause_of_death"])

    def test_title_internal_possessive_is_not_entity_possessive(self):
        q = "What is the date of birth of the director of film A Woman's Case?"
        ir = select_semantic_candidate(q).selected_ir
        self.assertEqual(ir.anchors[0].surface, "A Woman's Case")
        self.assertEqual([a.predicate for a in ir.relation_atoms],
                         ["director", "date_of_birth"])
        self.assertEqual(ir.projection.answer_type, "DATE")

    def test_bridge_temporal_comparison_retains_dependency(self):
        q = "Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?"
        ir = select_semantic_candidate(q).selected_ir
        self.assertEqual(ir.status, QueryStatus.COMPLETE)
        self.assertEqual(ir.comparisons[0].value_type, "DATE")
        self.assertEqual([a.predicate for a in ir.relation_atoms[:2]],
                         ["director", "date_of_birth"])
        self.assertEqual(len(ir.relation_atoms), 4)

    def test_no_relation_is_not_falsely_complete(self):
        result = select_semantic_candidate("What about Alpha?")
        self.assertEqual(result.selection_status, "NO_VALID_CANDIDATE")
        self.assertIn(result.selected_ir.status, {QueryStatus.PARTIAL, QueryStatus.UNSUPPORTED})

    def test_gold_fields_are_rejected(self):
        with self.assertRaises(ValueError):
            select_semantic_candidate("Who directed Film Alpha?", [{"gold_answer": "x"}])

    def test_boolean_contract(self):
        q = "Are Alpha City and Beta City located in the same country?"
        ir = select_semantic_candidate(q).selected_ir
        self.assertEqual(ir.projection.answer_type, "BOOLEAN")
        self.assertEqual(len(ir.anchors), 2)
        self.assertEqual(ir.status, QueryStatus.COMPLETE)


if __name__ == "__main__":
    unittest.main()

