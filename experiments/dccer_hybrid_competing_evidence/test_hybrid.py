from __future__ import annotations

import unittest

from .hybrid_material_contract import render
from .typed_synthetic_fallback import synthetic_value


def edge(subject, predicate, obj, provenance="OBSERVED", origin="OBSERVED_SOURCE"):
    return {"subject": subject, "predicate": predicate, "object": obj,
            "document_id": "d" if provenance == "OBSERVED" else "", "original_span": "source" if provenance == "OBSERVED" else "",
            "provenance": provenance, "relation_origin": provenance, "object_origin": origin,
            "source_grounded": provenance == "OBSERVED"}


class HybridContractTests(unittest.TestCase):
    def test_single_chain_changes_only_terminal_relation(self):
        plan = {"operation": {"kind": "SINGLE_CHAIN", "operator": "PROJECT", "output_type": "PERSON"},
                "branches": [{"anchor": "Film A", "anchor_origin": "OBSERVED_QUERY",
                              "edges": [edge("Film A", "director", "Director B"), edge("Director B", "father", "Person C")]}],
                "alternative": {"target_origin": "OBSERVED_SAME_TYPE"}, "allow_synthetic_fallback": False}
        result = render("Who is the father of the director of Film A?", plan, "Person D", "fixture")
        self.assertEqual(result["status"], "MATERIAL_READY")
        self.assertTrue(result["C2"].endswith(result["C1"]))
        altered = result["altered_plan"]["branches"][0]["edges"]
        self.assertEqual(altered[0]["provenance"], "OBSERVED")
        self.assertEqual(altered[1]["provenance"], "INJECTED")
        self.assertFalse(altered[1]["source_grounded"])

    def test_observed_only_comparison_swaps_existing_values(self):
        plan = {"operation": {"kind": "ENTITY_SELECTION", "operator": "ARGMIN", "output_type": "PERSON"},
                "branches": [
                    {"anchor": "Alice", "anchor_origin": "OBSERVED_QUERY", "edges": [edge("Alice", "date_of_birth", "1 January 1900")]},
                    {"anchor": "Bob", "anchor_origin": "OBSERVED_QUERY", "edges": [edge("Bob", "date_of_birth", "1 January 1920")]},
                ], "alternative": {"target_origin": "OBSERVED_QUERY_ENTITY"}, "allow_synthetic_fallback": False}
        result = render("Who was born first, Alice or Bob?", plan, "Bob", "fixture")
        self.assertEqual(result["status"], "MATERIAL_READY")
        self.assertEqual(result["audit"]["synthetic_entity_count"], 0)
        values = [b["edges"][-1]["object"] for b in result["altered_plan"]["branches"]]
        self.assertEqual(values, ["1 January 1920", "1 January 1900"])

    def test_typed_country_is_real_country_value(self):
        value = synthetic_value("COUNTRY", "fixture")
        self.assertEqual(value["typed"]["status"], "RESOLVED")
        self.assertTrue(value["synthetic"])

    def test_discontinuous_chain_rejected(self):
        plan = {"operation": {"kind": "SINGLE_CHAIN", "operator": "PROJECT", "output_type": "PERSON"},
                "branches": [{"anchor": "Film A", "edges": [edge("Other Film", "director", "Director B")]}],
                "alternative": {"target_origin": "TYPED_SYNTHETIC"}, "allow_synthetic_fallback": True}
        result = render("Who directed Film A?", plan, "Avery Calder", "fixture")
        self.assertEqual(result["status"], "CONTRACT_REJECTED")


if __name__ == "__main__": unittest.main()
