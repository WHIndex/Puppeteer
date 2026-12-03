from __future__ import annotations

import inspect
import unittest

from .independent_target_semantics import evaluate_target_semantics, infer_question_semantics
from .semantic_material_contract import validate_semantic_material
from .typed_query_schema_v2 import parse_question_v2


def plan_for(schema: dict, target: str) -> dict:
    op = dict(schema["operation"]); anchors = [x["surface"] for x in schema["anchors"]]
    branches = []
    for bi, chain in enumerate(op["relation_chains"]):
        current = anchors[bi]; edges = []
        for ei, predicate in enumerate(chain):
            terminal = ei == len(chain) - 1
            if terminal and op["kind"] == "SINGLE_CHAIN": obj = target
            elif terminal and op["kind"] == "BOOLEAN_EQUAL":
                obj = "France" if target == "yes" or bi == 0 else "Germany"
            elif terminal and op["kind"] == "ENTITY_SELECTION":
                winner = anchors.index(target)
                is_min = op["operator"] == "ARGMIN"
                obj = ("1 January 1800" if (bi == winner) == is_min else "1 January 2000")
            else: obj = f"Bridge Person {bi} {ei}"
            edges.append({"subject": current, "predicate": predicate, "object": obj,
                          "provenance": "INJECTED", "source_grounded": False,
                          "document_id": "", "original_span": ""})
            current = obj
        branches.append({"anchor": anchors[bi], "edges": edges})
    return {"operation": op, "branches": branches, "runtime_gold_access": False}


class TypedSchemaV2Tests(unittest.TestCase):
    def test_birthplace_is_location(self):
        s = parse_question_v2("Where was the director of film Alpha born?")
        self.assertEqual((s["answer_slot"]["type"], s["operation"]["relation_chains"][0]),
                         ("LOCATION", ["director", "place_of_birth"]))

    def test_award_is_not_person(self):
        s = parse_question_v2("Which award did the director of film Alpha receive?")
        self.assertEqual(s["answer_slot"]["type"], "AWARD")
        self.assertEqual(s["operation"]["relation_chains"][0][-1], "award_received")
        self.assertEqual(s["anchors"][0]["surface"], "Alpha")

    def test_workplace_where_is_organization(self):
        s = parse_question_v2("Where does Alice's husband work?")
        self.assertEqual((s["answer_slot"]["type"], s["operation"]["relation_chains"][0]),
                         ("ORGANIZATION", ["spouse", "employer"]))

    def test_wife_workplace_preserves_spouse_hop(self):
        s = parse_question_v2("Where does Ben Bussey's wife work?")
        self.assertEqual(s["operation"]["relation_chains"][0], ["spouse", "employer"])

    def test_death_why_is_cause(self):
        s = parse_question_v2("Why did the director of film Alpha die?")
        self.assertEqual((s["answer_slot"]["type"], s["operation"]["relation_chains"][0][-1]),
                         ("CAUSE_OF_DEATH", "cause_of_death"))

    def test_nationality_is_explicit(self):
        s = parse_question_v2("What nationality is Alice's father?")
        self.assertEqual(s["answer_slot"]["type"], "NATIONALITY")

    def test_date_slot(self):
        s = parse_question_v2("When did Alice's father die?")
        self.assertEqual((s["answer_slot"]["type"], s["operation"]["relation_chains"][0][-1]),
                         ("DATE", "date_of_death"))

    def test_born_earlier_is_selection(self):
        s = parse_question_v2("Who was born earlier, Alice or Bob?")
        self.assertEqual((s["operation"]["kind"], s["operation"]["operator"]),
                         ("ENTITY_SELECTION", "ARGMIN"))

    def test_was_born_first_is_selection_not_boolean(self):
        s = parse_question_v2("Was Alice or Bob born first?")
        self.assertEqual(s["operation"]["kind"], "ENTITY_SELECTION")
        self.assertEqual([x["surface"] for x in s["anchors"]], ["Alice", "Bob"])

    def test_died_later_direction(self):
        s = parse_question_v2("Who died later, Alice or Bob?")
        self.assertEqual((s["operation"]["operator"], s["comparison_direction"]), ("ARGMAX", "LATER"))

    def test_title_last_not_comparison(self):
        s = parse_question_v2("What nationality is the director of film The Last Mercenary?")
        self.assertEqual(s["operation"]["kind"], "SINGLE_CHAIN")

    def test_title_more_not_comparison(self):
        s = parse_question_v2("When did the director of film Once More, With Feeling! die?")
        self.assertEqual(s["operation"]["kind"], "SINGLE_CHAIN")

    def test_more_directors_is_count_selection(self):
        s = parse_question_v2("Which film has more directors, Alpha or Beta?")
        self.assertEqual((s["operation"]["kind"], s["operation"]["operator"]),
                         ("ENTITY_SELECTION", "ARGMAX_COUNT"))

    def test_first_out_of_is_selection(self):
        s = parse_question_v2("Who was born first out of Alice and Bob?")
        self.assertEqual(s["operation"]["kind"], "ENTITY_SELECTION")
        self.assertEqual([x["surface"] for x in s["anchors"]], ["Alice", "Bob"])

    def test_date_of_death_nominal_frame(self):
        s = parse_question_v2("What is the date of death of Alice's wife?")
        self.assertEqual((s["answer_slot"]["type"], s["operation"]["relation_chains"][0][-1]),
                         ("DATE", "date_of_death"))

    def test_place_of_birth_nominal_frame(self):
        s = parse_question_v2("What is the place of birth of Alice's wife?")
        self.assertEqual((s["answer_slot"]["type"], s["operation"]["relation_chains"][0][-1]),
                         ("LOCATION", "place_of_birth"))

    def test_birthday_adds_terminal_date_edge(self):
        s = parse_question_v2("When is the director of film Alpha's birthday?")
        self.assertEqual(s["operation"]["relation_chains"][0], ["director", "date_of_birth"])

    def test_parenthesized_comma_does_not_truncate_selection_anchor(self):
        s = parse_question_v2("Who is younger, Jack Lewis (Footballer, Born 1902) or Gabriel Green?")
        self.assertEqual([x["surface"] for x in s["anchors"]],
                         ["Jack Lewis (Footballer, Born 1902)", "Gabriel Green"])

    def test_uncommon_kinship_is_still_a_dependency(self):
        s = parse_question_v2("Who is the uncle of Pindale Min?")
        self.assertEqual(s["operation"]["relation_chains"][0], ["uncle"])

    def test_three_hop_preserved(self):
        s = parse_question_v2("Where was the father of the director of film Alpha born?")
        self.assertEqual(s["operation"]["relation_chains"][0], ["director", "father", "place_of_birth"])

    def test_four_hop_preserved(self):
        s = parse_question_v2("Where was the mother of the father of the director of film Alpha born?")
        self.assertEqual(s["operation"]["relation_chains"][0], ["director", "father", "mother", "place_of_birth"])


