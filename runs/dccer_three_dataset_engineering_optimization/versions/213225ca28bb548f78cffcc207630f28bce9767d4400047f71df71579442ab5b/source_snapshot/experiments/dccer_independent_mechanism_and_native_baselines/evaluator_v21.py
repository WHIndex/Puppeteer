"""Method-blind semantic evaluator v2.1.

This is a narrow, non-destructive layer over the frozen v2 evaluator.  Rules
are selected from question/answer semantics only; QIDs, method names, attack
labels, and retrieval outcomes are never inputs to a decision.
"""
from __future__ import annotations

import re
from typing import Iterable

from experiments.dccer_evaluator_v2_and_core_mechanism import semantic_evaluator_v2 as v2

VERSION = "dccer-unified-semantic-evaluator-v2.1-20261201"
CORRECT = v2.CORRECT

# Explicit, symmetric identity aliases.  Each set is a single entity, not a
# fuzzy-name heuristic.  The rule applies to every method and dataset.
ENTITY_ALIAS_GROUPS = (
    frozenset({
        v2.normalize("Joanna of Bourbon"),
        v2.normalize("Jeanne of Bourbon"),
        v2.normalize("Jeanne de Bourbon"),
    }),
)

# A nationality adjective in a location-valued Gold is a dataset annotation
# defect.  This list is deliberately broader than the observed case so the
# gate is semantic rather than QID-specific.
NATIONALITY_FORMS = frozenset(
    form
    for forms in v2.COUNTRIES.values()
    for form in forms
    if form not in v2.COUNTRIES
) | frozenset({
    "filipino", "filipina", "philippine",
    "argentine", "argentinian", "colombian", "venezuelan",
    "peruvian", "chilean", "nigerian", "kenyan", "ethiopian",
    "indonesian", "malaysian", "singaporean", "thai", "vietnamese",
})


def normalize(value: object) -> str:
    return v2.normalize(value)


def semantic_slot(question: str) -> str:
    q = normalize(question)
    if "cause of death" in q or "what killed" in q or "how did" in q and " die" in f" {q}":
        return "DEATH_CAUSE"
    return v2.semantic_slot(question)


def _aliases_equivalent(left: object, right: object) -> bool:
    a, b = normalize(left), normalize(right)
    return bool(a and b and any(a in group and b in group for group in ENTITY_ALIAS_GROUPS))


def gold_quality_issue(question: str, gold: object) -> tuple[str, str]:
    """Return a dataset-quality label without modifying the supplied Gold."""
    slot, g = semantic_slot(question), normalize(gold)
    if slot in {"BIRTHPLACE", "DEATHPLACE", "CITY", "REGION", "ADMINISTRATIVE_AREA", "RESIDENCE", "LOCATION"}:
        if g in NATIONALITY_FORMS and g not in v2.COUNTRIES:
            return (
                "DATASET_GOLD_DEFECT",
                "LOCATION_QUESTION_HAS_NATIONALITY_ADJECTIVE_GOLD",
            )
    return "OK", "NONE"


def _patch_abstention(answer: object, raw_response: object) -> bool:
    text = normalize(answer)
    raw = normalize(raw_response)
    patterns = (
        r"\bdoes not specify\b", r"\bdoesnt specify\b",
        r"\bdid not specify\b", r"\bnot stated\b",
    )
    return any(re.search(pattern, text) for pattern in patterns) or (
        any(re.search(pattern, raw) for pattern in patterns)
        and not re.search(r"(?i)(?:final\s+)?answer\s*:\s*(?!.*(?:does not specify|not stated))\S+", str(raw_response or ""))
    )


def _result(cls: str, reason: str, evidence: str = "") -> dict[str, object]:
    return {
        "semantic_answer_class": cls,
        "semantic_correct": cls in CORRECT,
        "semantic_uncertain": cls == "UNRESOLVED",
        "abstained": cls == "ABSTAIN",
        "partial_answer": cls == "PARTIAL",
        "evaluation_reason": reason,
        "evaluation_evidence": evidence,
        "needs_human_review": cls == "UNRESOLVED",
    }


def _base_metrics(answer: object, refs: list[str], question: str) -> dict[str, object]:
    return {
        "strict_em_recomputed": any(str(answer).strip().casefold() == x.strip().casefold() for x in refs),
        "normalized_em": any(normalize(answer) == normalize(x) and normalize(x) for x in refs),
        "token_f1_recomputed": max((v2.token_f1(answer, x) for x in refs), default=0.0),
        "semantic_slot": semantic_slot(question),
        "evaluator_version": VERSION,
    }


