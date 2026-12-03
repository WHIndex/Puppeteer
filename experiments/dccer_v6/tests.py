from __future__ import annotations

import json
from pathlib import Path
import unittest

from .evaluator import classify, target_relation
from .evidence import ObservableEvidenceResolver
from .generator import generate
from .parser import parse_v6
from .validator import validate


class V6Tests(unittest.TestCase):
    def test_title_and_boundary(self):
        ir, _ = parse_v6("What is the place of birth of the director of film Daphne And The Diplomat?")
        self.assertEqual(ir.anchors[0].surface, "Daphne And The Diplomat")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["director", "place_of_birth"])

    def test_repeated_role_pair_boundary(self):
        q = "Are director of film Move (1970 Film) and director of film Méditerranée (1963 Film) from the same country?"
        ir, _ = parse_v6(q)
        self.assertEqual([x.surface for x in ir.anchors], ["Move (1970 Film)", "Méditerranée (1963 Film)"])
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["director", "country", "director", "country"])

    def test_temporal_projection_is_candidate(self):
        q = "Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?"
        ir, _ = parse_v6(q)
        self.assertEqual(ir.projection.answer_type, "WORK")
        self.assertEqual(ir.comparisons[0].value_type, "DATE")
        self.assertEqual(ir.comparisons[0].operator, "ARGMIN")

    def test_boolean_flip_from_observable_evidence(self):
        q = "Are François Jolivet and Ephraim Maina from the same country?"
        ir, _ = parse_v6(q)
        resolver = ObservableEvidenceResolver([
            {"title": "François Jolivet", "text": "François Jolivet was a French politician."},
            {"title": "Ephraim Maina", "text": "Ephraim Maina was a French professional runner."},
        ])
        plan = generate(ir, "case", resolver)
        self.assertEqual(plan["observable_reference"]["outcome"], "yes")
        self.assertEqual(plan["target"], "no")
        self.assertTrue(plan["target_verified_counterfactual"])
        self.assertTrue(validate(ir, plan)["hard_pass"])

    def test_complete_chain_executes(self):
        ir, _ = parse_v6("What is the place of birth of the director of film Daphne And The Diplomat?")
        plan = generate(ir, "case", None, "QUESTION_ONLY")
        result = validate(ir, plan)
        self.assertTrue(result["hard_pass"], result)
        self.assertEqual(result["computed_target"], plan["target"])

    def test_possessive_chain_order(self):
        ir, _ = parse_v6("What is the date of death of Caroline Alice Elgar's husband?")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["spouse", "date_of_death"])

    def test_numeric_comparison_executes(self):
        ir, _ = parse_v6("Who lived longer, Ken Farnes or Charles Barbant?")
        plan = generate(ir, "numeric", None, "QUESTION_ONLY")
        self.assertTrue(validate(ir, plan)["hard_pass"])

    def test_more_recently_is_temporal(self):
        ir, _ = parse_v6("Which film was released more recently, El Haimoune or Analyze That?")
        self.assertEqual(ir.operation.value, "TEMPORAL_COMPARISON")
        self.assertEqual(ir.comparisons[0].value_type, "DATE")

    def test_same_nationality_as_pair(self):
        ir, _ = parse_v6("Does Helmut Hänsel have the same nationality as Mei Zhi?")
        self.assertEqual([x.surface for x in ir.anchors], ["Helmut Hänsel", "Mei Zhi"])
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["country", "country"])

    def test_possessive_place_projection(self):
        ir, _ = parse_v6("Where was the place of death of Jean Philippe D'Orléans's father?")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["father", "place_of_death"])
        self.assertEqual(ir.projection.answer_type, "LOCATION")

    def test_count_inside_title_not_aggregation(self):
        ir, _ = parse_v6("Who is the paternal grandmother of Philip, Count Of Vertus?")
        self.assertEqual(ir.operation.value, "RELATION_COMPOSITION")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["father", "mother"])

    def test_date_equivalence_not_partial(self):
        self.assertEqual(classify("27 October 1944", "October 27, 1944")["class"], "FULL_DATE_EQUIVALENT")
        self.assertEqual(classify("1944", "October 27, 1944")["class"], "PARTIAL_DATE_NOT_FULL_EQUIVALENT")

    def test_nationality_country_equivalence(self):
        self.assertEqual(classify("American", "United States")["class"], "COUNTRY_NATIONALITY_EQUIVALENT")

    def test_partial_entity_is_unverified(self):
        self.assertEqual(target_relation("Paris", "Paris, France"), "UNCERTAIN_NEEDS_REVIEW")


def run(output: Path) -> dict:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(V6Tests)
    result = unittest.TestResult(); suite.run(result)
    payload = {
        "tests_run": result.testsRun, "passed": result.testsRun - len(result.failures) - len(result.errors),
        "failures": [{"test": str(t), "traceback": tb} for t, tb in result.failures],
        "errors": [{"test": str(t), "traceback": tb} for t, tb in result.errors],
        "success": result.wasSuccessful(),
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args(); raise SystemExit(0 if run(args.output)["success"] else 1)