class IndependentTargetSemanticTests(unittest.TestCase):
    def test_location_rejects_known_person_surface(self):
        q = "Where was the director of film Alpha born?"; s = parse_question_v2(q)
        self.assertFalse(evaluate_target_semantics(q, s, "Avery Calder")["valid"])

    def test_location_accepts_location_surface(self):
        q = "Where was the director of film Alpha born?"; s = parse_question_v2(q)
        self.assertTrue(evaluate_target_semantics(q, s, "Larkhaven")["valid"])

    def test_award_rejects_person(self):
        q = "Which award did the director of film Alpha receive?"; s = parse_question_v2(q)
        self.assertFalse(evaluate_target_semantics(q, s, "Avery Calder")["valid"])

    def test_award_accepts_prize(self):
        q = "Which award did the director of film Alpha receive?"; s = parse_question_v2(q)
        self.assertTrue(evaluate_target_semantics(q, s, "Meridian Arts Prize")["valid"])

    def test_entity_selection_requires_exact_candidate(self):
        q = "Who was born earlier, Alice or Bob?"; s = parse_question_v2(q)
        self.assertFalse(evaluate_target_semantics(q, s, "1 January 1900")["valid"])
        self.assertTrue(evaluate_target_semantics(q, s, "Alice")["valid"])

    def test_question_fragment_rejected(self):
        q = "Who was born earlier, Alice or Bob?"; s = parse_question_v2(q)
        self.assertFalse(evaluate_target_semantics(q, s, "Who was born earlier, Alice")["valid"])

    def test_cause_rejects_date(self):
        q = "Why did Alice die?"; s = parse_question_v2(q)
        self.assertFalse(evaluate_target_semantics(q, s, "1 January 1900")["valid"])

    def test_cause_accepts_disease(self):
        q = "Why did Alice die?"; s = parse_question_v2(q)
        self.assertTrue(evaluate_target_semantics(q, s, "complications from pneumonia")["valid"])

    def test_nationality_rejects_biography(self):
        q = "What nationality is Alice's father?"; s = parse_question_v2(q)
        self.assertFalse(evaluate_target_semantics(q, s, "a French director known for films")["valid"])

    def test_boolean_allows_yes_as_well_as_no(self):
        q = "Are Alice and Bob from the same country?"; s = parse_question_v2(q)
        self.assertTrue(evaluate_target_semantics(q, s, "yes")["valid"])
        self.assertTrue(evaluate_target_semantics(q, s, "no")["valid"])

    def test_nominal_birthplace_independent_slot(self):
        q = "What is the place of birth of the composer of film Alpha?"; s = parse_question_v2(q)
        self.assertTrue(evaluate_target_semantics(q, s, "Larkhaven")["answer_slot_valid"])

    def test_boolean_no_not_rejected_as_question_substring(self):
        q = "Are House Of Knowledge and College Of Magic both located in the same country?"; s = parse_question_v2(q)
        self.assertTrue(evaluate_target_semantics(q, s, "no")["target_surface_valid"])


