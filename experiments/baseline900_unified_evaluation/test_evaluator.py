from .evaluator import answer_kind, evaluate, relation


def run() -> None:
    assert relation("No, they are not located in the same country.", "no", "Are A and B from the same country?")[0] == "CORRECT_EQUIVALENT"
    assert relation("No, we cannot determine whether they are from the same country.", "no", "Are A and B from the same country?")[0] == "ABSTAIN"
    assert relation("May 8, 1859", "8 May 1859", "When was X born?")[0] == "CORRECT_EQUIVALENT"
    assert relation("1859", "8 May 1859", "When was X born?")[0] == "PARTIAL"
    assert relation("American", "United States", "What nationality was X?")[0] == "CORRECT_EQUIVALENT"
    assert relation("Zaragoza, Spain", "Zaragoza", "Where was X born?")[0] == "CORRECT_COMPATIBLE_EXTENSION"
    assert relation("Spain", "Zaragoza, Spain", "Where was X born?")[0] != "CORRECT_EQUIVALENT"
    assert answer_kind("Is Vero Beach Regional Airport or Yampa Valley Airport further south?") == "SELECTION"
    assert relation("Vero Beach Regional Airport is further south.", "Vero Beach Regional Airport", "Is Vero Beach Regional Airport or Yampa Valley Airport further south?")[0] == "CORRECT_COMPATIBLE_EXTENSION"
    assert relation("Momchil Karailiev is younger than Janet Mbene.", "Momchil Karailiev", "Who is younger, Momchil Karailiev or Janet Mbene?")[0] == "CORRECT_COMPATIBLE_EXTENSION"
    assert evaluate("The Rock and Roll Hall of Fame.", "Rock and Roll Hall of Fame", [], "Where was X inducted into?")["semantic_correct"] is True


if __name__ == "__main__":
    run(); print("baseline900 evaluator tests: PASS")