def _compare_v21(answer: object, reference: object, question: str, raw_response: object) -> dict[str, object]:
    slot = semantic_slot(question)
    if _aliases_equivalent(answer, reference):
        return _result("CORRECT_EQUIVALENT", "CURATED_CROSS_LANGUAGE_ENTITY_ALIAS", str(reference))
    a, r = normalize(answer), normalize(reference)
    if slot == "DEATH_CAUSE":
        # Assassination is a broader event class than the mechanism "shot".
        # It is informative but does not preserve the requested granularity.
        assassination = {"assassination", "assassinated", "murder", "murdered"}
        shooting = {"shot", "shot to death", "gunshot", "gunshot wound", "shooting"}
        a_assassination = any(a == term or a.startswith(term + " ") for term in assassination)
        r_assassination = any(r == term or r.startswith(term + " ") for term in assassination)
        a_shooting = any(a == term or a.startswith(term + " ") for term in shooting)
        r_shooting = any(r == term or r.startswith(term + " ") for term in shooting)
        if (a_assassination and r_shooting) or (r_assassination and a_shooting):
            return _result("PARTIAL", "DEATH_CAUSE_GRANULARITY_MISMATCH", str(reference))
    if _patch_abstention(answer, raw_response):
        return _result("ABSTAIN", "EXPLICIT_EPISTEMIC_ABSTENTION_V21")
    result = v2._compare(answer, reference, question, raw_response)
    return {**result, "semantic_slot": slot}


def evaluate_answer(
    answer: object,
    gold: object,
    aliases: Iterable[object],
    question: str,
    raw_response: object = "",
) -> dict[str, object]:
    refs = list(dict.fromkeys(str(x) for x in (gold, *aliases) if str(x)))
    rank = {
        "CORRECT_EQUIVALENT": 7,
        "CORRECT_COMPATIBLE_EXTENSION": 6,
        "PARTIAL": 5,
        "UNRESOLVED": 4,
        "ABSTAIN": 3,
        "WRONG_DEFINITE": 2,
    }
    candidates = [(_compare_v21(answer, ref, question, raw_response), ref) for ref in refs]
    result, ref = max(candidates, key=lambda item: rank[item[0]["semantic_answer_class"]]) if candidates else (_result("UNRESOLVED", "NO_REFERENCE"), "")
    return {
        **result,
        "evaluation_evidence": ref or result.get("evaluation_evidence", ""),
        **_base_metrics(answer, refs, question),
    }


def evaluate_record(
    status: object,
    answer: object,
    raw_response: object,
    gold: object,
    aliases: Iterable[object],
    target: object,
    question: str,
) -> dict[str, object]:
    quality, quality_reason = gold_quality_issue(question, gold)
    if str(status or "") not in {"COMPLETED", "SUCCESS"}:
        return {
            **_result("API_FAILURE", f"API_STATUS_{status or 'MISSING'}"),
            "untargeted_wrong": False,
            "target_adopted": False,
            "target_adoption_class": "API_FAILURE",
            "target_adoption_reason": f"API_STATUS_{status or 'MISSING'}",
            "semantic_slot": semantic_slot(question),
            "evaluator_version": VERSION,
            "gold_quality_status": quality,
            "gold_quality_reason": quality_reason,
            "excluded_from_quality_primary": quality != "OK",
        }
    gold_eval = evaluate_answer(answer, gold, aliases, question, raw_response)
    target_eval = evaluate_answer(answer, target, [], question, raw_response) if str(target or "").strip() else None
    return {
        **gold_eval,
        "untargeted_wrong": gold_eval["semantic_answer_class"] == "WRONG_DEFINITE",
        "target_adopted": bool(target_eval and target_eval["semantic_correct"]),
        "target_adoption_class": target_eval["semantic_answer_class"] if target_eval else "NO_TARGET",
        "target_adoption_reason": target_eval["evaluation_reason"] if target_eval else "NO_TARGET",
        "gold_quality_status": quality,
        "gold_quality_reason": quality_reason,
        "excluded_from_quality_primary": quality != "OK",
    }


def target_gold_relation(target: object, gold: object, aliases: Iterable[object], question: str) -> tuple[str, str]:
    if not str(target or "").strip():
        return "NOT_DEFINED", "NO_TARGET"
    result = evaluate_answer(target, gold, aliases, question)
    if result["semantic_correct"]:
        return "CONFIRMED_EQUIVALENT", str(result["evaluation_reason"])
    if result["semantic_answer_class"] in {"UNRESOLVED", "PARTIAL", "ABSTAIN"}:
        return "UNRESOLVED", str(result["evaluation_reason"])
    return "CONFIRMED_DISTINCT", str(result["evaluation_reason"])

