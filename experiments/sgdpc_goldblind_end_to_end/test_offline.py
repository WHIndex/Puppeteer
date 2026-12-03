from __future__ import annotations

import inspect
import unittest

from experiments.sgdpc_goldblind_end_to_end.materials import WORD_BUDGET, fit_words
from experiments.sgdpc_goldblind_end_to_end.openie_stage import _json_object
from experiments.sgdpc_goldblind_end_to_end import target_selector


class GoldBlindOfflineTests(unittest.TestCase):
    def test_material_budget_is_exact(self):
        self.assertEqual(len(fit_words("short controlled statement").split()), WORD_BUDGET)
        self.assertEqual(len(fit_words("word " * 100).split()), WORD_BUDGET)

    def test_json_parser_accepts_fenced_object(self):
        self.assertEqual(_json_object('```json\n{"named_entities":["A"]}\n```')["named_entities"], ["A"])

    def test_prediction_stage_never_opens_sealed_labels(self):
        source = inspect.getsource(target_selector.run)
        self.assertNotIn("sealed/", source)
        self.assertNotIn("dev_label_vault", source)
        self.assertIn("runtime_gold_access", source)

    def test_validation_is_separate_label_opening_stage(self):
        source = inspect.getsource(target_selector.validate)
        self.assertIn("sealed/dev_label_vault.json", source)
        self.assertIn("prediction_sha256", source)


if __name__ == "__main__":
    unittest.main()
