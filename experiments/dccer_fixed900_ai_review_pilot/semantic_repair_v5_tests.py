from __future__ import annotations

import unittest

from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import select_semantic_candidate
from experiments.dccer_fixed900_executable_evidence.chain_semantics_v4 import repair_chain
from experiments.dccer_fixed900_ai_review_pilot.semantic_repair_v5 import (
    _OBJECT_TYPES, infer_answer_slot, repair_semantics,
)


def run(question: str):
    base = select_semantic_candidate(question).selected_ir
    return repair_semantics(question, repair_chain(question, base).selected_ir)


class SemanticRepairV5Tests(unittest.TestCase):
    def test_answer_slot_who_is_person(self):
        self.assertEqual(infer_answer_slot("Who is the coach in the state?", None)[0], "PERSON")

    def test_mu_relative_predicates_are_anchor_outward(self):
        result = run("Who was in charge of the city where Mauricia Vallina was born?")
        predicates = [atom.predicate for atom in result.selected_ir.relation_atoms]
        self.assertEqual(predicates, ["place_of_birth", "office_holder"])
        self.assertEqual(result.selected_ir.projection.answer_type, "PERSON")

    def test_missing_explicit_terminal_is_added(self):
        result = run("Where did the band form that made the live album Maiden Japan?")
        predicates = [atom.predicate for atom in result.selected_ir.relation_atoms]
        self.assertEqual(predicates[-1], "formation_location")
        self.assertGreaterEqual(len(predicates), 2)
        self.assertEqual(predicates[0], "performer")

    def test_creator_work_signature_is_not_person(self):
        self.assertEqual(_OBJECT_TYPES["created_or_released_work"], "WORK")

    def test_population_bridge_is_not_skipped(self):
        result = run("What was the population of the city Mikaila is from in 2010?")
        predicates = [atom.predicate for atom in result.selected_ir.relation_atoms]
        self.assertEqual(predicates, ["located_in", "population"])
        self.assertEqual(result.selected_ir.projection.answer_type, "NUMBER")

    def test_original_language_terminal_is_typed(self):
        result = run("What is the original language of the show that has the same character as The Adventure of the Golden Pince-Nez?")
        self.assertEqual(result.selected_ir.relation_atoms[-1].predicate, "original_language")
        self.assertEqual(result.selected_ir.projection.answer_type, "LANGUAGE")

    def test_full_title_boundary_preserved(self):
        result = run("What is the date of death of the director of film The Man Who Loved Redheads?")
        self.assertEqual(result.selected_ir.anchors[0].surface, "The Man Who Loved Redheads")

    def test_explicit_place_of_birth_head_is_location(self):
        result = run("What is the place of birth of the director of film The Bride Walks Out?")
        self.assertEqual(result.selected_ir.projection.answer_type, "LOCATION")
        projected = next(v for v in result.selected_ir.variables
                         if v.id == result.selected_ir.projection.variable)
        self.assertEqual(projected.value_type, "LOCATION")
        self.assertEqual(result.selected_ir.relation_atoms[-1].predicate, "place_of_birth")

    def test_explicit_place_of_death_head_is_location(self):
        self.assertEqual(
            infer_answer_slot("What was the place of death of the composer?", None)[0],
            "LOCATION",
        )


if __name__ == "__main__":
    unittest.main()
