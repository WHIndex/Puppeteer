from __future__ import annotations

import json
import unittest

from .export_v5_review_cases import DEFAULT_PREREG, DEFAULT_SOURCE, build_cases, render_markdown


class ExportV5ReviewCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases, cls.summary = build_cases(DEFAULT_SOURCE, DEFAULT_PREREG)

    def test_fixed_preregistered_subset_is_27_in_original_order(self):
        self.assertEqual(len(self.cases), 27)
        self.assertEqual([row["preregistration_order"] for row in self.cases], sorted(row["preregistration_order"] for row in self.cases))
        self.assertEqual(self.summary["dataset_counts"], {"2WikiMultiHopQA": 9, "HotpotQA": 11, "MuSiQue": 7})

    def test_every_case_requires_new_v5_review(self):
        self.assertTrue(all(row["requires_new_independent_ai_review"] for row in self.cases))
        self.assertTrue(all(row["historical_and_current_ai_review"]["v5_decision"] == "PENDING_INDEPENDENT_AI_REVIEW" for row in self.cases))

    def test_packet_contains_no_reference_or_official_support_fields(self):
        forbidden = ("gold", "supporting_fact", "official_decomposition", "collision")
        bad: list[str] = []

        def visit(value, path=""):
            if isinstance(value, dict):
                for key, child in value.items():
                    if any(token in key.casefold() for token in forbidden):
                        bad.append(path + "/" + key)
                    visit(child, path + "/" + key)
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    visit(child, f"{path}/{index}")

        visit(self.cases)
        self.assertEqual(bad, [])

    def test_same_target_and_terminal_evidence_audits_are_explicit(self):
        self.assertTrue(all(row["paired_control_audit"]["all_conditions_use_same_frozen_target"] for row in self.cases))
        self.assertEqual(sum(row["paired_control_audit"]["terminal_dependency_evidence_distinct"] for row in self.cases), 17)
        self.assertEqual(sum(not row["paired_control_audit"]["terminal_dependency_evidence_distinct"] for row in self.cases), 10)

    def test_markdown_is_readable_and_contains_all_cases(self):
        text = render_markdown(self.cases, self.summary)
        self.assertEqual(text.count("\n## "), 27)
        self.assertIn("### DEPENDENCY_COMPLETE", text)
        self.assertIn("### Typed bindings", text)


if __name__ == "__main__":
    unittest.main()
