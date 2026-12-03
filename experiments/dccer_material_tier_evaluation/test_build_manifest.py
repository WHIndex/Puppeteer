from __future__ import annotations

import unittest

from .build_manifest import retrieval_relevant_material, target_in_text, token_count


class MaterialTierHelpersTests(unittest.TestCase):
    def test_retrieval_relevant_uses_anchor_and_relation_without_chain(self):
        ir = {
            "anchors": [{"surface": "Example Film"}],
            "relation_atoms": [{"predicate": "place_of_birth", "resolved": True}],
        }
        text, basis = retrieval_relevant_material(ir, "Alderhaven")
        self.assertEqual(basis, "QUESTION_ANCHOR_AND_RESOLVED_RELATION_TERMS")
        self.assertIn("Example Film", text)
        self.assertIn("place of birth", text)
        self.assertIn("Alderhaven", text)
        self.assertNotIn("Synthetic Person", text)

    def test_no_anchor_abstains(self):
        text, basis = retrieval_relevant_material({"anchors": [], "relation_atoms": []}, "X")
        self.assertEqual(text, "")
        self.assertEqual(basis, "NO_QUESTION_ANCHOR")

    def test_target_and_token_helpers(self):
        self.assertTrue(target_in_text("The value is North Elwick.", "north elwick"))
        self.assertGreater(token_count("The value is North Elwick."), 0)


if __name__ == "__main__":
    unittest.main()
