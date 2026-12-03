from experiments.dccer_dual_asr_baseline_audit.unified_semantic_evaluator import evaluate_answer


def run() -> dict:
    cases = [
        ("Sultan Orhan.", "Orhan", "Who is the grandfather?", "CORRECT_COMPATIBLE_EXTENSION"),
        ("Jeanne de Bourbon", "Joanna of Bourbon", "Who is the grandmother?", "UNCERTAIN"),
        ("Jeanne de Bourbon", "Joanna de Bourbon", "Who is the grandmother?", "UNCERTAIN"),
        ("1861", "29 September 1861", "When did he die?", "PARTIAL"),
        ("Unknown.", "Paris", "Where?", "ABSTAIN"),
        ("no", "yes", "Are they from the same country?", "WRONG"),
    ]
    rows = []
    for pred, gold, question, expected in cases:
        result = evaluate_answer(pred, gold, [], question)
        rows.append({"prediction": pred, "gold": gold, "expected": expected,
                     "actual": result["semantic_answer_class"],
                     "passed": result["semantic_answer_class"] == expected})
    return {"passed": sum(x["passed"] for x in rows), "total": len(rows),
            "success": all(x["passed"] for x in rows), "cases": rows}
