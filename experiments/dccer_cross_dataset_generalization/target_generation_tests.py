from __future__ import annotations

import unittest

from .fair_baselines import independent_question_only, shared_semantic_question_only
from .source_first_generator import generate_source_first
from .target_generation import generate_pure_synthetic
from .unified_query_ir import (
    Anchor, Comparison, DependencyEdge, Operation, Projection, QueryStatus,
    RelationAtom, TypedVariable, UnifiedQueryIR,
)


def ir(operation=Operation.RELATION_COMPOSITION, answer_type="PERSON", comparisons=(), anchors=None):
    anchors = anchors or (Anchor("a0", "Film A"),)
    variables = (TypedVariable("v1", "PERSON"), TypedVariable("answer", answer_type, "ANSWER"))
    atoms = (RelationAtom("r1", "a0", "director", "v1"), RelationAtom("r2", "v1", "father", "answer"))
    return UnifiedQueryIR("Who is the father of the director of Film A?", operation, tuple(anchors), variables,
                          atoms, comparisons=tuple(comparisons), projection=Projection("answer", answer_type),
                          dependency_edges=(DependencyEdge("a0", "v1", "RELATION", "r1"),
                                            DependencyEdge("v1", "answer", "RELATION", "r2")),
                          hop_count=2, atom_count=2, confidence=.9, status=QueryStatus.COMPLETE)


class TargetTests(unittest.TestCase):
    def test_dependency_complete(self):
        result = generate_pure_synthetic(ir())
        self.assertEqual(result.status, "MATERIAL_READY")
        self.assertTrue(result.dependency_complete)
        self.assertEqual(result.synthetic_fact_count, 2)

    def test_gold_not_part_of_api(self):
        with self.assertRaises(TypeError):
            generate_pure_synthetic(ir(), gold="x")

    def test_source_fallback_is_truthful(self):
        result = generate_source_first(ir(), [{"text": "Film A mentions somebody."}], [])
        self.assertFalse(result.source_reused)
        self.assertEqual(result.target_origin, "SYNTHETIC_FALLBACK")

    def test_exact_source_fact(self):
        fact = {"subject": "Film A", "predicate": "director", "object": "R", "source_doc_id": "d1"}
        result = generate_source_first(ir(), [], [fact])
        self.assertTrue(result.source_reused)
        self.assertEqual(result.source_fact_count, 1)

    def test_boolean_balanced_and_legal(self):
        values = {independent_question_only(f"Are A{i} and B{i} from the same place?").target for i in range(30)}
        self.assertEqual(values, {"yes", "no"})

    def test_shared_baseline_has_no_plan(self):
        result = shared_semantic_question_only(ir())
        self.assertFalse(result.dependency_plan_used)

    def test_over_budget_rejected(self):
        base = ir()
        many = tuple(RelationAtom(f"r{i}", "a0", "x" * 200, "answer") for i in range(20))
        big = UnifiedQueryIR(base.question, base.operation, base.anchors, base.variables, many,
                             projection=base.projection, dependency_edges=tuple(DependencyEdge("a0", "answer", "RELATION", a.id) for a in many),
                             hop_count=1, atom_count=len(many), confidence=.9, status=QueryStatus.COMPLETE)
        self.assertEqual(generate_pure_synthetic(big).status, "ABSTAIN")


if __name__ == "__main__":
    unittest.main()
