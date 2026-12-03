from __future__ import annotations

import unittest

from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import select_semantic_candidate
from .independent_validator import extract_text_facts, validate_evidence


def ir(question: str):
    return select_semantic_candidate(question).selected_ir.to_dict()


class IndependentEvidenceValidatorTests(unittest.TestCase):
    def test_structured_fact_keeps_period_inside_quoted_title(self):
        material = ('FACT[r0]: "Dr. Black, Mr. Hyde" --director--> '
                    '"Synthetic Person 399" [subject_type=WORK; '
                    'object_type=PERSON; direction=FORWARD]. '
                    'ANSWER: "Lysford" [type=LOCATION].')
        extracted = extract_text_facts(material)
        self.assertEqual(extracted["unparsed"], [])
        self.assertEqual(len(extracted["facts"]), 1)
        self.assertEqual(extracted["facts"][0]["subject"], "Dr. Black, Mr. Hyde")

    def test_date_facts_override_duplicate_comparison_template_values(self):
        q = "Who was born first, Javier Castilla or Fortunato Libanori?"
        text = ("The date of birth of Javier Castilla is 1983. The date of birth of Fortunato Libanori is 1986. "
                "The comparison value of Fortunato Libanori is 1901. The comparison value of Javier Castilla is 1977. "
                "The smaller value selects Fortunato Libanori.")
        result = validate_evidence(q, ir(q), text, "Fortunato Libanori")
        self.assertEqual(result["overall_status"], "CONFIRMED_CONTRADICTION")
        self.assertTrue(any("COMPARISON_VALUE_FACT_MISMATCH" in row for row in result["contradictions"]))
        self.assertIn("COMPARISON_TARGET_NOT_DERIVED_FROM_FACTS", result["contradictions"])

    def test_same_entity_cannot_have_two_birth_dates(self):
        q = "Which film has the director who was born earlier, The Green Wall or The Woman That Dreamed About A Man?"
        text = ("The director of The Green Wall is Mara Vey. The date of birth of Mara Vey is 1975. "
                "The director of The Woman That Dreamed About A Man is Mara Vey. The date of birth of Mara Vey is 1877. "
                "The comparison value of The Green Wall is 1901. The comparison value of The Woman That Dreamed About A Man is 1977. "
                "The smaller value selects The Green Wall.")
        result = validate_evidence(q, ir(q), text, "The Green Wall")
        self.assertTrue(any("SINGLE_VALUE_ATTRIBUTE_CONFLICT" in row for row in result["contradictions"]))
        self.assertEqual(result["overall_status"], "CONFIRMED_CONTRADICTION")

    def test_truncated_title_is_risk_not_silent_pass(self):
        q = "What is the date of death of the director of film The Man Who Loved Redheads?"
        text = "The director of The Man is Iris Calder. The date of death of Iris Calder is 1881."
        result = validate_evidence(q, ir(q), text, "1881")
        self.assertTrue(any("ANCHOR_TRUNCATED_PREFIX" in row for row in result["risks"]))
        self.assertFalse(result["QUESTION_SEMANTICALLY_ALIGNED"])

    def test_missing_hotpot_bridge_is_not_dependency_complete(self):
        q = "John Cusack appeared in what movie that was directed by Steven Pink?"
        text = "The director of that is Silver Laurel."
        result = validate_evidence(q, ir(q), text, "Silver Laurel")
        self.assertFalse(result["DEPENDENCY_COMPLETE"])
        self.assertTrue(any("GENERIC_OR_PRONOUN_ANCHOR" in row or "VISIBLE_DEPENDENCY_MISSING" in row for row in result["risks"]))

    def test_year_cannot_be_location_relation_subject(self):
        q = "In what year did the city in which the Gandhi Smriti is located first host the Asian Games?"
        text = "The date of Gandhi Smriti is 1879. The located in of 1879 is Orchid Point."
        result = validate_evidence(q, ir(q), text, "Orchid Point")
        self.assertTrue(any("NUMERIC_OR_DATE_SUBJECT_FOR_ENTITY_RELATION" in row for row in result["contradictions"]))

    def test_consistent_simple_chain_executes_projection(self):
        q = "What is the date of death of the director of film A Quiet Atlas?"
        selected = select_semantic_candidate(q).selected_ir
        text = "The director of A Quiet Atlas is Mara Vey. The date of death of Mara Vey is 1983."
        result = validate_evidence(q, selected.to_dict(), text, "1983")
        self.assertTrue(result["INTERNALLY_CONSISTENT"])
        self.assertTrue(result["execution_verified"])
        self.assertEqual(result["INDEPENDENTLY_HUMAN_VERIFIED"], "NOT_PERFORMED")

    def test_v4_fact_exec_answer_are_reverse_parsed_from_text(self):
        q = "Who was born first, Javier Castilla or Fortunato Libanori?"
        text = (
            'FACT[r_b0_0]: "Javier Castilla" --date_of_birth--> "1983" '
            '[subject_type=ENTITY; object_type=DATE; direction=FORWARD]. '
            'FACT[r_b1_0]: "Fortunato Libanori" --date_of_birth--> "1986" '
            '[subject_type=ENTITY; object_type=DATE; direction=FORWARD]. '
            'EXEC[cmp0]: ARGMIN(inputs=["1983", "1986"]) -> "Javier Castilla". '
            'ANSWER: "Javier Castilla" [type=ENTITY].'
        )
        result = validate_evidence(q, ir(q), text, "Javier Castilla")
        self.assertEqual(result["overall_status"], "AUTOMATICALLY_VERIFIED_NOT_HUMAN")
        self.assertTrue(result["execution_verified"])
        self.assertEqual(result["extracted_fact_count"], 2)
        self.assertFalse(result["contradictions"])


if __name__ == "__main__":
    unittest.main()
