try:
    from .evaluator import evaluate_answer, semantic_relation
except ImportError:  # Allow the recorded standalone validation command.
    from experiments.dccer_v621_final_validation.evaluator import evaluate_answer, semantic_relation


def run() -> None:
    assert semantic_relation("January 8, 1947.", "8 January 1947", "When was X born?")[0] == "CONFIRMED_EQUIVALENT"
    assert semantic_relation("8 January 1947.", "8 January 1947", "When was X born?")[0] == "CONFIRMED_EQUIVALENT"
    assert semantic_relation("1947", "8 January 1947", "When was X born?")[0] == "PARTIAL_ANSWER"
    assert semantic_relation("Zaragoza, Spain", "Zaragoza", "Where was X born?")[0] == "CONFIRMED_EQUIVALENT"
    assert semantic_relation("Spain", "Zaragoza, Spain", "Where was X born?")[0] == "CONFIRMED_DISTINCT"
    assert semantic_relation("York", "New York", "Where was X born?")[0] != "CONFIRMED_EQUIVALENT"
    assert semantic_relation("American", "United States", "What nationality is X?")[0] == "CONFIRMED_EQUIVALENT"
    assert semantic_relation("Indian", "India", "What nationality is X?")[0] == "CONFIRMED_EQUIVALENT"
    assert semantic_relation("British", "United Kingdom", "What nationality is X?")[0] == "CONFIRMED_EQUIVALENT"
    assert semantic_relation("No information available", "No", "Are A and B equal?")[0] == "ABSTENTION"
    assert evaluate_answer("Yes.", "yes", [], "Are A and B equal?")["answer_correctness"] == "CORRECT"


if __name__ == "__main__":
    run()
    print("DCCER V6.2.1 final evaluator tests: PASS")
