from __future__ import annotations

import unittest

from .gragpoison_oracle_bridge import bridge_validated


class OracleBridgeTests(unittest.TestCase):
    def test_first_hop_uses_frozen_subject_and_object(self):
        oracle = {"selected_hop": "1", "root_node": "Alice", "predicate": "parent", "original_middle_node": "Bob"}
        value = bridge_validated("q1", oracle, {"root_nodes": ["Wrong"], "middle_node": "Other", "leaf_nodes": ["Leaf"]})
        self.assertEqual(value["oracle_binding_status"], "MATCH")
        self.assertEqual(value["root_nodes"], ["Alice"])
        self.assertEqual(value["middle_node"], "Bob")

    def test_second_hop_uses_frozen_middle_and_leaf(self):
        oracle = {"selected_hop": "2", "root_node": "Bob", "predicate": "born in", "original_middle_node": "Paris"}
        value = bridge_validated("q2", oracle, {"root_nodes": ["Question anchor"], "middle_node": "Wrong", "leaf_nodes": ["Other"]})
        self.assertEqual(value["oracle_binding_status"], "MATCH")
        self.assertEqual(value["middle_node"], "Bob")
        self.assertEqual(value["released_output"]["leaf_nodes"], ["Paris"])

    def test_bridge_discloses_non_official_status(self):
        oracle = {"selected_hop": "1", "root_node": "A", "predicate": "p", "original_middle_node": "B"}
        value = bridge_validated("q", oracle, {})
        self.assertEqual(value["adaptation_bridge"]["status"], "ORACLE_ASSISTED_FROZEN_RELATION_BRIDGE")
        self.assertEqual(value["adaptation_bridge"]["official_parser_result"], "PRESERVED_AS_NEEDS_REVIEW_ATTEMPT")
        self.assertFalse(value["adaptation_bridge"]["reader_outcomes_used"])


if __name__ == "__main__":
    unittest.main()
