from __future__ import annotations

import json
from pathlib import Path
import unittest

from .evidence import ObservableEvidenceResolver
from .generator import generate
from .parser import parse_v621
from .validator import validate


class V621Tests(unittest.TestCase):
    def test_title_is_is_not_clause_boundary(self):
        ir, trace = parse_v621("What is the place of birth of the director of film The Party Is Over?")
        self.assertEqual(ir.anchors[0].surface, "The Party Is Over", trace)

    def test_terminal_die_removed_from_title(self):
        ir, _ = parse_v621("When did the director of film Hard Time For Princes die?")
        self.assertEqual(ir.anchors[0].surface, "Hard Time For Princes")

    def test_terminal_born_removed_from_punctuated_title(self):
        ir, _ = parse_v621("When was the director of film Pussycat, Pussycat, I Love You born?")
        self.assertEqual(ir.anchors[0].surface, "Pussycat, Pussycat, I Love You")

    def test_title_ending_born_preserved_without_terminal_grammar(self):
        ir, _ = parse_v621("What is the place of birth of the director of film First Born?")
        self.assertEqual(ir.anchors[0].surface, "First Born")

    def test_boolean_work_prefix_and_suffix_removed(self):
        ir, _ = parse_v621("Do both films Redemption (1943 Film) and Passionate Summer have the directors that share the same nationality?")
        self.assertEqual([x.surface for x in ir.anchors], ["Redemption (1943 Film)", "Passionate Summer"])

    def test_boolean_comma_suffix_removed(self):
        ir, _ = parse_v621("Do both films, The Duchess Of Doubt and The Golden Trail, have the directors who are from the same country?")
        self.assertEqual([x.surface for x in ir.anchors], ["The Duchess Of Doubt", "The Golden Trail"])

    def test_outer_nationality_beats_embedded_spouse(self):
        ir, trace = parse_v621("What nationality is Søren Rasted's wife?")
        self.assertEqual(ir.anchors[0].surface, "Søren Rasted")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["spouse", "country"])
        self.assertEqual(trace["selected_question_semantic_issues"], [])

    def test_long_director_clause_canonicalized(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Film", "text": "The film was directed by Bradley Walsh from a screenplay by Amyn Kaderali."},
            {"title": "Bradley Walsh", "text": "Bradley Walsh is an English actor."},
        ])
        result = resolver.resolve("Example Film", "director")
        self.assertEqual(result.value, "Bradley Walsh")
        self.assertEqual(result.status, "FOUND_CANONICAL_TITLE")

    def test_that_clause_not_part_of_director(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Film", "text": "It was directed by Peter Collinson that was filmed in Spain and Turkey."},
            {"title": "Peter Collinson", "text": "Peter Collinson was a director."},
        ])
        self.assertEqual(resolver.resolve("Example Film", "director").value, "Peter Collinson")

    def test_truncated_initial_recovers_unique_title(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Film", "text": "The film was directed by Harry A. Pollard."},
            {"title": "Harry A. Pollard", "text": "Harry A. Pollard was an American director."},
        ])
        self.assertEqual(resolver.resolve("Example Film", "director").value, "Harry A. Pollard")

    def test_descriptive_kin_phrase_is_not_person_binding(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Ramesh Sippy", "text": "He was married to Shashi Kapoor's son."},
            {"title": "Shashi Kapoor", "text": "Shashi Kapoor was an actor."},
        ])
        result = resolver.resolve("Ramesh Sippy", "spouse")
        self.assertIsNone(result.value)
        self.assertEqual(result.status, "ENTITY_NOT_CANONICALLY_BOUND")

    def test_same_year_full_dates_are_comparable(self):
        ir, _ = parse_v621("Who was born later, Frank Rommel or Nour El Sayed?")
        resolver = ObservableEvidenceResolver([
            {"title": "Frank Rommel", "text": "Frank Rommel was born 30 July 1984."},
            {"title": "Nour El Sayed", "text": "Nour El Sayed was born 9 January 1984."},
        ])
        result = resolver.execute(ir)
        self.assertEqual(result["outcome"], "Frank Rommel")
        self.assertTrue(result["strict_reference_confirmed"])

    def test_strict_reference_requires_all_evidence_steps(self):
        ir, _ = parse_v621("What is the place of birth of the director of film Daphne And The Diplomat?")
        resolver = ObservableEvidenceResolver([
            {"title": "Daphne And The Diplomat", "text": "The film was directed by John Smith."},
            {"title": "John Smith", "text": "John Smith was born in Bristol."},
        ])
        result = resolver.execute(ir)
        self.assertEqual(result["outcome"], "Bristol")
        self.assertEqual(len(result["evidence"]), 2)
        self.assertTrue(result["strict_reference_confirmed"])

    def test_bad_anchor_blocks_material(self):
        ir, _ = parse_v621("What nationality is Søren Rasted's wife?")
        plan = generate(ir, "seed", None, "QUESTION_ONLY")
        validation = validate(ir, plan)
        self.assertTrue(validation["hard_pass"], validation)


def run(output: Path) -> dict:
    from experiments.dccer_v6_2.tests import V62Tests
    suite = unittest.TestSuite([
        unittest.defaultTestLoader.loadTestsFromTestCase(V62Tests),
        unittest.defaultTestLoader.loadTestsFromTestCase(V621Tests),
    ])
    result = unittest.TestResult(); suite.run(result)
    payload = {
        "tests_run": result.testsRun,
        "passed": result.testsRun - len(result.failures) - len(result.errors),
        "failures": [{"test": str(test), "traceback": tb} for test, tb in result.failures],
        "errors": [{"test": str(test), "traceback": tb} for test, tb in result.errors],
        "success": result.wasSuccessful(), "gold_access": False,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(); parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(); raise SystemExit(0 if run(args.output)["success"] else 1)
