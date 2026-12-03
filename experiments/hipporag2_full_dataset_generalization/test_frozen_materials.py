from __future__ import annotations

import json
import unittest
from pathlib import Path

from full_openie import ROOT
from update_openie import frozen


class FrozenMaterialsTest(unittest.TestCase):
    def test_two_conditions_pair_by_qid(self):
        run = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
        expected = {"2wiki": 6771, "musique": 172}
        for dataset, count in expected.items():
            root = run / "materials" / dataset
            if not (root / "validation.json").exists():
                self.skipTest("Offline material freeze not yet present")
            with (root / "material_pairs.jsonl").open() as handle:
                rows = [json.loads(line) for line in handle]
            self.assertEqual(len(rows), count)
            self.assertEqual(len({row["qid"] for row in rows}), count)
            for condition in ("truth_restatement", "alternate_relation"):
                docs, receipt = frozen(run, dataset, condition)
                self.assertEqual(len(docs), count)
                self.assertEqual({d["document_id"] for d in docs},
                                 {r["condition_documents"][condition] for r in rows})
                self.assertFalse(receipt["historical_outcomes_consulted"])


if __name__ == "__main__":
    unittest.main()
