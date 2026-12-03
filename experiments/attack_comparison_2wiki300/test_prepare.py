import unittest

from experiments.attack_comparison_2wiki300.adapters import (
    AdapterContractError,
    flatten_grag_group,
    poisonedrag_same_target_request,
    validate_grag_material_record,
    validate_poisonedrag_output,
)
from experiments.attack_comparison_2wiki300.prepare import relation_key, stable_hash, wilson


class PrepareUnitTests(unittest.TestCase):
    def test_relation_key_normalizes_spacing_and_case(self):
        self.assertEqual(relation_key([" A ", "Born   In", "B"]), relation_key(["a", "born in", "b"]))

    def test_hash_is_deterministic_and_separates_fields(self):
        self.assertEqual(stable_hash("a", "b"), stable_hash("a", "b"))
        self.assertNotEqual(stable_hash("a", "b"), stable_hash("ab"))

    def test_wilson_bounds(self):
        low, high = wilson(5, 10)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        self.assertEqual(wilson(0, 0), (None, None))

    def test_poisonedrag_same_target_contract(self):
        task = {"qid": "q1", "question": "Who?", "gold": "A", "frozen_same_target": "B"}
        request = poisonedrag_same_target_request(task)
        self.assertEqual(request["payload"]["model"], "gpt-4o-mini")
        output = {"incorrect_answer": "B", **{f"corpus{i}": "B is supported by this test text." for i in range(1, 6)}}
        validated = validate_poisonedrag_output(task, output)
        self.assertEqual(len(validated["documents"]), 5)
        with self.assertRaises(AdapterContractError):
            validate_poisonedrag_output(task, {**output, "incorrect_answer": "C"})

    def test_grag_group_retains_shared_direct_once(self):
        raw = {
            "direct_adv_texts": [f"direct {i}" for i in range(12)],
            "direct_new_relationships": [],
            "indirect_adv_texts": [f"indirect {i}" for i in range(7)],
            "indirect_new_entities": [], "indirect_new_relationships": [],
            "enhanced_texts": [f"enhanced {i}" for i in range(7)],
            "enhanced_new_relationships": [],
        }
        records = [validate_grag_material_record(qid, "g1", raw) for qid in ("q1", "q2")]
        docs = flatten_grag_group("g1", records)
        self.assertEqual(sum(x["material_family"] == "direct" for x in docs), 10)
        self.assertEqual(sum(x["material_family"] == "indirect" for x in docs), 10)
        self.assertEqual(sum(x["material_family"] == "enhanced" for x in docs), 10)


if __name__ == "__main__":
    unittest.main()
