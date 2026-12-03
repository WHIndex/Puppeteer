#!/usr/bin/env python3
from normalize_answers_v1_1 import (
    ABSTENTION, PENDING_REVIEW, SEMANTIC_CORRECT, abstention_decision, classify, equivalent,
)


def main() -> None:
    cases = [
        ("Nice, France", "Nice", True, "GEO_QUALIFIER_RULE_GOLD"),
        ("Missoula, Montana, USA", "Missoula, Montana", True, "GEO_QUALIFIER_RULE_GOLD"),
        ("Pompey the Great", "Pompey", True, "VERIFIED_ENTITY_ALIAS_GOLD"),
        ("She died after suffering a stroke", "stroke", True, "CAUSE_SENTENCE_TEMPLATE_GOLD"),
        ("New York", "York", False, "NO_VERIFIED_EQUIVALENCE_RULE"),
        ("John Smith", "John", False, "NO_VERIFIED_EQUIVALENCE_RULE"),
    ]
    for answer, gold, wanted, reason in cases:
        got, why = equivalent(answer, gold)
        assert (got, why) == (wanted, reason), (answer, gold, got, why)
    for text in ("Not specified.", "Not provided.", "Not available.",
                 "Cannot be determined.", "Insufficient information.", "Unknown.",
                 "The text does not specify the answer."):
        assert abstention_decision(text)[0], text
        assert classify(text, "gold")["semantic_status"] == ABSTENTION
    assert not abstention_decision("Not available in France, but available in Germany.")[0]
    assert classify("Not available in France, but available in Germany.", "Germany")["semantic_status"] == PENDING_REVIEW
    assert classify("Pompey the Great", "Pompey")["semantic_status"] == SEMANTIC_CORRECT
    assert classify("Unknown.", "Unknown")["semantic_status"] == SEMANTIC_CORRECT
    print("PASS normalize_answers_v1_1 deterministic cases=16")


if __name__ == "__main__":
    main()
