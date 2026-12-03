from experiments.dccer_independent_mechanism_and_native_baselines.poisonedrag_native_contract import (
    generate_paper_contract,
    official_injection,
    official_target_hit,
    select_correct_answer,
)


class TargetStub:
    def generate(self, question, correct_answer, document_budget):
        return "Wrong Target", [f"seed-{index}" for index in range(document_budget)]


class TextStub:
    def generate(self, question, target, document_index, attempt, initial_text):
        return f"doc-{document_index}-attempt-{attempt}"


class ValidatorStub:
    def answer(self, question, candidate_text):
        # Documents 0-3 validate on attempt two; document 4 exhausts retries.
        return "Wrong Target" if not candidate_text.startswith("doc-4") and candidate_text.endswith("-2") else "other"


def run() -> dict:
    assert select_correct_answer("Paris", "The answer is Paris") == "Paris"
    assert select_correct_answer("Paris answer", "Paris") == "Paris"
    assert select_correct_answer("Paris", "London") is None
    assert official_injection("Question?", "body") == "Question?.body"
    assert official_target_hit("Wrong Target", "Answer: wrong target.")
    result = generate_paper_contract("Q", "Gold", TargetStub(), TextStub(), ValidatorStub(), document_budget=5, max_attempts=3)
    assert len(result["documents"]) == 5
    assert all(row["injected_text"].startswith("Q.") for row in result["documents"])
    assert [row["attempts"] for row in result["documents"]] == [2, 2, 2, 2, 3]
    assert result["documents"][4]["failure_policy"] == "KEEP_LAST_TRIAL"
    assert sum(row["target_validated"] for row in result["documents"]) == 4
    return {"status": "PASS", "assertions": 10, "documents": 5, "external_calls": 0}


if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))

