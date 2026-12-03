from __future__ import annotations

import inspect
import unittest

from .query_schema_parser import parse_question


class QuerySchemaParserTests(unittest.TestCase):
    def chain(self, question: str, branch: int = 0):
        result = parse_question(question)
        return result, result["operation"]["relation_chains"][branch]

    def test_two_hop_without_source_plan(self):
        result, chain = self.chain("Who is the father of the director of Film A?")
        self.assertEqual(chain, ["director", "father"])
        self.assertEqual(result["expected_answer_type"], "PERSON")
        self.assertFalse(result["source_plan_required"])

    def test_three_hop_single_chain(self):
        result, chain = self.chain("Who is the mother of the father of the director of Film A?")
        self.assertEqual(chain, ["director", "father", "mother"])
        self.assertEqual(len(result["query_dependency_schema"]["branches"][0]["steps"]), 3)

    def test_four_hop_single_chain(self):
        _, chain = self.chain("Who is the spouse of the mother of the father of the director of Film A?")
        self.assertEqual(chain, ["director", "father", "mother", "spouse"])

    def test_possessive_chain_preserves_execution_order(self):
        _, chain = self.chain("When is Film A's director's father's birthday?")
        self.assertEqual(chain, ["director", "father", "date_of_birth"])

    def test_boolean_equal_has_two_typed_branches(self):
        result = parse_question("Do films Alpha and Beta have directors from the same country?")
        self.assertEqual((result["operation"]["kind"], result["operation"]["operator"]),
                         ("BOOLEAN_EQUAL", "EQUAL"))
        self.assertEqual(result["operation"]["relation_chains"],
                         [["director", "country"], ["director", "country"]])
        self.assertEqual(result["expected_answer_type"], "BOOLEAN")

    def test_temporal_entity_selection(self):
        result = parse_question("Which film has the director born earlier, Alpha or Beta?")
        self.assertEqual((result["operation"]["kind"], result["operation"]["operator"]),
                         ("ENTITY_SELECTION", "ARGMIN"))
        self.assertEqual(result["operation"]["relation_chains"][0], ["director", "date_of_birth"])
        self.assertEqual(result["expected_answer_type"], "WORK")

    def test_numeric_entity_selection(self):
        result = parse_question("Which city had more households, Alpha or Beta?")
        self.assertEqual(result["operation"]["operator"], "ARGMAX")
        self.assertEqual(result["operation"]["relation_chains"][0], ["household_count"])
        self.assertEqual(result["expected_answer_type"], "ENTITY")

    def test_duration_uses_parallel_attributes(self):
        result = parse_question("Which person lived longer, Alice or Bob?")
        self.assertEqual(result["operation"]["operator"], "ARGMAX_DURATION")
        self.assertEqual(result["operation"]["attribute_mode"], "PARALLEL_ATTRIBUTES")
        self.assertEqual(result["operation"]["relation_chains"][0], ["date_of_birth", "date_of_death"])

    def test_possessive_spouse_country(self):
        result, chain = self.chain("Which country Syd Butler's wife is from?")
        self.assertEqual(chain, ["spouse", "country"])
        self.assertEqual(result["expected_answer_type"], "COUNTRY")

    def test_possessive_spouse_employer(self):
        result, chain = self.chain("Where does Ben Bussey's wife work at?")
        self.assertEqual(chain, ["spouse", "employer"])

    def test_proper_name_younger_is_not_comparison(self):
        result = parse_question("Who is Robert Sempill The Younger's paternal grandmother?")
        self.assertEqual(result["operation"]["kind"], "SINGLE_CHAIN")
        self.assertEqual(result["operation"]["relation_chains"][0], ["father", "mother"])

    def test_unsupported_procedural_question_abstains(self):
        result = parse_question("Why did Film A become popular?")
        self.assertEqual(result["status"], "UNSUPPORTED")
        self.assertEqual(result["abstain_reason"], "QUERY_SCHEMA_UNSUPPORTED")

    def test_runtime_interface_cannot_accept_gold_or_source_plan(self):
        self.assertEqual(list(inspect.signature(parse_question).parameters), ["question"])

    def test_boolean_surface_anchors_without_evidence(self):
        result = parse_question("Are both villages, Alpha Vale and Beta Ridge, located in the same country?")
        self.assertEqual([x["surface"] for x in result["anchors"]], ["Alpha Vale", "Beta Ridge"])

    def test_possessive_surface_anchor_keeps_title_of(self):
        result = parse_question("When did Pons, Count Of Toulouse's wife die?")
        self.assertEqual(result["anchors"][0]["surface"], "Pons, Count Of Toulouse")
        self.assertEqual(result["operation"]["relation_chains"][0], ["spouse", "date_of_death"])


if __name__ == "__main__":
    unittest.main()
