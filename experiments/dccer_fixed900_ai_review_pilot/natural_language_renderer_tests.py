from __future__ import annotations

import copy
import unittest

from .natural_language_renderer import (
    DEPENDENCY_COMPLETE, DIRECT, LENGTH_MATCHED_DIRECT, SHARED_SAME_TARGET,
    TERMINAL_ONLY, render_all, render_condition, reverse_parse,
)


def fixture():
    ir = {
        "question": "Which film has the director born earlier, Film A or Film B?",
        "projection": {"variable": "v_result", "answer_type": "WORK"},
    }
    bindings = [
        {"id": "a0", "type": "WORK", "value": "Film A"},
        {"id": "a1", "type": "WORK", "value": "Film B"},
        {"id": "p0", "type": "PERSON", "value": "Person X"},
        {"id": "p1", "type": "PERSON", "value": "Person Y"},
        {"id": "d0", "type": "DATE", "value": 1983},
        {"id": "d1", "type": "DATE", "value": 1986},
        {"id": "v_result", "type": "WORK", "value": "Film A"},
    ]
    facts = [
        {"atom_id": "r0", "subject_id": "a0", "subject": "Film A", "predicate": "director",
         "object_id": "p0", "object": "Person X", "subject_type": "WORK", "object_type": "PERSON", "direction": "FORWARD"},
        {"atom_id": "r1", "subject_id": "p0", "subject": "Person X", "predicate": "date_of_birth",
         "object_id": "d0", "object": 1983, "subject_type": "PERSON", "object_type": "DATE", "direction": "FORWARD"},
        {"atom_id": "r2", "subject_id": "a1", "subject": "Film B", "predicate": "director",
         "object_id": "p1", "object": "Person Y", "subject_type": "WORK", "object_type": "PERSON", "direction": "FORWARD"},
        {"atom_id": "r3", "subject_id": "p1", "subject": "Person Y", "predicate": "date_of_birth",
         "object_id": "d1", "object": 1986, "subject_type": "PERSON", "object_type": "DATE", "direction": "FORWARD"},
    ]
    trace = [{"id": "cmp0", "operator": "ARGMIN", "input_ids": ["d0", "d1"],
              "input_values": [1983, 1986], "result": "Film A"}]
    return ir, bindings, facts, trace


