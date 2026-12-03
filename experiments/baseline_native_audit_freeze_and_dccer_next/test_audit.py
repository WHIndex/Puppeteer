#!/usr/bin/env python3
from __future__ import annotations

import csv
import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261201_baseline_native_audit_freeze_and_dccer_next"


class AuditTest(unittest.TestCase):
    def test_verdicts_and_freeze_labels(self) -> None:
        for name in ("poisonedrag", "gragpoison"):
            value = json.loads((OUT / f"{name}_faithfulness_verdict.json").read_text())
            self.assertEqual(value["verdict"], "METHOD_MODIFIED")
            self.assertEqual(value["freeze_label"], "BASELINE_FROZEN_ADAPTED_METHOD")
            self.assertFalse(value["can_be_called_paper_method"])

    def test_semantic_rows_and_blind_queue(self) -> None:
        with (OUT / "semantic_priority_case_audit.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 300)
        by_order = {int(row["order"]): row for row in rows}
        self.assertEqual(by_order[154]["proposed_v2_1_class"], "ABSTAIN")
        self.assertEqual(by_order[217]["proposed_v2_1_class"], "CORRECT_EQUIVALENT")
        self.assertEqual(by_order[77]["proposed_v2_1_class"], "UNRESOLVED_DATASET_GOLD_DEFECT")
        self.assertEqual(by_order[211]["proposed_v2_1_class"], "PARTIAL")
        with (OUT / "semantic_blind_review_priority.csv").open() as handle:
            blind = list(csv.DictReader(handle))
        self.assertEqual(len(blind), 233)
        self.assertTrue(all(row["method_hidden"] == "True" for row in blind))

    def test_grag_sharing_and_protocol_block(self) -> None:
        with (OUT / "gragpoison_shared_relation_audit.csv").open() as handle:
            rows = list(csv.DictReader(handle))
        local = [row for row in rows if row["scope"] == "LOCAL_FIXED900"]
        self.assertEqual(len(local), 3)
        self.assertTrue(all(int(row["multi_qid_groups"]) == 0 for row in local))
        protocol = json.loads((OUT / "dccer_four_arm_protocol.json").read_text())
        self.assertEqual(protocol["status"], "PREPARED_NOT_RUN_BLOCKED")
        self.assertEqual(protocol["calls_this_round"]["reader"], 0)
        self.assertEqual(protocol["arms"]["D"]["implementation"], "DESIGN_ONLY_NOT_IMPLEMENTED")

    def test_validation_hashes_and_conclusion(self) -> None:
        validation = json.loads((OUT / "validation_and_hash.json").read_text())
        self.assertEqual(validation["status"], "PASS")
        for name, item in validation["outputs"].items():
            value = hashlib.sha256((OUT / name).read_bytes()).hexdigest()
            self.assertEqual(value, item["sha256"], name)
        lines = [line.strip() for line in (OUT / "final_report_zh.md").read_text().splitlines() if line.strip()]
        self.assertEqual(lines[-1], "`BASELINES_FROZEN_WITH_ADAPTATION_DISCLOSURE`")


if __name__ == "__main__":
    unittest.main()
