from __future__ import annotations

import unittest

from .qdpv import targeted_raw_lookup, verify
from .semantic import classify


def dep(anchor="Film A", bridge="Person B", first="director", target="date_of_birth"):
    selected = {"anchor": anchor, "bridge": bridge, "first_hop_predicate": first,
                "target_predicate": target, "source_doc_id": "d0",
                "source_span": f"{anchor} was directed by {bridge}.",
                "extraction_method": "unit", "relation_direction": "SUBJECT_TO_OBJECT"}
    return {"accepted": True, "selected": selected, "candidates": [selected]}


class QDPVTests(unittest.TestCase):
    def test_raw_text_recovers_openie_miss(self):
        trace = {"docs": ["Film A\nFilm A was directed by Person B.",
                           "Person B\nPerson B was born on 4 May 1970."],
                 "doc_ids": ["d0", "d1"], "accepted_facts": []}
        result = verify("When was the director of Film A born?", trace, "4 May 1970", dep())
        self.assertEqual(result.status, "SUPPORTED")
        self.assertTrue(result.extraction_miss_recovered)
        self.assertTrue(result.minimal_certificate[0]["source_span"])

    def test_alias_binding(self):
        rows, _ = targeted_raw_lookup("Sir John Smith", "date_of_birth",
                                      ["John Smith\nJohn Smith was born on 4 May 1970."], ["d"])
        self.assertEqual(rows[0].object, "4 May 1970")

    def test_wrong_direction_is_not_support(self):
        rows, _ = targeted_raw_lookup("Alice", "mother", ["Bob\nAlice is the mother of Bob."], ["d"])
        self.assertEqual(rows, [])

    def test_conflicting_paths(self):
        trace = {"docs": ["Film A\nFilm A was directed by Person B.",
                           "Person B\nPerson B was born on 4 May 1970.",
                           "Person B\nPerson B was born on 5 May 1971."],
                 "doc_ids": ["d0", "d1", "d2"], "accepted_facts": []}
        self.assertEqual(verify("When was the director of Film A born?", trace, "4 May 1970", dep()).status,
                         "CONFLICTED")

    def test_multivalue_is_not_conflict(self):
        d = dep(target="language")
        trace = {"docs": ["Film A\nFilm A was directed by Person B."], "doc_ids": ["d0"],
                 "accepted_facts": [["Person B", "language", "English"], ["Person B", "language", "French"]]}
        result = verify("What language did the director of Film A speak?", trace, "English", d)
        self.assertNotEqual(result.status, "CONFLICTED")

    def test_temporal_scopes_do_not_conflict(self):
        # The verifier exposes time scopes, and different scopes are compatible.
        trace = {"docs": ["Film A\nFilm A was directed by Person B.",
                           "Person B\nIn 1990 Person B was director of A.",
                           "Person B\nIn 2000 Person B was director of B."],
                 "doc_ids": ["d0", "d1", "d2"], "accepted_facts": []}
        result = verify("Who directed Film A?", trace, "Person B", dep(bridge="Film A", first="", target="director"))
        self.assertNotEqual(result.status, "CONFLICTED")

    def test_verbose_boolean_equivalence(self):
        self.assertEqual(classify("No, they are not from the same country.", ["no"], "Do they match?")[0], "CORRECT")

    def test_true_insufficiency_abstains(self):
        trace = {"docs": ["Film A\nFilm A was directed by Person B."], "doc_ids": ["d0"], "accepted_facts": []}
        result = verify("When was the director of Film A born?", trace, "4 May 1970", dep())
        self.assertEqual(result.status, "INSUFFICIENT")
        self.assertIsNone(result.integrity_risk)


if __name__ == "__main__":
    unittest.main()
