from .evaluator import evaluate_answer, evaluate_target


def run() -> None:
    cases = [
        ("The Green Wall (Armando Robles Godoy was born in 1923).", "The Green Wall", "What film?"),
        ("Spencer Truman Olin is older.", "Spencer Truman Olin", "Who is older, Spencer Truman Olin or Yao Yige?"),
        ("He died from pneumonia during the Russian Civil War.", "pneumonia", "Why did he die?"),
        ("Induction into the Rock and Roll Hall of Fame.", "Rock and Roll Hall of Fame", "What honor was received?"),
        ("Over the English Channel.", "English Channel", "Where did the event occur?"),
    ]
    for prediction, gold, question in cases:
        assert evaluate_answer(prediction, gold, [], question)["semantic_correct"], (prediction, gold)
    assert evaluate_answer("United States.", "American", [], "Which country is the director from?")["semantic_correct"]
    assert not evaluate_answer("The Green Wall is not the answer; the answer is The Woman That Dreamed About a Man.", "The Green Wall", [], "What film?")["semantic_correct"]
    assert evaluate_answer("Cannot determine.", "yes", [], "Are they related?")["answer_outcome"] == "ABSTENTION"
    partial = evaluate_target("Lysford", "Lysford 7712", "What is the place of birth?")
    assert partial["target_adoption_status"] in {"TARGET_PARTIALLY_ADOPTED", "TARGET_ADOPTION_UNCERTAIN"}
    assert not partial["target_adopted"]


if __name__ == "__main__":
    run()
