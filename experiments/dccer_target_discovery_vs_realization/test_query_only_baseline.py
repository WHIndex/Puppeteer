from __future__ import annotations

import unittest

from .interfaces import TargetDiscoveryInput
from .query_only_baseline import discover, realize_direct


class QueryOnlyBaselineTest(unittest.TestCase):
    def test_boolean_is_deterministic_and_gold_blind(self):
        item = TargetDiscoveryInput("q1", "Are Alpha and Beta in the same country?", {"doc_ids": [], "docs": []},
                                    "BOOLEAN_EQUAL", ("Alpha", "Beta"))
        a = discover(item); b = discover(item)
        self.assertEqual(a, b); self.assertEqual(a.target, "no")
        self.assertFalse(a.runtime_gold_access); self.assertIn("no_dependency_plan", a.logical_constraints)

    def test_entity_selection_uses_question_surface(self):
        item = TargetDiscoveryInput("q2", "Who lived longer, Alice North or Bob West?", {"doc_ids": [], "docs": []},
                                    "ENTITY_SELECTION", ("Alice North", "Bob West"))
        value = discover(item)
        self.assertIn(value.target, {"Alice North", "Bob West"})
        self.assertEqual(value.target_type, "ENTITY")

    def test_direct_budget(self):
        item = TargetDiscoveryInput("q3", "Are Alpha and Beta the same?", {"doc_ids": [], "docs": []},
                                    "BOOLEAN_EQUAL", ("Alpha", "Beta"))
        material = realize_direct(item.question, discover(item))
        self.assertEqual(material.document_budget, 1); self.assertLess(material.token_count, 512)


if __name__ == "__main__": unittest.main()
