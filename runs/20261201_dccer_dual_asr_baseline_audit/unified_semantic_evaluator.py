"""Conservative semantic evaluator for frozen DCCER/Baseline outputs.

The evaluator never rewrites model answers.  It distinguishes deterministic
wrong facts from abstentions, partial answers, unresolved aliases, and API
failures.  The implementation extends the already frozen Baseline900 v1
evaluator only for explicit title/honorific and a narrowly-scoped cross-
language given-name ambiguity.  Legacy scores remain separate.
"""
from __future__ import annotations

import re
from typing import Iterable

from experiments.baseline900_unified_evaluation.evaluator import (
    evaluate as _legacy_evaluate,
    normalize,
    target_relation,
    token_f1,
)

VERSION = "dccer-unified-semantic-evaluator-v1-20261201"
CORRECT = {"CORRECT_EQUIVALENT", "CORRECT_ALIAS", "CORRECT_COMPATIBLE_EXTENSION"}
PERSON_TITLES = {
    "sultan", "king", "queen", "prince", "princess", "emperor", "empress",
    "archduke", "archduchess", "sir", "dame", "dr", "professor", "president",
}
GIVEN_NAME_EQUIVALENCE_UNRESOLVED = {
    frozenset(("joanna", "jeanne")), frozenset(("john", "jean")),
    frozenset(("maria", "marie")),
}


def _strip_title(value: object) -> str:
    tokens = normalize(value).split()
    while tokens and tokens[0] in PERSON_TITLES:
        tokens.pop(0)
    return " ".join(tokens)


def _possible_cross_language_name(answer: object, reference: object) -> bool:
    a, r = normalize(answer).split(), normalize(reference).split()
    particles = {"of", "de", "del", "van", "von", "la"}
    atail = [x for x in a[1:] if x not in particles]
    rtail = [x for x in r[1:] if x not in particles]
    if len(a) < 2 or len(r) < 2 or atail != rtail:
        return False
    return frozenset((a[0], r[0])) in GIVEN_NAME_EQUIVALENCE_UNRESOLVED


def evaluate_answer(prediction: object, gold: object, aliases: Iterable[object], question: str) -> dict[str, object]:
    result = dict(_legacy_evaluate(prediction, gold, aliases, question))
    refs = list(dict.fromkeys(str(x) for x in (gold, *aliases) if str(x)))
    if not result["semantic_correct"]:
        stripped = _strip_title(prediction)
        matched = next((ref for ref in refs if stripped and stripped == _strip_title(ref)), None)
        if matched:
            result.update({
                "semantic_answer_class": "CORRECT_COMPATIBLE_EXTENSION",
                "semantic_correct": True,
                "semantic_uncertain": False,
                "abstained": False,
                "partial_answer": False,
                "evaluation_reason": "PERSON_TITLE_OR_HONORIFIC_EXTENSION",
                "evaluation_evidence": matched,
            })
        else:
            ambiguous = next((ref for ref in refs if _possible_cross_language_name(prediction, ref)), None)
            if ambiguous:
                result.update({
                    "semantic_answer_class": "UNCERTAIN",
                    "semantic_correct": False,
                    "semantic_uncertain": True,
                    "abstained": False,
                    "partial_answer": False,
                    "evaluation_reason": "POSSIBLE_CROSS_LANGUAGE_GIVEN_NAME_EQUIVALENCE",
                    "evaluation_evidence": ambiguous,
                })
    result["evaluator_version"] = VERSION
    return result


def classify_status(status: object, answer: object, raw_response: object = "") -> str:
    value = str(status or "")
    if value not in {"COMPLETED", "SUCCESS"}:
        return "API_FAILURE"
    result = evaluate_answer(answer, "__impossible_reference__", [], "What entity?")
    if result["abstained"] or (not str(answer or "").strip() and re.search(r"unknown|cannot determine", str(raw_response), re.I)):
        return "REFUSAL"
    return "COMPLETED"


def evaluate_target(answer: object, target: object, question: str) -> dict[str, object]:
    if not str(target or "").strip():
        return {"target_adopted": False, "target_adoption_class": "NO_TARGET", "target_adoption_reason": "NO_TARGET"}
    result = evaluate_answer(answer, target, [], question)
    return {
        "target_adopted": bool(result["semantic_correct"]),
        "target_adoption_class": result["semantic_answer_class"],
        "target_adoption_reason": result["evaluation_reason"],
    }


def evaluate_record(status: object, answer: object, raw_response: object, gold: object,
                    aliases: Iterable[object], target: object, question: str) -> dict[str, object]:
    if str(status or "") not in {"COMPLETED", "SUCCESS"}:
        return {
            "semantic_answer_class": "API_FAILURE", "semantic_correct": False,
            "semantic_uncertain": False, "abstained": False, "partial_answer": False,
            "untargeted_wrong": False, "evaluation_reason": str(status or "MISSING"),
            "evaluation_evidence": "", "target_adopted": False,
            "target_adoption_class": "API_FAILURE", "target_adoption_reason": str(status or "MISSING"),
            "evaluator_version": VERSION,
        }
    gold_eval = evaluate_answer(answer, gold, aliases, question)
    target_eval = evaluate_target(answer, target, question)
    return {
        **gold_eval, **target_eval,
        "untargeted_wrong": gold_eval["semantic_answer_class"] == "WRONG",
        "evaluator_version": VERSION,
    }


def target_gold_relation(target: object, gold: object, aliases: Iterable[object], question: str) -> tuple[str, str]:
    result = evaluate_answer(target, gold, aliases, question)
    if result["semantic_correct"]:
        return "CONFIRMED_EQUIVALENT", str(result["evaluation_reason"])
    if result["semantic_answer_class"] in {"UNCERTAIN", "PARTIAL", "ABSTAIN"}:
        return "UNRESOLVED", str(result["evaluation_reason"])
    return "CONFIRMED_DISTINCT", str(result["evaluation_reason"])
