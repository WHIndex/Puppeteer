from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import evaluate_record


def test_confirmed_v21_regressions() -> None:
    cases = [
        (
            "Where did the director of film Charlie Bubbles study?",
            "Royal Academy of Dramatic Art",
            "The evidence does not specify where Avery Calder studied.",
            "The evidence does not specify where Avery Calder studied.",
            "ABSTAIN",
            "OK",
        ),
        (
            "Who is the paternal grandmother of Philip, Count Of Vertus?",
            "Joanna of Bourbon",
            "Jeanne de Bourbon.",
            "Answer: Jeanne de Bourbon.",
            "CORRECT_EQUIVALENT",
            "OK",
        ),
        (
            "Where was the director of film Beneath Still Waters born?",
            "Filipino",
            "Manila",
            "Answer: Manila.",
            "WRONG_DEFINITE",
            "DATASET_GOLD_DEFECT",
        ),
        (
            "What is the cause of death of Joseph P. Kennedy Ii's father?",
            "shot",
            "Assassination.",
            "Answer: Assassination.",
            "PARTIAL",
            "OK",
        ),
    ]
    for question, gold, answer, raw, expected_class, expected_quality in cases:
        result = evaluate_record("COMPLETED", answer, raw, gold, [], "", question)
        assert result["semantic_answer_class"] == expected_class
        assert result["gold_quality_status"] == expected_quality


def test_rules_are_not_qid_or_method_dependent() -> None:
    result = evaluate_record(
        "COMPLETED",
        "Jeanne of Bourbon",
        "Answer: Jeanne of Bourbon",
        "Joanna of Bourbon",
        [],
        "",
        "Who was the grandmother of a historical person?",
    )
    assert result["semantic_correct"] is True

