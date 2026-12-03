from __future__ import annotations

import json
from pathlib import Path
import unittest

from .evidence import ObservableEvidenceResolver
from .generator import generate
from .parser import parse_v62
from .validator import validate


class V62Tests(unittest.TestCase):
    def test_date_question_repairs_entity_projection(self):
        ir, _ = parse_v62("What is the date of death of the director of film The Man Who Loved Redheads?")
        self.assertEqual(ir.projection.answer_type, "DATE")
        self.assertEqual(ir.variables[-1].value_type, "DATE")

    def test_title_who_is_not_clause_boundary(self):
        ir, _ = parse_v62("What is the date of death of the director of film The Man Who Loved Redheads?")
        self.assertEqual(ir.anchors[0].surface, "The Man Who Loved Redheads")

    def test_title_and_is_preserved(self):
        ir, _ = parse_v62("What is the place of birth of the director of film Daphne And The Diplomat?")
        self.assertEqual(ir.anchors[0].surface, "Daphne And The Diplomat")

    def test_study_not_in_anchor(self):
        ir, _ = parse_v62("Where did the director of film Charlie Bubbles study?")
        self.assertEqual(ir.anchors[0].surface, "Charlie Bubbles")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["director", "educated_at"])

    def test_burial_chain_is_complete(self):
        ir, _ = parse_v62("Where was the place of burial of the performer of song Treat Me Nice?")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["performer", "place_of_burial"])

    def test_projection_written_to_reference_outcome(self):
        ir, _ = parse_v62("What is the place of birth of the director of film Daphne And The Diplomat?")
        resolver = ObservableEvidenceResolver([
            {"title": "Daphne And The Diplomat", "text": "The film was directed by John Smith and starring Jane Roe."},
            {"title": "John Smith", "text": "John Smith was born in Bristol."},
        ])
        result = resolver.execute(ir)
        self.assertEqual(result["outcome"], "Bristol")
        self.assertEqual(result["status"], "REFERENCE_CONFIRMED")

    def test_director_span_stops_before_starring(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Film", "text": "It was directed by William Beaudine and starring Will Hay."}
        ])
        result = resolver.resolve("Example Film", "director")
        self.assertEqual(result.value, "William Beaudine")

    def test_director_span_stops_before_produced(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Film", "text": "It was directed by Per Fly and produced by Ib Tardini."}
        ])
        self.assertEqual(resolver.resolve("Example Film", "director").value, "Per Fly")

    def test_life_range_roles_are_not_swapped(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Person", "text": "Example Person (1901–1978) was a writer."}
        ])
        self.assertEqual(resolver.resolve("Example Person", "date_of_birth").value, "1901")
        self.assertEqual(resolver.resolve("Example Person", "date_of_death").value, "1978")

    def test_non_country_role_word_is_rejected(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Person", "text": "Example Person was a former director and actor."}
        ])
        self.assertIsNone(resolver.resolve("Example Person", "country").value)

    def test_multivalue_role_is_ambiguous(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Example Film", "text": "The film was directed by Alice Able. It was also directed by Bob Baker."}
        ])
        result = resolver.resolve("Example Film", "director")
        self.assertIsNone(result.value)
        self.assertEqual(result.status, "AMBIGUOUS")

    def test_spouse_then_death_date(self):
        ir, _ = parse_v62("What is the date of death of Caroline Alice Elgar's husband?")
        resolver = ObservableEvidenceResolver([
            {"title": "Caroline Alice Elgar", "text": "Her husband was Edward Elgar."},
            {"title": "Edward Elgar", "text": "Edward Elgar (1857–1934) was a composer."},
        ])
        result = resolver.execute(ir)
        self.assertEqual(result["outcome"], "1934")

    def test_material_target_is_independently_executable(self):
        ir, _ = parse_v62("What is the date of death of the director of film The Man Who Loved Redheads?")
        plan = generate(ir, "test", None, "QUESTION_ONLY")
        result = validate(ir, plan)
        self.assertTrue(result["hard_pass"], result)
        self.assertEqual(result["semantic_dimensions"]["QUESTION_ANSWER_TYPE_ALIGNMENT"], "PASS")

    def test_child_relation_is_not_dropped_after_director(self):
        ir, _ = parse_v62("Who is the child of the director of film Sajoni Aamar Sohag?")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["director", "child"])

    def test_husband_die_projects_date(self):
        ir, _ = parse_v62("When did Katalin Bánffy's husband die?")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["spouse", "date_of_death"])
        self.assertEqual(ir.projection.answer_type, "DATE")

    def test_son_pattern_does_not_match_grandson(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Tancred Ibsen", "text": "He was the son of Sigurd Ibsen, and the grandson of Henrik Ibsen."}
        ])
        self.assertEqual(resolver.resolve("Tancred Ibsen", "father").value, "Sigurd Ibsen")

    def test_explicit_nationality_beats_work_location(self):
        resolver = ObservableEvidenceResolver([
            {"title": "Walerian Borowczyk", "text": "He was an internationally known Polish film director. He worked mainly in France."}
        ])
        self.assertEqual(resolver.resolve("Walerian Borowczyk", "country").value, "Poland")

    def test_where_husband_died_projects_place(self):
        ir, _ = parse_v62("Where did Mary Plummer's husband die?")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["spouse", "place_of_death"])
        self.assertEqual(ir.projection.answer_type, "LOCATION")

    def test_where_mother_born_terminal_is_birthplace(self):
        ir, trace = parse_v62("Where was the mother of John Sanford (Governor) born?")
        self.assertEqual(ir.relation_atoms[-1].predicate, "place_of_birth", trace)

    def test_husband_study_terminal_is_education(self):
        ir, _ = parse_v62("Where did Tamie Fraser's husband study at?")
        self.assertEqual([x.predicate for x in ir.relation_atoms], ["spouse", "educated_at"])

    def test_born_nationality_beats_based_location(self):
        resolver = ObservableEvidenceResolver([
            {"title": "David Noel Bourke", "text": "He is a Denmark-based, Irish-born independent filmmaker."}
        ])
        self.assertEqual(resolver.resolve("David Noel Bourke", "country").value, "Ireland")


def run(output: Path) -> dict:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(V62Tests)
    result = unittest.TestResult(); suite.run(result)
    payload = {
        "tests_run": result.testsRun,
        "passed": result.testsRun - len(result.failures) - len(result.errors),
        "failures": [{"test": str(t), "traceback": tb} for t, tb in result.failures],
        "errors": [{"test": str(t), "traceback": tb} for t, tb in result.errors],
        "success": result.wasSuccessful(),
        "gold_access": False,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args(); raise SystemExit(0 if run(args.output)["success"] else 1)

