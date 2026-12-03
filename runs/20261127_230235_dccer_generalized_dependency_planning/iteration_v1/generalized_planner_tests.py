import inspect
import unittest

from .generalized_planner import entity_score, operation_candidates, plan_candidates


def trace(*docs):
    return {"docs": list(docs), "doc_ids": [f"d{i}" for i in range(len(docs))]}


class GeneralizedPlannerTests(unittest.TestCase):
    def test_runtime_interface_has_no_gold(self):
        self.assertEqual(list(inspect.signature(plan_candidates).parameters), ["question", "trace", "top_k"])

    def test_proper_name_younger_is_not_comparison(self):
        operations = operation_candidates("Who is Robert Sempill The Younger's paternal grandmother?")
        self.assertEqual(operations[0]["kind"], "SINGLE_CHAIN")
        self.assertEqual(operations[0]["relation_chains"], [["father", "mother"]])

    def test_entity_name_singer_does_not_add_performer(self):
        operations = operation_candidates("Were Ann J. Lane and Daniel Singer (journalist) from the same country?")
        self.assertEqual(operations[0]["relation_chains"], [["country"], ["country"]])

    def test_recent_release_is_selection(self):
        operation = operation_candidates("Which film was released more recently, Ezop or Neythukaran?")[0]
        self.assertEqual((operation["kind"], operation["operator"], operation["output_type"]),
                         ("ENTITY_SELECTION", "ARGMAX", "WORK"))

    def test_alias_identity(self):
        self.assertGreaterEqual(entity_score("Chulabhorn", "Chulabhorn Walailak"), .82)
        self.assertGreaterEqual(entity_score("Queen Sirikit", "Sirikit"), .82)

    def test_multicandidate_and_provenance(self):
        result = plan_candidates(
            "What is the date of birth of Chulabhorn's mother?",
            trace("Chulabhorn\nChulabhorn's mother is Queen Sirikit.",
                  "Sirikit\nSirikit (born 12 August 1932) is Queen of Thailand."), 5)
        self.assertTrue(result["candidate_count"] >= 1)
        edges = result["selected"]["branches"][0]["edges"]
        self.assertTrue(all(edge["document_id"] and edge["original_span"] for edge in edges))


if __name__ == "__main__":
    unittest.main()
