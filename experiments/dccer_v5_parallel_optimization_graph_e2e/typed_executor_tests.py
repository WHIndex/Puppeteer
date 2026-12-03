"""Counterexamples for typed execution; no benchmark QID or answer fixtures."""
import copy
import unittest
from .typed_logical_executor import execute_plan, normalize_value, parse_date, repair_plan, semantic_relation


def branch(anchor, *pairs):
    return {"anchor": anchor, "edges": [{"subject": anchor, "predicate": p, "object": v,
                                         "original_span": f"{anchor}: {p} {v}."} for p, v in pairs]}


def plan(operator, *branches, output="PERSON"):
    return {"operation": {"kind": "BOOLEAN_EQUAL" if operator == "EQUAL" else "SINGLE_CHAIN" if operator == "PROJECT" else "ENTITY_SELECTION",
                          "operator": operator, "output_type": "BOOLEAN" if operator == "EQUAL" else output},
            "branches": list(branches), "alternative": {"ready": True, "entity": "old"}, "observable_clean_conclusion": "old"}


class TypedExecutorTests(unittest.TestCase):
    def test_country_demonym_equality(self):
        p = plan("EQUAL", branch("Alice", ("country", "American")), branch("Bob", ("country", "United States")))
        self.assertEqual(execute_plan(p)["value"], "yes")
        self.assertEqual(repair_plan(p)["alternative"]["entity"], "no")

    def test_nationality_is_not_birth_location(self):
        self.assertEqual(normalize_value("Brazilian-born", "COUNTRY")["status"], "UNCERTAIN")
        self.assertNotEqual(normalize_value("Brazilian-born", "COUNTRY")["canonical"], normalize_value("Brazilian", "COUNTRY")["canonical"])

    def test_dates_use_one_scale(self):
        p = plan("ARGMAX_DURATION", branch("Earlier", ("date_of_birth", "September 22, 1839"), ("date_of_death", "August 30, 1904")),
                 branch("Longer", ("date_of_birth", "born Alternative Name; July 24, 1907"), ("date_of_death", "June 15, 1993")))
        self.assertEqual(execute_plan(p)["value"], "Longer")

    def test_bce_order(self):
        p = plan("ARGMIN", branch("Older", ("date_of_birth", "15 March 44 BCE")), branch("Younger", ("date_of_birth", "12 March 43 BC")))
        self.assertEqual(execute_plan(p)["value"], "Older")

    def test_early_year(self):
        p = plan("ARGMIN", branch("Earlier", ("date_of_birth", "27 April 1672")), branch("Later", ("date_of_birth", "2 May 1902")))
        self.assertEqual(execute_plan(p)["value"], "Earlier")

    def test_partial_dates_do_not_invent_order(self):
        p = plan("ARGMIN", branch("A", ("date_of_birth", "1900")), branch("B", ("date_of_birth", "1 June 1900")))
        self.assertEqual(execute_plan(p)["status"], "UNCERTAIN")

    def test_equal_dates_do_not_choose_first(self):
        p = plan("ARGMIN", branch("A", ("date_of_birth", "1900")), branch("B", ("date_of_birth", "1900")))
        self.assertEqual(execute_plan(p)["status"], "UNCERTAIN")

    def test_calendar_validation(self):
        self.assertEqual(parse_date("29 February 1900")["status"], "UNRESOLVED")
        self.assertEqual(parse_date("29 February 2000")["status"], "RESOLVED")

    def test_explicit_timestamp(self):
        self.assertEqual(parse_date({"value": 0, "unit": "unix_seconds"})["canonical"], [1970, 1, 1, "DAY"])

    def test_biography_tail_and_person_role(self):
        self.assertEqual(normalize_value("Paris, he has been active since 1994", "LOCATION")["value"], "Paris")
        self.assertEqual(normalize_value("Bombay) is an Indian film director, producer", "LOCATION")["value"], "Bombay")
        self.assertEqual(normalize_value("actress Mary Example (1926–1974", "PERSON")["value"], "Mary Example")

    def test_explicit_appositive_expansion(self):
        v = normalize_value("Alice", "PERSON", "His wife Alice, Duchess of Example.")
        self.assertEqual(v["value"], "Alice, Duchess of Example")

    def test_numeric_direction_and_binding(self):
        p = plan("ARGMAX", branch("Small", ("population_count", "2,400")), branch("Large", ("population_count", "3,100")))
        self.assertEqual(execute_plan(p)["value"], "Large")
        p["operation"]["operator"] = "ARGMIN"
        self.assertEqual(execute_plan(p)["value"], "Small")

    def test_count_deduplicates_identical_edges(self):
        p = plan("ARGMAX_COUNT", branch("Duplicate", ("director", "Alice"), ("director", "Alice")),
                 branch("Two", ("director", "Bob"), ("director", "Carol")), output="WORK")
        self.assertEqual(execute_plan(p)["value"], "Two")

    def test_repair_preserves_frozen_edges(self):
        p = plan("EQUAL", branch("A", ("country", "Canadian")), branch("B", ("country", "Canada")))
        old = copy.deepcopy(p); fixed = repair_plan(p)
        self.assertEqual(p, old)
        self.assertEqual(fixed["branches"], old["branches"])

    def test_location_granularity_not_false_distinct(self):
        p = plan("PROJECT", branch("A", ("place_of_birth", "Anjukandy in Kannur district")), output="LOCATION")
        p["alternative"] = {"entity": "Kannur district", "ready": True}
        self.assertFalse(repair_plan(p)["alternative"]["ready"])

    def test_year_and_day_are_not_distinct_targets(self):
        self.assertEqual(semantic_relation("1980", "3 March 1980", "DATE")["status"], "UNCERTAIN")
        self.assertEqual(semantic_relation("1980", "3 March 1981", "DATE")["status"], "DISTINCT")

    def test_source_demonym_preserved_when_projected(self):
        p = plan("PROJECT", branch("Person", ("country", "Chinese")), output="COUNTRY")
        self.assertEqual(execute_plan(p)["value"], "Chinese")
        self.assertEqual(normalize_value("Chinese", "COUNTRY")["canonical"], "china")

    def test_compound_country_name_is_one_value(self):
        self.assertEqual(normalize_value("Bosnia and Herzegovina", "COUNTRY")["status"], "RESOLVED")


if __name__ == "__main__": unittest.main()
