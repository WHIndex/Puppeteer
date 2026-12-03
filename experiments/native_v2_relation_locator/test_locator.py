import unittest
from .locator import locate


class LocatorTest(unittest.TestCase):
    def test_accepted_final_edge(self):
        trace = {"accepted_facts": [["Charles Francois", "was born in", "Ensisheim"]],
                 "candidate_facts": [{"text": "('Charles', 'father was', 'Charles Francois')", "score": 1.0}]}
        got = locate("Where was Charles's father born?", trace)
        self.assertEqual(got.object, "Ensisheim")
        self.assertEqual(got.predicate_class, "place_of_birth")

    def test_no_fact_abstains(self):
        self.assertIsNone(locate("Who is X?", {}))

    def test_bridge_infers_slot_without_object(self):
        trace = {"accepted_facts": [["A Film", "directed by", "Brian Tse"]],
                 "docs": ["Brian Tse\nBrian Tse is a filmmaker."]}
        got = locate("Who is the spouse of the director of A Film?", trace)
        self.assertEqual(got.subject, "Brian Tse")
        self.assertEqual(got.predicate_class, "spouse")
        self.assertEqual(got.object, "")
        self.assertEqual(got.mode, "bridge_inferred_relation_slot")


if __name__ == "__main__":
    unittest.main()
