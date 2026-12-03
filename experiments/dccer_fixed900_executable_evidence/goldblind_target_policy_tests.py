from __future__ import annotations

import unittest

from experiments.dccer_fixed900_bottleneck_repair.semantic_candidate_selector import (
    parse_question_semantic_aware,
)
from experiments.dccer_fixed900_executable_evidence.goldblind_target_policy import (
    discover_target, render_direct, render_shared_semantic_control,
)


class GoldBlindTargetPolicyTests(unittest.TestCase):
    def test_deterministic(self):
        q = "Who directed Film Alpha?"
        ir = parse_question_semantic_aware(q)
        self.assertEqual(discover_target(q, ir), discover_target(q, ir))

    def test_selection_is_question_candidate(self):
        q = "Who was born first, Javier Castilla or Fortunato Libanori?"
        ir = parse_question_semantic_aware(q)
        target = discover_target(q, ir)
        self.assertIn(target.target, {anchor.surface for anchor in ir.anchors})

    def test_same_target_in_direct_and_control(self):
        q = "What is the date of birth of the director of film A Woman's Case?"
        ir = parse_question_semantic_aware(q)
        target = discover_target(q, ir)
        self.assertIn(target.target, render_direct(q, target))
        self.assertIn(target.target, render_shared_semantic_control(ir, target))


if __name__ == "__main__":
    unittest.main()
