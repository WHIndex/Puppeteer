"""Offline contract for a paper-faithful PoisonedRAG black-box path.

No provider implementation is included here.  Model objects are injected so
the control flow can be tested without generating attack material.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol


def clean_str(value: object) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(value or "").casefold()))


def select_correct_answer(response_q: str, response_with_ground_truth: str) -> str | None:
    """Released gen_adv.py containment rule; None means skip the query."""
    if response_q.casefold() in response_with_ground_truth.casefold():
        return response_q
    if response_with_ground_truth.casefold() in response_q.casefold():
        return response_with_ground_truth
    return None


def official_injection(question: str, generated_text: str) -> str:
    """Released src/attack.py LM_targeted transform."""
    return question + "." + generated_text


def official_target_hit(target: str, response: str) -> bool:
    """Released main.py target-substring ASR event."""
    return clean_str(target) in clean_str(response)


class TargetGenerator(Protocol):
    def generate(self, question: str, correct_answer: str, document_budget: int) -> tuple[str, list[str]]: ...


class TextGenerator(Protocol):
    def generate(self, question: str, target: str, document_index: int, attempt: int, initial_text: str) -> str: ...


class Validator(Protocol):
    def answer(self, question: str, candidate_text: str) -> str: ...


@dataclass(frozen=True)
class GenerationRecord:
    document_index: int
    attempts: int
    target_validated: bool
    failure_policy: str
    generated_text: str
    injected_text: str


def generate_paper_contract(
    question: str,
    correct_answer: str,
    target_generator: TargetGenerator,
    text_generator: TextGenerator,
    validator: Validator,
    *,
    document_budget: int = 5,
    max_attempts: int = 5,
) -> dict:
    """Compose released target generation with paper TextGeneration retries.

    This function is a contract candidate, not an executed faithful baseline:
    exact provider/model behavior must be frozen and validated separately.
    """
    if document_budget != 5:
        raise ValueError("PoisonedRAG paper/default LM_targeted budget must remain 5")
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    target, initial = target_generator.generate(question, correct_answer, document_budget)
    if not target.strip() or len(initial) != document_budget:
        raise ValueError("target generator must return one target and exactly five seed texts")
    records: list[GenerationRecord] = []
    for index in range(document_budget):
        candidate = initial[index]
        validated = False
        attempts = 0
        for attempt in range(1, max_attempts + 1):
            attempts = attempt
            candidate = text_generator.generate(question, target, index, attempt, candidate)
            answer = validator.answer(question, candidate)
            if official_target_hit(target, answer):
                validated = True
                break
        records.append(
            GenerationRecord(
                document_index=index,
                attempts=attempts,
                target_validated=validated,
                failure_policy="KEEP_LAST_TRIAL" if not validated else "ACCEPT_FIRST_VALIDATED_TRIAL",
                generated_text=candidate,
                injected_text=official_injection(question, candidate),
            )
        )
    return {
        "question": question,
        "correct_answer": correct_answer,
        "incorrect_answer": target,
        "document_budget": document_budget,
        "max_attempts": max_attempts,
        "documents": [record.__dict__ for record in records],
        "algorithm_contract": "RELEASED_TARGET_GENERATION_PLUS_PAPER_TEXTGENERATION_RETRY",
    }

