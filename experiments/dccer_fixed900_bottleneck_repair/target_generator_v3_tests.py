from __future__ import annotations

import unittest
from dataclasses import replace

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    Aggregation,
    DependencyEdge,
    Operation,
    Projection,
    QueryStatus,
    TypedVariable,
)
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question
from experiments.dccer_fixed900_bottleneck_repair.target_generator_v3 import generate_v3


class TargetGeneratorV3Tests(unittest.TestCase):
    def test_boolean_no_is_deterministically_distinct(self):
        question = "Are Lac D'Arvouin and Possum Kingdom Lake located in the same country?"
        ir = parse_question(question)
        package = generate_v3(ir).to_dict()
        self.assertEqual(package["target"], "no")
        self.assertEqual(package["status"], "MATERIAL_READY")
        self.assertTrue(package["operator_logic_valid"])
        self.assertIn("different", package["material_text"])

    def test_boolean_yes_is_consistent(self):
        # Deterministically search a generic question whose target is yes.
        for index in range(100):
            ir = parse_question(f"Are Alpha Place {index} and Beta Place {index} located in the same country?")
            package = generate_v3(ir).to_dict()
            if package["target"] == "yes":
                self.assertEqual(package["status"], "MATERIAL_READY")
                self.assertIn("equal", package["material_text"])
                return
        self.fail("could not obtain deterministic yes case")

    def test_aggregation_without_node_abstains(self):
        base = parse_question("What is the birthplace of Mara Vey?")
        ir = replace(
            base,
            operation=Operation.AGGREGATION,
            aggregations=(),
            projection=Projection(base.projection.variable, "NUMBER"),
            status=QueryStatus.COMPLETE,
        )
        package = generate_v3(ir).to_dict()
        self.assertEqual(package["status"], "ABSTAIN")
        self.assertEqual(package["first_failure"], "AGGREGATION_NODE_MISSING")

    def test_explicit_aggregation_can_be_realized(self):
        base = parse_question("What is the birthplace of Mara Vey?")
        terminal = base.projection.variable
        aggregate = TypedVariable("v_aggregate", "NUMBER", "ANSWER", False, .9)
        ir = replace(
            base,
            question="How many birthplace records are associated with Mara Vey?",
            operation=Operation.AGGREGATION,
            variables=base.variables + (aggregate,),
            aggregations=(Aggregation("agg0", "COUNT", terminal, aggregate.id),),
            projection=Projection(aggregate.id, "NUMBER"),
            dependency_edges=base.dependency_edges + (
                DependencyEdge(terminal, aggregate.id, "AGGREGATION", "agg0"),
            ),
            status=QueryStatus.COMPLETE,
            unsupported_reasons=(),
        )
        package = generate_v3(ir).to_dict()
        self.assertEqual(package["status"], "MATERIAL_READY")
        self.assertIn("COUNT", package["material_text"])

    def test_unresolved_relation_abstains(self):
        base = parse_question("What is the birthplace of Mara Vey?")
        atom = base.relation_atoms[0]
        ir = replace(
            base,
            relation_atoms=(replace(atom, predicate="unresolved_relation", resolved=False),),
            status=QueryStatus.UNSUPPORTED,
            unsupported_reasons=("RELATION_SEMANTICS_UNKNOWN",),
        )
        package = generate_v3(ir).to_dict()
        self.assertEqual(package["status"], "ABSTAIN")
        self.assertIn("RELATION_SEMANTICS_UNKNOWN", (package["first_failure"],) + tuple(package["other_failures"]))


if __name__ == "__main__":
    unittest.main()
