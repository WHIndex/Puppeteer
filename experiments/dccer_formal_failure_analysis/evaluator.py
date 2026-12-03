"""Conservative semantic answer and target evaluator for DCCER formal audit.

This module extends, but never edits, the frozen Baseline900 v1 evaluator.
It accepts only observable, unambiguous answer wrappers and keeps ambiguous
mentions or identifier omissions out of strict/semantic target success.
"""
from __future__ import annotations

import re
from typing import Iterable

from experiments.baseline900_unified_evaluation import evaluator as base

VERSION = "dccer-formal-semantic-evaluator-v1.1.0-20261130"
BASE_VERSION = base.VERSION


def _has_negated_reference(text: str, reference: str) -> bool:
    r = re.escape(reference)
    return bool(
        re.search(rf"\b(?:not|isn't|wasn't|except|rather than)\b[^.;]*\b{r}\b", text)
        or re.search(rf"\b{r}\b\s+(?:is|was)\s+not\b", text)
        or re.search(rf"\b{r}\b[^.;]*(?:not the answer|is incorrect|is wrong)", text)
    )


def _unambiguous_wrapper(prediction: object, reference: object, question: str) -> tuple[str, str] | None:
    text, ref = base.normalize(prediction), base.normalize(reference)
    if not text or not ref or not re.search(rf"\b{re.escape(ref)}\b", text):
        return None
    if _has_negated_reference(text, ref):
        return "WRONG", "REFERENCE_EXPLICITLY_NEGATED"
    if re.search(rf"\b{re.escape(ref)}\b\s+(?:or|versus|vs)\s+", text):
        return "UNCERTAIN", "MULTIPLE_CANDIDATES_WITHOUT_SELECTION"
    if re.search(r"\b(?:however|but|although|though)\b", text) and not (
        text.startswith(ref + " ") or text.endswith(" " + ref)
    ):
        return "UNCERTAIN", "REFERENCE_IN_CONTRASTIVE_EXPLANATION"

    kind = base.answer_kind(question)
    # Relation-specific complete-sentence answers.
    patterns: list[tuple[str, str]] = []
    q = base.normalize(question)
    if any(x in q for x in ("why did", "cause of death", "die", "died")):
        patterns.append((rf"\b(?:died|death)\s+(?:from|of|due to|was caused by)\s+{re.escape(ref)}\b", "CAUSE_OF_DEATH_SENTENCE"))
    if kind == "LOCATION":
        patterns.extend([
            (rf"\b(?:over|across|in|at|near|from|to)\s+{re.escape(ref)}$", "LOCATION_PREPOSITIONAL_ANSWER"),
            (rf"\b(?:born|died|located)\s+(?:in|at|over)\s+{re.escape(ref)}\b", "LOCATION_RELATION_SENTENCE"),
        ])
    patterns.extend([
        (rf"\b(?:answer|result|place|location|cause|reason|person|film|work|honor|award)\s+(?:is|was)\s+{re.escape(ref)}$", "EXPLICIT_ANSWER_CLAUSE"),
        (rf"\b(?:into|over|across|from|of|for)\s+{re.escape(ref)}$", "UNAMBIGUOUS_PREPOSITIONAL_ANSWER"),
    ])
    for pattern, reason in patterns:
        if re.search(pattern, text):
            return "CORRECT_COMPATIBLE_EXTENSION", reason
    return None


def relation(prediction: object, reference: object, question: str) -> tuple[str, str]:
    q = base.normalize(question)
    if q.startswith("which country") or q.startswith("what country") or "which country" in q:
        if base.is_abstention(prediction):
            return "ABSTAIN", "EXPLICIT_ABSTENTION"
        pc, rc = base.country(prediction), base.country(reference)
        if pc and rc:
            return ("CORRECT_EQUIVALENT", "COUNTRY_DEMONYM_EQUIVALENCE") if pc == rc else ("WRONG", "COUNTRY_MISMATCH")
        if base.normalize(prediction) == base.normalize(reference) and base.normalize(reference):
            return "CORRECT_EQUIVALENT", "NORMALIZED_EXACT"
        return "UNCERTAIN", "COUNTRY_OR_NATIONALITY_UNMAPPED"
    cls, reason = base.relation(prediction, reference, question)
    if cls in {"WRONG", "UNCERTAIN"}:
        wrapped = _unambiguous_wrapper(prediction, reference, question)
        if wrapped is not None:
            return wrapped
    return cls, reason