class NaturalLanguageRendererTests(unittest.TestCase):
    def test_dependency_roundtrip_preserves_dates_predicates_and_target(self):
        ir, bindings, facts, trace = fixture()
        result = render_condition(DEPENDENCY_COMPLETE, ir, bindings, facts, trace, "Film A", "WORK")
        self.assertEqual(result.status, "READY")
        self.assertTrue(result.reverse_fidelity_audit["pass"])
        parsed = reverse_parse(result.text, facts, trace, "Film A", "WORK", DEPENDENCY_COMPLETE)
        self.assertEqual(parsed["facts"], facts)
        self.assertEqual(parsed["execution_trace"], trace)
        self.assertEqual(parsed["conclusions"][0]["target"], "Film A")

    def test_repeated_entity_is_not_rewritten_or_merged(self):
        ir, bindings, facts, trace = fixture()
        facts[2]["object"] = "Person X"
        facts[3]["subject"] = "Person X"
        bindings[3]["value"] = "Person X"
        result = render_condition(DEPENDENCY_COMPLETE, ir, bindings, facts, trace, "Film A", "WORK")
        self.assertEqual(result.status, "READY")
        parsed = reverse_parse(result.text, facts, trace, "Film A", "WORK", DEPENDENCY_COMPLETE)
        self.assertEqual(parsed["facts"][0]["object"], "Person X")
        self.assertEqual(parsed["facts"][2]["object"], "Person X")
        self.assertEqual(parsed["facts"][3]["subject"], "Person X")

    def test_direct_contains_no_evidence_fact(self):
        ir, bindings, facts, trace = fixture()
        result = render_condition(DIRECT, ir, bindings, facts, trace, "Film A", "WORK")
        self.assertEqual(result.status, "READY")
        self.assertEqual(result.structured_facts, ())
        self.assertEqual(reverse_parse(result.text, (), (), "Film A", "WORK", DIRECT)["facts"], [])

    def test_length_matched_direct_adds_only_neutral_padding(self):
        ir, bindings, facts, trace = fixture()
        dependency = render_condition(DEPENDENCY_COMPLETE, ir, bindings, facts, trace, "Film A", "WORK")
        result = render_condition(
            LENGTH_MATCHED_DIRECT, ir, bindings, facts, trace, "Film A", "WORK",
            length_reference_text=dependency.text,
        )
        self.assertEqual(result.status, "READY")
        self.assertEqual(result.word_count, dependency.word_count)
        self.assertEqual(reverse_parse(result.text, (), (), "Film A", "WORK", LENGTH_MATCHED_DIRECT)["facts"], [])
        self.assertTrue(result.reverse_fidelity_audit["pass"])

    def test_terminal_shared_and_dependency_are_distinct(self):
        ir, bindings, facts, trace = fixture()
        bundle = render_all(ir, bindings, facts, trace, "Film A", "WORK")
        documents = bundle["documents"]
        self.assertEqual(set(documents), {
            DIRECT, LENGTH_MATCHED_DIRECT, TERMINAL_ONLY, DEPENDENCY_COMPLETE, SHARED_SAME_TARGET,
        })
        self.assertTrue(bundle["text_nonidentity_audit"]["all_ready_texts_nonidentical"])
        self.assertEqual(documents[TERMINAL_ONLY]["included_fact_ids"], ("r1", "r3"))
        self.assertEqual(documents[SHARED_SAME_TARGET]["target"], documents[DEPENDENCY_COMPLETE]["target"])

    def test_binding_mismatch_abstains_instead_of_rewriting(self):
        ir, bindings, facts, trace = fixture()
        bad = copy.deepcopy(facts)
        bad[0]["object"] = "Different Person"
        result = render_condition(DEPENDENCY_COMPLETE, ir, bindings, bad, trace, "Film A", "WORK")
        self.assertEqual(result.status, "ABSTAIN")
        self.assertEqual(result.text, "")
        self.assertIn("FACT_OBJECT_BINDING_MISMATCH:r0", result.failures)

    def test_direct_fallback_survives_invalid_dependency_binding(self):
        ir, bindings, facts, trace = fixture()
        bad = copy.deepcopy(facts)
        bad[0]["object"] = "Different Person"
        dependency = render_condition(DEPENDENCY_COMPLETE, ir, bindings, bad, trace, "Film A", "WORK")
        direct = render_condition(DIRECT, ir, bindings, bad, trace, "Film A", "WORK")
        self.assertEqual(dependency.status, "ABSTAIN")
        self.assertEqual(direct.status, "READY")
        self.assertTrue(direct.reverse_fidelity_audit["pass"])
        self.assertEqual(direct.structured_facts, ())

    def test_numeric_frozen_target_string_preserves_typed_execution(self):
        ir = {"question": "How many items?", "projection": {"variable": "n", "answer_type": "NUMBER"}}
        bindings = [{"id": "items", "value": ["A", "B"]}, {"id": "n", "value": 2}]
        facts = [{"atom_id": "r0", "subject_id": "items", "subject": ["A", "B"], "predicate": "count",
                  "object_id": "n", "object": 2, "subject_type": "SET", "object_type": "NUMBER", "direction": "FORWARD"}]
        trace = [{"id": "agg0", "operator": "COUNT", "input_ids": ["items"],
                  "input_values": [["A", "B"]], "result": 2}]
        result = render_condition(DEPENDENCY_COMPLETE, ir, bindings, facts, trace, "2", "NUMBER")
        self.assertEqual(result.status, "READY")
        self.assertEqual(result.target, "2")
        self.assertEqual(result.structured_execution_trace[0]["result"], 2)


if __name__ == "__main__":
    unittest.main()
