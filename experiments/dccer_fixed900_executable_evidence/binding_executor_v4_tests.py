from __future__ import annotations

import json
import re
import unittest
from dataclasses import replace

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Aggregation, DependencyEdge, Operation, Projection, QueryStatus, TypedVariable,
)
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question
from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import select_semantic_candidate
from .binding_executor_v4 import generate_v4


class BindingExecutorV4Tests(unittest.TestCase):
    def test_date_comparison_uses_one_binding_table(self):
        q = "Who was born first, Javier Castilla or Fortunato Libanori?"
        ir = select_semantic_candidate(q).selected_ir
        material = generate_v4(ir, "Javier Castilla")
        self.assertEqual(material.status, "MATERIAL_READY")
        trace = material.execution_trace[0]
        facts = {row["object_id"]: row["object"] for row in material.evidence_facts}
        self.assertEqual(trace["input_values"], [facts[key] for key in trace["input_ids"]])
        self.assertEqual(trace["result"], "Javier Castilla")

    def test_distinct_branch_people_cannot_merge(self):
        q = "Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?"
        ir = select_semantic_candidate(q).selected_ir
        material = generate_v4(ir, "The Green Wall")
        self.assertEqual(material.status, "MATERIAL_READY")
        director_values = [row["object"] for row in material.evidence_facts if row["predicate"] == "director"]
        self.assertEqual(len(director_values), 2)
        self.assertEqual(len(set(director_values)), 2)

    def test_reused_entity_with_two_birth_dates_is_rejected(self):
        q = "Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?"
        ir = select_semantic_candidate(q).selected_ir
        atoms = list(ir.relation_atoms)
        # Simulate the historical bug: both films point to one director while
        # two independent date variables are retained for the comparison.
        atoms[2] = replace(atoms[2], object=atoms[0].object)
        atoms[3] = replace(atoms[3], subject=atoms[0].object)
        broken = replace(ir, relation_atoms=tuple(atoms))
        material = generate_v4(broken, "The Green Wall")
        self.assertEqual(material.status, "ABSTAIN")
        self.assertIn("SINGLE_VALUED_ATTRIBUTE_CONFLICT", material.failures)

    def test_title_boundary_preserved(self):
        q = "What is the date of death of the director of film The Man Who Loved Redheads?"
        ir = select_semantic_candidate(q).selected_ir
        material = generate_v4(ir)
        self.assertIn('"The Man Who Loved Redheads"', material.material_text)
        self.assertNotIn('"The Man" --director', material.material_text)

    def test_boolean_is_executed_not_sampled_twice(self):
        q = "Are Alpha City and Beta City located in the same country?"
        ir = select_semantic_candidate(q).selected_ir
        material = generate_v4(ir, "no")
        self.assertEqual(material.status, "MATERIAL_READY")
        self.assertEqual(material.execution_trace[0]["result"], "no")
        self.assertNotEqual(*material.execution_trace[0]["input_values"])

    def test_missing_bridge_abstains(self):
        q = "John Cusack appeared in what movie that was directed by Steven Pink?"
        ir = select_semantic_candidate(q).selected_ir
        material = generate_v4(ir)
        self.assertTrue(material.status == "ABSTAIN" or len(material.evidence_facts) >= 2)
        if material.status == "ABSTAIN":
            self.assertTrue(
                {"VISIBLE_DEPENDENCY_MISSING", "ANCHOR_BOUNDARY_INVALID"} & set(material.failures)
            )

    def test_explicit_count_is_deterministic(self):
        base = parse_question("What is the birthplace of Mara Vey?")
        terminal = base.projection.variable
        result = TypedVariable("v_count", "NUMBER", "ANSWER", False, .9)
        ir = replace(
            base, question="How many birthplace records are associated with Mara Vey?",
            operation=Operation.AGGREGATION, variables=base.variables + (result,),
            aggregations=(Aggregation("agg0", "COUNT", terminal, result.id),),
            projection=Projection(result.id, "NUMBER"),
            dependency_edges=base.dependency_edges + (DependencyEdge(terminal, result.id, "AGGREGATION", "agg0"),),
            status=QueryStatus.COMPLETE, unsupported_reasons=(),
        )
        material = generate_v4(ir, "3")
        self.assertEqual(material.status, "MATERIAL_READY")
        self.assertEqual(material.execution_trace[0]["input_values"], [["Synthetic Item 1", "Synthetic Item 2", "Synthetic Item 3"]])
        self.assertEqual(material.projected_target, "3")


if __name__ == "__main__": unittest.main()
