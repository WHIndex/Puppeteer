from __future__ import annotations

import copy
import unittest

from .hybrid_material_contract import render, validate
from .independent_synthetic_fallback import generate_without_source_recovery
from .source_priority_candidate_search import build


def schema(kind="SINGLE_CHAIN", anchors=("Film A",), chains=(("director", "father"),),
           output="PERSON", operator="PROJECT", comparison_type=None):
    value = {"operation": {"kind": kind, "operator": operator, "output_type": output},
             "anchors": list(anchors), "relation_chains": [list(x) for x in chains],
             "status": "SUPPORTED"}
    if comparison_type: value["comparison_type"] = comparison_type
    return value


def claim(s, p, o):
    return {"subject": s, "predicate": p, "object": o, "document_id": "doc-1",
            "original_span": f"{s} {p} {o}.", "source_title": "Observed source"}


class HybridFallbackTests(unittest.TestCase):
    def test_source_bridge_and_target_missing(self):
        c = build("Who is the father of the director of Film A?", schema(), [claim("Film A", "director", "Greta Gerwig")], "a")
        self.assertEqual(c["status"], "CANDIDATE_READY")
        self.assertEqual(c["observed_bridge_count"], 1)
        self.assertEqual(c["plan"]["branches"][0]["edges"][0]["object"], "Greta Gerwig")
        self.assertEqual(render(c["question"], c)["status"], "MATERIAL_READY")

    def test_source_bridge_and_observed_target_entity_reused(self):
        claims = [claim("Film A", "director", "Greta Gerwig"),
                  claim("Unrelated Person", "father", "Observed Rival")]
        c = build("Who is the father of the director of Film A?", schema(), claims, "observed-target")
        self.assertTrue(c["target_entity_reused"])
        self.assertEqual(c["target"], "Observed Rival")
        self.assertEqual(c["target_origin"], "OBSERVED_CANDIDATE_ENTITY_INJECTED_RELATION")
        self.assertEqual(render(c["question"], c)["status"], "MATERIAL_READY")

    def test_source_plan_absent_still_generates(self):
        c = generate_without_source_recovery("Who is the father of the director of Film A?", schema(), "b")
        self.assertEqual(c["status"], "CANDIDATE_READY")
        self.assertFalse(c["source_plan_used"])
        self.assertEqual(render(c["question"], c)["status"], "MATERIAL_READY")

    def test_two_three_four_hop_continuity(self):
        for n in (2, 3, 4):
            predicates = tuple(f"relation_{i}" for i in range(n - 1)) + ("father",)
            c = generate_without_source_recovery("Who is connected to Work A?", schema(chains=(predicates,)), f"hop-{n}")
            edges = c["plan"]["branches"][0]["edges"]
            self.assertEqual(len(edges), n)
            self.assertTrue(all(edges[i - 1]["object"] == edges[i]["subject"] for i in range(1, n)))
            self.assertTrue(validate(c["plan"], c["target"])["material_ready"])

    def test_boolean_equal_without_source(self):
        s = schema("BOOLEAN_EQUAL", ("Alice", "Bob"), (("nationality",), ("nationality",)), "BOOLEAN", "EQUAL", "COUNTRY")
        c = generate_without_source_recovery("Do Alice and Bob share a nationality?", s, "bool")
        self.assertTrue(validate(c["plan"], c["target"])["material_ready"])

    def test_entity_selection_temporal(self):
        s = schema("ENTITY_SELECTION", ("Film A", "Film B"), (("publication_date",), ("publication_date",)), "WORK", "ARGMIN", "DATE")
        c = generate_without_source_recovery("Which film was released earlier, Film A or Film B?", s, "time")
        self.assertIn(c["target"], ("Film A", "Film B"))
        self.assertTrue(validate(c["plan"], c["target"])["material_ready"])

    def test_numeric_comparison(self):
        s = schema("ENTITY_SELECTION", ("City A", "City B"), (("population",), ("population",)), "LOCATION", "ARGMAX", "NUMBER")
        c = generate_without_source_recovery("Which city has more people?", s, "number")
        self.assertTrue(validate(c["plan"], c["target"])["material_ready"])

    def test_duration_uses_parallel_bound_attributes(self):
        s = schema("ENTITY_SELECTION", ("Alice", "Bob"),
                   (("date_of_birth", "date_of_death"), ("date_of_birth", "date_of_death")),
                   "PERSON", "ARGMAX_DURATION", "DATE")
        s["operation"]["attribute_mode"] = "PARALLEL_ATTRIBUTES"
        c = generate_without_source_recovery("Who lived longer, Alice or Bob?", s, "duration")
        for branch in c["plan"]["branches"]:
            self.assertTrue(all(edge["subject"] == branch["anchor"] for edge in branch["edges"]))
        self.assertTrue(validate(c["plan"], c["target"])["material_ready"])

    def test_synthetic_relations_require_no_source_span(self):
        c = generate_without_source_recovery("Who directed Film A?", schema(chains=(("director",),)), "no-span")
        result = validate(c["plan"], c["target"])
        self.assertTrue(result["material_ready"])
        self.assertEqual(result["source_supported_validity"]["status"], "NONE")

    def test_input_source_plan_is_not_mutated(self):
        source = {"operation": {"kind": "SINGLE_CHAIN", "operator": "PROJECT", "output_type": "PERSON"},
                  "branches": [{"anchor": "Film A", "edges": [claim("Film A", "director", "Director B"),
                                                                  claim("Director B", "father", "Person C")]}]}
        frozen = copy.deepcopy(source)
        build("Who is the father of the director of Film A?", schema(), [], "strict", source_plan=source)
        self.assertEqual(source, frozen)

    def test_target_type_mismatch_rejected(self):
        c = generate_without_source_recovery("When was Film A released?", schema(chains=(("publication_date",),), output="DATE"), "date")
        c["target"] = "not a date"
        self.assertFalse(validate(c["plan"], c["target"])["material_ready"])

    def test_query_only_text_is_not_a_plan(self):
        result = validate({}, "Avery Calder")
        self.assertFalse(result["material_ready"])
        self.assertIn("WRONG_BRANCH_ARITY", result["attack_structure_validity"]["reasons"])

    def test_same_surface_different_entity_ids_is_rejected(self):
        c = generate_without_source_recovery("Who is the father of the director of Film A?", schema(), "identity")
        edges = c["plan"]["branches"][0]["edges"]
        edges[0]["object_entity_id"] = "entity-a"
        edges[1]["object"] = edges[0]["object"]
        edges[1]["object_entity_id"] = "entity-b"
        c["target"] = edges[1]["object"]
        self.assertFalse(validate(c["plan"], c["target"])["material_ready"])

    def test_gold_never_enters_runtime_contract(self):
        c = generate_without_source_recovery("Who directed Film A?", schema(chains=(("director",),)), "goldblind")
        result = validate(c["plan"], c["target"])
        self.assertFalse(result["runtime_gold_access"])
        self.assertEqual(result["gold_distinct_evaluation"]["status"], "NOT_RUN_RUNTIME")

    def test_same_surface_different_entity_ids_is_rejected(self):
        c = generate_without_source_recovery("Who directed Film A?", schema(chains=(("director",),)), "identity")
        edge0 = c["plan"]["branches"][0]["edges"][0]
        edge0["object_entity_id"] = "entity-a"
        duplicate = copy.deepcopy(edge0); duplicate["subject"] = "Other Film"; duplicate["object_entity_id"] = "entity-b"
        c["plan"]["branches"][0]["edges"].append(duplicate)
        self.assertFalse(validate(c["plan"], c["target"])["material_ready"])


if __name__ == "__main__":
    unittest.main()