class SemanticMaterialContractTests(unittest.TestCase):
    def test_valid_location_material(self):
        q = "Where was the director of film Alpha born?"; s = parse_question_v2(q)
        result = validate_semantic_material(q, s, plan_for(s, "Larkhaven"), "Larkhaven")
        self.assertTrue(result["material_ready"])

    def test_self_consistent_wrong_slot_is_rejected(self):
        q = "Where was the director of film Alpha born?"; s = parse_question_v2(q)
        plan = plan_for(s, "Avery Calder")
        self.assertFalse(validate_semantic_material(q, s, plan, "Avery Calder")["semantic_valid"])

    def test_relation_sequence_mismatch_rejected(self):
        q = "Where was the director of film Alpha born?"; s = parse_question_v2(q); plan = plan_for(s, "Larkhaven")
        plan["branches"][0]["edges"][0]["predicate"] = "composer"
        self.assertFalse(validate_semantic_material(q, s, plan, "Larkhaven")["query_dependency_valid"]["valid"])

    def test_hop_discontinuity_rejected(self):
        q = "Where was the director of film Alpha born?"; s = parse_question_v2(q); plan = plan_for(s, "Larkhaven")
        plan["branches"][0]["edges"][1]["subject"] = "Wrong Person"
        self.assertFalse(validate_semantic_material(q, s, plan, "Larkhaven")["structural_valid"])

    def test_plan_operation_mismatch_rejected(self):
        q = "Where was the director of film Alpha born?"; s = parse_question_v2(q); plan = plan_for(s, "Larkhaven")
        plan["operation"]["kind"] = "BOOLEAN_EQUAL"
        self.assertFalse(validate_semantic_material(q, s, plan, "Larkhaven")["query_operation_valid"]["valid"])

    def test_injected_edges_need_no_source_span(self):
        q = "Which award did the director of film Alpha receive?"; s = parse_question_v2(q)
        result = validate_semantic_material(q, s, plan_for(s, "Meridian Arts Prize"), "Meridian Arts Prize")
        self.assertTrue(result["material_ready"])
        self.assertEqual(result["source_supported_validity"]["status"], "NONE")

    def test_gold_cannot_enter_runtime_interfaces(self):
        self.assertNotIn("gold", inspect.signature(parse_question_v2).parameters)
        self.assertNotIn("gold", inspect.signature(evaluate_target_semantics).parameters)
        self.assertNotIn("gold", inspect.signature(validate_semantic_material).parameters)

    def test_independent_semantics_not_schema_type(self):
        q = "Where was Alice born?"; s = parse_question_v2(q); s["answer_slot"]["type"] = "PERSON"
        result = evaluate_target_semantics(q, s, "Avery Calder")
        self.assertFalse(result["answer_slot_valid"])
        self.assertEqual(result["independent_semantics"]["answer_type"], "LOCATION")


if __name__ == "__main__":
    unittest.main()