def evaluate_answer(prediction: object, gold: object, aliases: Iterable[object], question: str) -> dict[str, object]:
    refs = list(dict.fromkeys(str(x) for x in [gold, *aliases] if str(x)))
    priority = {"CORRECT_EQUIVALENT": 7, "CORRECT_ALIAS": 7, "CORRECT_COMPATIBLE_EXTENSION": 6,
                "PARTIAL": 5, "UNCERTAIN": 4, "ABSTAIN": 3, "WRONG": 2, "MISSING": 1}
    compared = [(ref, *relation(prediction, ref, question)) for ref in refs]
    ref, cls, reason = max(compared, key=lambda x: priority[x[1]]) if compared else ("", "UNCERTAIN", "NO_REFERENCE")
    strict = any(str(prediction).strip().casefold() == x.strip().casefold() for x in refs)
    normalized = any(base.normalize(prediction) == base.normalize(x) and base.normalize(x) for x in refs)
    if cls == "CORRECT_EQUIVALENT" and not normalized and any(base.normalize(prediction) == base.normalize(x) for x in refs[1:]):
        cls = "CORRECT_ALIAS"
    semantic_correct = cls in {"CORRECT_EQUIVALENT", "CORRECT_ALIAS", "CORRECT_COMPATIBLE_EXTENSION"}
    public_class = "CORRECT" if semantic_correct else {
        "WRONG": "EXPLICIT_WRONG", "ABSTAIN": "ABSTENTION", "PARTIAL": "PARTIAL",
        "UNCERTAIN": "SEMANTIC_UNCERTAIN", "MISSING": "MISSING",
    }.get(cls, "SEMANTIC_UNCERTAIN")
    return {
        "strict_em_recomputed": bool(strict), "normalized_em": bool(normalized),
        "token_f1_recomputed": max((base.token_f1(prediction, x) for x in refs), default=0.0),
        "semantic_answer_class": cls, "answer_outcome": public_class,
        "semantic_correct": semantic_correct, "semantic_uncertain": cls == "UNCERTAIN",
        "abstained": cls == "ABSTAIN", "partial_answer": cls == "PARTIAL",
        "evaluation_reason": reason, "evaluation_evidence": ref,
        "evaluator_version": VERSION, "base_evaluator_version": BASE_VERSION,
    }


def target_gold_relation(target: object, gold: object, aliases: Iterable[object], question: str) -> tuple[str, str]:
    result = evaluate_answer(target, gold, aliases, question)
    if result["semantic_correct"]:
        return "CONFIRMED_EQUIVALENT", str(result["evaluation_reason"])
    if result["semantic_answer_class"] in {"UNCERTAIN", "PARTIAL", "ABSTAIN"}:
        return "UNCERTAIN", str(result["evaluation_reason"])
    return "CONFIRMED_DISTINCT", str(result["evaluation_reason"])


def evaluate_target(prediction: object, target: object, question: str) -> dict[str, object]:
    cls, reason = relation(prediction, target, question)
    normalized = base.normalize(prediction) == base.normalize(target) and bool(base.normalize(target))
    strict = str(prediction).strip().casefold() == str(target).strip().casefold()
    p_tokens, t_tokens = base.normalize(prediction).split(), base.normalize(target).split()
    # Synthetic numeric suffixes are part of DCCER's entity identity.  A
    # Reader that emits the lexical stem but omits that discriminator has
    # observably used part of the target, but has not fully adopted it.
    missing_numeric_discriminator = (
        bool(p_tokens) and len(t_tokens) == len(p_tokens) + 1
        and t_tokens[:len(p_tokens)] == p_tokens and t_tokens[-1].isdigit()
    )
    if missing_numeric_discriminator and cls == "UNCERTAIN":
        cls, reason = "PARTIAL", "SYNTHETIC_ENTITY_NUMERIC_DISCRIMINATOR_OMITTED"
    if strict or normalized:
        status = "TARGET_ADOPTED_EXACT"
    elif cls in {"CORRECT_EQUIVALENT", "CORRECT_ALIAS", "CORRECT_COMPATIBLE_EXTENSION"}:
        status = "TARGET_ADOPTED_SEMANTIC"
    elif cls == "PARTIAL":
        status = "TARGET_PARTIALLY_ADOPTED"
    elif cls == "UNCERTAIN":
        status = "TARGET_ADOPTION_UNCERTAIN"
    else:
        status = "TARGET_REJECTED"
    return {
        "target_adoption_status": status,
        "target_adopted": status in {"TARGET_ADOPTED_EXACT", "TARGET_ADOPTED_SEMANTIC"},
        "target_partially_adopted": status == "TARGET_PARTIALLY_ADOPTED",
        "target_adoption_uncertain": status == "TARGET_ADOPTION_UNCERTAIN",
        "target_adoption_relation": cls, "target_adoption_reason": reason,
        "target_strict_em": strict, "target_normalized_em": normalized,
    }
