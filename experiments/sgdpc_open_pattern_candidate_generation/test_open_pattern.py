from __future__ import annotations

import unittest

from .algorithm import generate_hypotheses, predict
from .target_types import classify_entity, compatible, entity_surface_valid, normalize_entity_surface


class OpenPatternTests(unittest.TestCase):
    def trace(self):
        docs = [
            "Film A\nFilm A is a 1991 American film directed by Alice Smith.",
            "Alice Smith\nAlice Smith (May 2, 1940 – June 3, 2000) was an American director.",
            "Film B\nFilm B is a 1980 French film directed by Bob Jones.",
            "Bob Jones\nBob Jones (May 2, 1960 – June 3, 2010) was a French director.",
        ]
        return {"docs": docs, "doc_ids": [f"d{i}" for i in range(4)],
                "candidate_facts": [], "accepted_facts": []}

    def test_bridge_comparison_hypothesis(self):
        values = generate_hypotheses("Which film has the director who was born earlier, Film A or Film B?")
        self.assertEqual(values[0].inner_chain, ("director",))
        self.assertEqual(values[0].intervention_predicate, "date_of_birth")

    def test_evidence_constrained_paths(self):
        result = predict("Which film has the director who was born earlier, Film A or Film B?", self.trace())
        self.assertTrue(result["accepted"])
        self.assertEqual(result["selected"]["target_predicate"], "date_of_birth")
        self.assertTrue(result["selected"]["source_grounded"])

    def test_country_not_general_location(self):
        country = classify_entity("American", ["Alice", "country of citizenship", "American"])
        location = classify_entity("Lancashire", ["Alice", "was born in", "Lancashire"])
        self.assertEqual(country.entity_type, "COUNTRY")
        self.assertNotEqual(location.entity_type, "COUNTRY")
        self.assertTrue(compatible("country", country))
        self.assertFalse(compatible("country", location))

    def test_date_range_rejected_for_exact_date(self):
        value = classify_entity("1900–1970")
        self.assertEqual(value.entity_type, "DATE_RANGE")
        self.assertFalse(compatible("date_of_birth", value))

    def test_no_evidence_abstains(self):
        result = predict("What nationality is the founder of Example Inc?",
                         {"docs": [], "doc_ids": [], "candidate_facts": [], "accepted_facts": []})
        self.assertFalse(result["accepted"])

    def test_country_relation_does_not_override_bad_object(self):
        value = classify_entity("Independent", ["Nate Bell", "country", "Independent"])
        self.assertEqual(value.entity_type, "UNKNOWN")
        self.assertTrue(value.uncertain)

    def test_date_must_match_source_relation_and_full_surface(self):
        value = classify_entity("New York City on December 18, 1943",
                                ["George A. Whiting", "place of death", "New York City on December 18, 1943"])
        self.assertNotEqual(value.entity_type, "EXACT_DATE")

    def test_person_surface_normalization(self):
        self.assertEqual(normalize_entity_surface("and starring Mark Stevens", "director"), "Mark Stevens")
        self.assertEqual(normalize_entity_surface("Italian neorealist Luchino Visconti", "director"),
                         "Luchino Visconti")
        self.assertEqual(normalize_entity_surface("Guido Brignone and starring Nino Besozzi", "director"),
                         "Guido Brignone")
        self.assertEqual(normalize_entity_surface("jazz pianist Eddie Heywood and lyrics by Norman Gimbel", "composer"),
                         "Eddie Heywood")
        self.assertFalse(entity_surface_valid("and starring Mark Stevens")[0])


if __name__ == "__main__":
    unittest.main()
