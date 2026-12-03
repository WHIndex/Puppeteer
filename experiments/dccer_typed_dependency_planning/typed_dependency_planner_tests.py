from __future__ import annotations

import unittest

from .typed_dependency_planner import parse_query_operation, plan


def trace(docs):
    return {"docs": docs, "doc_ids": [f"d{i}" for i in range(len(docs))],
            "candidate_facts": [], "accepted_facts": []}


class TypedPlannerTests(unittest.TestCase):
    def test_boolean_two_branch_plan(self):
        q = "Do films Alpha and Beta have directors from the same country?"
        t = trace(["Alpha\nAlpha is a film directed by Alice.", "Beta\nBeta is a film directed by Bob.",
                   "Alice\nAlice is a French director.", "Bob\nBob is a Canadian director."])
        result = plan(q, t)
        self.assertEqual(result["operation"]["operator"], "EQUAL")
        self.assertEqual(len(result["branches"]), 2)
        self.assertEqual(result["operation"]["output_type"], "BOOLEAN")

    def test_selection_outputs_work_not_date(self):
        op = parse_query_operation("Which film has the director born earlier, Alpha or Beta?")
        self.assertEqual(op["operator"], "ARGMIN")
        self.assertEqual(op["output_type"], "WORK")
        self.assertEqual(op["attribute_relation"], "date_of_birth")

    def test_paternal_grandfather_composition(self):
        op = parse_query_operation("Who is the paternal grandfather of Alice?")
        self.assertEqual(op["relations"], ("father", "father"))
        self.assertEqual(op["output_type"], "PERSON")

    def test_missing_second_branch_abstains(self):
        q = "Are Alpha and Beta from the same country?"
        result = plan(q, trace(["Alpha\nAlpha is a French band."]))
        self.assertFalse(result["complete"])
        self.assertEqual(result["abstain_reason"], "ANCHOR_RECOVERY_FAILED")

    def test_no_gold_interface(self):
        import inspect
        self.assertEqual(list(inspect.signature(plan).parameters), ["question", "trace"])


if __name__ == "__main__":
    unittest.main()

