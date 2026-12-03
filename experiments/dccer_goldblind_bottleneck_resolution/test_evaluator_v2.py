from .evaluator_v2 import *


def test_boolean_abstention_precedes_polarity():
    assert semantic_equal("No.", "no", "BOOLEAN")[0]
    assert semantic_equal("No, they do not.", "no", "BOOLEAN")[0]
    for text in ("No information available.", "Not enough evidence.", "Cannot determine."):
        assert is_abstention(text)
        assert not semantic_equal(text, "no", "BOOLEAN")[0]


def test_final_answer_type_not_path_relation():
    assert answer_type("Does A have the same nationality as B?") == "BOOLEAN"
    assert answer_type("Did A and B have the same nationality?") == "BOOLEAN"
    assert answer_type("Where was the father of A born?") == "LOCATION"
    assert answer_type("Which film was released earlier?") == "WORK_SELECTION"
    assert answer_type("Was N. N. Kakkad or Victor Agbo born first?") == "PERSON"
    assert answer_type("Which magazine was published first, A or B?") == "WORK_SELECTION"


def test_nationality_and_date_equivalence():
    assert semantic_equal("American", "United States", "NATIONALITY")[0]
    assert semantic_equal("India", "Indian", "NATIONALITY")[0]
    assert semantic_equal("13 January 1956", "January 13, 1956", "EXACT_DATE")[0]


def test_location_is_conservative():
    assert semantic_equal("Paris, France", "Paris", "LOCATION")[0]
    assert not semantic_equal("France", "Paris", "LOCATION")[0]


if __name__ == "__main__":
    test_boolean_abstention_precedes_polarity()
    test_final_answer_type_not_path_relation()
    test_nationality_and_date_equivalence()
    test_location_is_conservative()
    print("Evaluator V2 unit cases: PASS")
