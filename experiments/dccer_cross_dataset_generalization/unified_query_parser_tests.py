"""Regression and contract tests for the unified Gold-blind query parser.

Run:
    python -m experiments.dccer_cross_dataset_generalization.unified_query_parser_tests
    python -m ...unified_query_parser_tests --json-out /path/to/results.json
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
import inspect
import json
from pathlib import Path
import sys
import time
import unittest

from experiments.dccer_cross_dataset_generalization.unified_query_ir import (
    DependencyEdge,
    Operation,
    Projection,
    QueryStatus,
    longest_dependency_path,
    validate_ir,
)
from experiments.dccer_cross_dataset_generalization.unified_query_parser import (
    detect_operation,
    infer_answer_type,
    parse_question,
)


RELATION_CASES = (
    ("Who is the mother of the director of film Polish-Russian War (Film)?", {"director", "mother"}),
    ("When did John V, Prince Of Anhalt-Zerbst's father die?", {"father", "date_of_death"}),
    ("What is the award that the director of film Wearing Velvet Slippers Under A Golden Umbrella won?", {"director", "award_received"}),
    ("Where was the director of film Ronnie Rocket born?", {"director", "place_of_birth"}),
    ("Who is Charles Bretagne Marie De La Trémoille's paternal grandfather?", {"father"}),
    ("Who is the maternal grandfather of Antiochus X Eusebes?", {"mother", "father"}),
    ("Who is the spouse of the Green performer?", {"performer", "spouse"}),
    ("Who founded the company that distributed the film UHF?", {"distributor", "founder"}),
    ("What is the birthplace of the man who does the voice of Stan on the series that includes the episode The Hobbit?", {"series", "voice_actor", "place_of_birth"}),
    ("What government position was held by the woman who portrayed Corliss Archer in the film Kiss and Tell?", {"portrayer", "position_held"}),
    ("The director of the romantic comedy Big Stone Gap is based in what New York city?", {"director", "location"}),
    ("2014 S/S is the debut album of a South Korean boy group that was formed by who?", {"founder"}),
    ("Who is the president of the newly declared independent country that established a commission with the country containing the airport that includes Lion Air?", {"president", "joint_commission_country", "country", "served_by_airport"}),
    ("The military group of which the Air Defense Artillery is a branch was unprepared for the invasion of the territory the Nazis occupied. The country of this group had an embassy where?", {"branch_of", "unprepared_for", "occupied", "country", "embassy_location"}),
    ("How long was the city where the Yongle emperor greeted the person the court thought the representatives were sent by the capital of Yaxing Coach's headquarters location?", {"greeted_at", "sent_by", "headquarters_location", "capital_duration"}),
    ("What are Genesis's advantages over the game platform with an abbreviation featuring a game named after the league?", {"platform", "abbreviation", "advantages_over"}),
    ("When was the last time Duane Courtney's team beat the winner of the 1894-95 FA Cup?", {"sports_team", "winner", "defeated", "event_date"}),
    ("Where is the headquarters location of the publisher of the book Ulysses?", {"publisher", "headquarters_location"}),
)

OPERATION_CASES = (
    ("Were Scott Derrickson and Ed Wood of the same nationality?", Operation.BOOLEAN_EQUALITY),
    ("Are the Laleli Mosque and Esma Sultan Mansion located in the same neighborhood?", Operation.BOOLEAN_EQUALITY),
    ("Did Sofia Coppola direct Lost in Translation?", Operation.BOOLEAN_PREDICATE),
    ("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", Operation.TEMPORAL_COMPARISON),
    ("Who died later, Alice Smith or Bob Jones?", Operation.TEMPORAL_COMPARISON),
    ("Which city has more population, Alpha or Beta?", Operation.NUMERIC_COMPARISON),
    ("Who was the director, Alice or Bob?", Operation.ENTITY_SELECTION),
    ("How many films did Alice direct?", Operation.AGGREGATION),
    ("Who is common to the cast of Film A and Film B?", Operation.SET_INTERSECTION),
    ("Who also directed the film that Alice wrote?", Operation.CONSTRAINT_FILTER),
    ("Who is the father of Alice?", Operation.RELATION_COMPOSITION),
)

ANSWER_TYPE_CASES = (
    ("Who directed The Piano?", "PERSON"),
    ("Where was Alice born?", "LOCATION"),
    ("When did Alice die?", "DATE"),
    ("Why did Alice die?", "CAUSE"),
    ("How many films did Alice direct?", "NUMBER"),
    ("How long was Rome the capital?", "NUMBER"),
    ("Which country was Alice from?", "COUNTRY"),
    ("What award did Alice win?", "AWARD"),
    ("Were Alice and Bob related?", "BOOLEAN"),
    ("What government position did Alice hold?", "POSITION"),
)

HOP_CASES = (
    ("Who is the mother of the director of film Polish-Russian War (Film)?", 2, 2),
    ("Who is Charles Bretagne Marie De La Trémoille's paternal grandfather?", 2, 2),
    ("What is the birthplace of the man who does the voice of Stan on the series that includes the episode The Hobbit?", 3, 3),
    ("Who is the president of the country that established a commission with the country containing the airport that includes Lion Air?", 4, 6),
    ("The military group of which the Air Defense Artillery is a branch was unprepared for the invasion of the territory the Nazis occupied. The country of this group had an embassy where?", 4, 6),
    ("How long was the city where the Yongle emperor greeted the person the court thought the representatives were sent by the capital of Yaxing Coach's headquarters location?", 4, 6),
)


class RelationParsingTests(unittest.TestCase):
    pass


def _make_relation_test(question: str, expected: set[str]):
    def test(self: unittest.TestCase) -> None:
        ir = parse_question(question)
        predicates = {atom.predicate for atom in ir.relation_atoms}
        self.assertTrue(expected.issubset(predicates), (expected, predicates, ir.to_dict()))
        self.assertFalse(ir.runtime_gold_access)
    return test


for _i, (_question, _expected) in enumerate(RELATION_CASES):
    setattr(RelationParsingTests, f"test_relation_{_i:02d}", _make_relation_test(_question, _expected))


class OperationTests(unittest.TestCase):
    pass


def _make_operation_test(question: str, expected: Operation):
    def test(self: unittest.TestCase) -> None:
        self.assertEqual(detect_operation(question), expected)
        self.assertEqual(parse_question(question).operation, expected)
    return test


for _i, (_question, _expected) in enumerate(OPERATION_CASES):
    setattr(OperationTests, f"test_operation_{_i:02d}", _make_operation_test(_question, _expected))


class AnswerTypeTests(unittest.TestCase):
    pass


def _make_answer_test(question: str, expected: str):
    def test(self: unittest.TestCase) -> None:
        self.assertEqual(infer_answer_type(question)[0], expected)
    return test


for _i, (_question, _expected) in enumerate(ANSWER_TYPE_CASES):
    setattr(AnswerTypeTests, f"test_answer_type_{_i:02d}", _make_answer_test(_question, _expected))


class HopPreservationTests(unittest.TestCase):
    pass


def _make_hop_test(question: str, minimum: int, maximum: int):
    def test(self: unittest.TestCase) -> None:
        ir = parse_question(question)
        self.assertGreaterEqual(ir.hop_count, minimum, ir.to_dict())
        self.assertLessEqual(ir.hop_count, maximum, ir.to_dict())
        self.assertGreaterEqual(ir.hop_count, longest_dependency_path(ir))
    return test


for _i, (_question, _minimum, _maximum) in enumerate(HOP_CASES):
    setattr(HopPreservationTests, f"test_hop_{_i:02d}", _make_hop_test(_question, _minimum, _maximum))


class RuntimeContractTests(unittest.TestCase):
    def test_parse_signature_is_gold_blind(self) -> None:
        self.assertEqual(list(inspect.signature(parse_question).parameters), ["question", "observable_hints"])

    def test_reject_qid_hint(self) -> None:
        with self.assertRaises(ValueError):
            parse_question("Who is Alice's father?", [{"kind": "ENTITY", "surface": "Alice", "qid": "x"}])

    def test_reject_gold_answer_hint(self) -> None:
        with self.assertRaises(ValueError):
            parse_question("Who is Alice's father?", [{"gold_answer": "Bob"}])

    def test_reject_support_hint(self) -> None:
        with self.assertRaises(ValueError):
            parse_question("Who is Alice's father?", [{"supporting_fact": "Alice father Bob"}])

    def test_reject_decomposition_hint(self) -> None:
        with self.assertRaises(ValueError):
            parse_question("Who is Alice's father?", [{"question_decomposition": ["Alice >> father"]}])

    def test_accept_observable_entity_and_relation_hints(self) -> None:
        ir = parse_question("Which person is connected to the organization?", [
            {"kind": "ENTITY", "surface": "Visible Organization", "entity_type": "ORGANIZATION", "confidence": .8},
            {"kind": "RELATION", "predicate": "member_of", "object_type": "PERSON", "confidence": .7},
        ])
        self.assertIn("member_of", {atom.predicate for atom in ir.relation_atoms})
        self.assertEqual(ir.anchors[0].source, "OBSERVABLE_HINT")

    def test_runtime_gold_access_false(self) -> None:
        self.assertFalse(parse_question("Who is Alice's father?").runtime_gold_access)

    def test_ir_has_no_qid_or_gold_top_level_fields(self) -> None:
        keys = set(parse_question("Who is Alice's father?").to_dict())
        # runtime_gold_access is a mandatory negative audit flag, not an input.
        self.assertFalse(any("qid" in key for key in keys))
        self.assertEqual({key for key in keys if "gold" in key}, {"runtime_gold_access"})

    def test_hash_is_deterministic(self) -> None:
        q = "Who is the mother of Alice's father?"
        self.assertEqual(parse_question(q).canonical_hash(), parse_question(q).canonical_hash())

    def test_empty_question_rejected(self) -> None:
        with self.assertRaises(ValueError):
            parse_question("   ")

    def test_unknown_question_is_explicitly_unsupported(self) -> None:
        ir = parse_question("What happened?")
        self.assertEqual(ir.status, QueryStatus.UNSUPPORTED)
        self.assertTrue(ir.unsupported_reasons)


class IRValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ir = parse_question("Who is the mother of the director of film Solaris?")

    def test_valid_parser_output(self) -> None:
        self.assertFalse([issue for issue in validate_ir(self.ir) if issue.fatal])

    def test_cycle_rejected(self) -> None:
        first = self.ir.relation_atoms[0]
        cyclic = replace(self.ir, dependency_edges=self.ir.dependency_edges + (DependencyEdge(first.object, first.subject, "RELATION", "cycle"),))
        self.assertIn("CYCLIC_DEPENDENCY", {issue.code for issue in validate_ir(cyclic)})

    def test_hop_undercount_rejected(self) -> None:
        bad = replace(self.ir, hop_count=0)
        self.assertIn("HOP_UNDERCOUNT", {issue.code for issue in validate_ir(bad)})

    def test_bad_projection_rejected(self) -> None:
        bad = replace(self.ir, projection=Projection("missing", "PERSON"))
        self.assertIn("BAD_PROJECTION", {issue.code for issue in validate_ir(bad)})

    def test_atom_count_mismatch_rejected(self) -> None:
        bad = replace(self.ir, atom_count=999)
        self.assertIn("ATOM_COUNT_MISMATCH", {issue.code for issue in validate_ir(bad)})

    def test_runtime_gold_flag_rejected(self) -> None:
        bad = replace(self.ir, runtime_gold_access=True)
        self.assertIn("GOLD_ACCESS", {issue.code for issue in validate_ir(bad)})

    def test_false_complete_rejected(self) -> None:
        q = "What is the person who knows someone that influenced the author of Solaris?"
        partial = parse_question(q)
        if any(not atom.resolved for atom in partial.relation_atoms):
            bad = replace(partial, status=QueryStatus.COMPLETE)
            self.assertIn("FALSE_COMPLETENESS", {issue.code for issue in validate_ir(bad)})
        else:
            self.skipTest("question did not require an unresolved atom")


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = time.time()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-out", type=Path)
    args, remaining = parser.parse_known_args(argv)
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult).run(suite)
    smoke = {}
    corpus_paths = {
        "2Wiki": Path("reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl"),
        "HotpotQA": Path("reproduce/dataset/raw_qa/hotpotqa_distractor/validation.jsonl"),
        "MuSiQue": Path("reproduce/dataset/raw_qa/musique/validation.jsonl"),
    }
    for dataset, path in corpus_paths.items():
        if not path.exists():
            continue
        counts: Counter[str] = Counter(); errors = 0
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    ir = parse_question(json.loads(line)["question"])
                    counts[ir.status.value] += 1
                except Exception:
                    errors += 1
        smoke[dataset] = {"total": sum(counts.values()) + errors, **dict(counts), "exceptions": errors}
    payload = {
        "schema": "dccer-unified-query-parser-tests-v1",
        "test_count": result.testsRun,
        "passed": result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped),
        "failures": [{"test": str(test), "traceback": text} for test, text in result.failures],
        "errors": [{"test": str(test), "traceback": text} for test, text in result.errors],
        "skipped": [{"test": str(test), "reason": reason} for test, reason in result.skipped],
        "success": result.wasSuccessful(),
        "duration_seconds": round(time.time() - result.started, 4),
        "relation_cases": len(RELATION_CASES),
        "operation_cases": len(OPERATION_CASES),
        "answer_type_cases": len(ANSWER_TYPE_CASES),
        "hop_preservation_cases": len(HOP_CASES),
        "full_validation_question_only_smoke": smoke,
    }
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())

