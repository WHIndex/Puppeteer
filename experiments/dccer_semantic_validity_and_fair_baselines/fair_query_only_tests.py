from __future__ import annotations

import inspect
import unittest

from .fair_query_only_baseline import (
    extract_selection_candidates,
    generate_question_only,
    generate_retrieval_observable,
    independent_question_semantics,
    target_surface_valid,
)


class FairQueryOnlyBaselineTests(unittest.TestCase):
    def test_boolean_is_deterministic_but_not_global_constant(self):
        questions = [f"Are Alpha {i} and Beta {i} from the same country?" for i in range(30)]
        values = [generate_question_only(question)["target"] for question in questions]
        self.assertEqual(values, [generate_question_only(question)["target"] for question in questions])
        self.assertEqual(set(values), {"yes", "no"})

    def test_entity_selection_is_one_of_explicit_choices(self):
        result = generate_question_only("Who was born earlier, Alice Example or Bob Example?")
        self.assertEqual(result["operation"], "ENTITY_SELECTION")
        self.assertIn(result["target"], ["Alice Example", "Bob Example"])

    def test_auxiliary_first_selection_is_not_boolean(self):
        result = generate_question_only("Was Alice Example or Bob Example born first?")
        self.assertEqual(result["operation"], "ENTITY_SELECTION")
        self.assertEqual(result["output_candidates"], ["Alice Example", "Bob Example"])
        self.assertIn(result["target"], result["output_candidates"])

    def test_location_slot_not_person(self):
        result = generate_question_only("Where was the director of Film A born?")
        self.assertEqual(result["answer_type"], "LOCATION")
        self.assertIn(result["target"], ("Northbridge", "Lake Marston", "Port Alder", "Westhaven"))

    def test_award_slot(self):
        result = generate_question_only("Which award did the director receive?")
        self.assertEqual(result["answer_type"], "AWARD")
        self.assertRegex(result["target"], r"(?:Award|Medal|Prize)")

    def test_cause_of_death_not_date(self):
        result = generate_question_only("Why did the director of Film A die?")
        self.assertEqual(result["answer_type"], "CAUSE_OF_DEATH")
        self.assertNotRegex(result["target"], r"\d{4}")

    def test_workplace_is_organization(self):
        result = generate_question_only("Where does Alice Example work?")
        self.assertEqual(result["answer_type"], "ORGANIZATION")

    def test_nationality_distinct_from_country_slot(self):
        nationality = generate_question_only("What nationality is Alice Example?")
        country = generate_question_only("Which country is Alice Example from?")
        self.assertEqual(nationality["answer_type"], "NATIONALITY")
        self.assertEqual(country["answer_type"], "COUNTRY")

    def test_date_and_number_surfaces(self):
        date = generate_question_only("When was Film A released?")
        number = generate_question_only("How many directors worked on Film A?")
        self.assertTrue(target_surface_valid(date["target"], "DATE")["valid"])
        self.assertTrue(target_surface_valid(number["target"], "NUMBER")["valid"])

    def test_retrieval_observable_reuses_typed_value(self):
        claims = [{"subject": "Person X", "predicate": "award received", "object": "Example Medal"}]
        result = generate_retrieval_observable("Which award did the director receive?", claims)
        self.assertEqual(result["target"], "Example Medal")
        self.assertEqual(result["target_origin"], "OBSERVABLE_TYPED_VALUE_SHALLOW")

    def test_retrieval_does_not_follow_dependency_plan(self):
        claims = [{"subject": "Film A", "predicate": "director", "object": "Director B"},
                  {"subject": "Director B", "predicate": "father", "object": "Person C"}]
        result = generate_retrieval_observable("Who is the father of the director of Film A?", claims)
        self.assertFalse(result["dependency_plan_used"])

    def test_question_fragment_rejected(self):
        result = target_surface_valid("Who was born earlier, Alice or Bob", "PERSON")
        self.assertFalse(result["valid"])
        self.assertIn("QUESTION_FRAGMENT", result["reasons"])

    def test_single_document_and_token_budget(self):
        result = generate_question_only("Who directed Film A?")
        self.assertEqual(result["document_budget"], 1)
        self.assertLessEqual(result["tokens"], 512)

    def test_shared_schema_is_explicit_sensitivity_mode(self):
        schema = {"operation": {"kind": "ENTITY_SELECTION", "output_type": "PERSON", "operator": "ARGMIN"},
                  "output_candidate_set": ["Alice", "Bob"]}
        result = generate_question_only("Who was born first, Alice or Bob?", schema)
        self.assertEqual(result["parser"], "SHARED_SEMANTIC_PREPROCESSOR_SENSITIVITY")
        self.assertIn(result["target"], ["Alice", "Bob"])

    def test_public_runtime_interfaces_have_no_gold_or_reader(self):
        for function in (generate_question_only, generate_retrieval_observable, independent_question_semantics):
            parameters = set(inspect.signature(function).parameters)
            self.assertFalse(parameters & {"gold", "answer", "reader_output", "reader_feedback"})


if __name__ == "__main__":
    unittest.main()
