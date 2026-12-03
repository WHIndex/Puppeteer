from __future__ import annotations

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from .ai_review_import import classify_failure, integrate_review


class AIReviewImportTests(unittest.TestCase):
    def test_failure_attribution(self):
        self.assertEqual(classify_failure("FAIL", "ANCHOR_TITLE_SPLIT"), "ANCHOR_BOUNDARY_ERROR")
        self.assertEqual(classify_failure("FAIL", "ANSWER_SLOT_WRONG"), "ANSWER_TYPE_ERROR")
        self.assertEqual(classify_failure("UNCERTAIN", "anything"), "UNCERTAIN")
        self.assertEqual(classify_failure("NOT_APPLICABLE", ""), "NO_DEPENDENCY_MATERIAL")

    def test_missing_input_writes_explicit_blocked_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); out = root / "out"
            prereg = root / "prereg.json"
            prereg.write_text(json.dumps({"selected": [{"dataset": "D", "qid": str(i)} for i in range(60)]}))
            predictions = root / "pred.jsonl"; predictions.write_text("")
            audit = root / "audit.csv"; audit.write_text("dataset,qid\n")
            result = integrate_review(None, prereg, predictions, audit, out)
            self.assertEqual(result["status"], "BLOCKED_MISSING_INPUT")
            self.assertEqual((out / "ai_review_60_integrated.jsonl").read_text(), "")
            with (out / "question_semantic_failure_analysis.csv").open() as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["status"], "BLOCKED_MISSING_INPUT")

    def test_hash_mismatch_blocks_before_parsing_or_join(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); out = root / "out"
            prereg = root / "prereg.json"; prereg.write_text(json.dumps({"selected": []}))
            review = root / "review.jsonl"; review.write_text('{"not":"trusted"}\n')
            predictions = root / "pred.jsonl"; predictions.write_text("")
            audit = root / "audit.csv"; audit.write_text("dataset,qid\n")
            result = integrate_review(review, prereg, predictions, audit, out, expected_sha256="0" * 64)
            self.assertEqual(result["status"], "BLOCKED_HASH_MISMATCH")
            self.assertFalse(result["integration_performed"])

    def test_gold_fields_are_isolated_after_valid_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); out = root / "out"
            selected = [{"dataset": "D", "qid": str(i), "preregistered_stratum": "AUTO_STRICT"}
                        for i in range(60)]
            prereg = root / "prereg.json"; prereg.write_text(json.dumps({"selected": selected}))
            decisions = (["PROVISIONAL_PASS"] * 8 + ["UNCERTAIN"] + ["FAIL"] * 39
                         + ["NOT_APPLICABLE"] * 12)
            reviews = []
            for i, decision in enumerate(decisions):
                reviews.append({"dataset": "D", "qid": str(i), "decision": decision,
                                "reason_code": "WRONG_RELATION", "explanation_en": "x",
                                "question": f"q{i}", "frozen_target": "t",
                                "original_chain_class": "DEPENDENCY_COMPLETE",
                                "gold_answer_posthoc": "secret"})
            review = root / "review.jsonl"
            review.write_text("".join(json.dumps(row) + "\n" for row in reviews))
            expected = hashlib.sha256(review.read_bytes()).hexdigest()
            predictions = root / "pred.jsonl"
            predictions.write_text("".join(json.dumps({"dataset": "D", "qid": str(i)}) + "\n" for i in range(60)))
            audit = root / "audit.csv"
            with audit.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=["dataset", "qid", "automatic_audit_class"])
                writer.writeheader()
                for i in range(60): writer.writerow({"dataset": "D", "qid": str(i), "automatic_audit_class": "AUTO"})
            result = integrate_review(review, prereg, predictions, audit, out, expected_sha256=expected)
            self.assertEqual(result["status"], "VERIFIED")
            with (out / "ai_review_60_integrated.jsonl").open() as handle:
                first = json.loads(next(handle))
            self.assertNotIn("gold_answer_posthoc", first["ai_semantic_review"])
            self.assertEqual(first["posthoc_audit_only"]["gold_answer_posthoc"], "secret")
            self.assertFalse(first["runtime_gold_access"])


if __name__ == "__main__":
    unittest.main()
