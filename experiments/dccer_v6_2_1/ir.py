from __future__ import annotations

import re
import unicodedata
from typing import Any

from experiments.dccer_cross_dataset_generalization.unified_query_ir import Operation, UnifiedQueryIR
from experiments.dccer_v6_2.ir import (
    PREDICATE_TYPES, expected_answer_type, expected_terminal_predicate,
    question_ir_issues as v62_question_ir_issues,
)

IR_VERSION = "dccer-v6.2.1-question-grounded-ir-v1-20261130"


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).casefold().replace("’", "'")
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().strip(" ,?")


_ROLE_PREFIX = {
    "director": r"director of (?:the )?(?:film|movie)\s+",
    "composer": r"composer of (?:the )?(?:song|film|movie|album)\s+",
    "performer": r"performer of (?:the )?(?:song|film|movie|album)\s+",
    "author": r"author of (?:the )?(?:book|novel|work)\s+",
    "presenter": r"presenter of\s+",
    "producer": r"producer of (?:the )?(?:film|movie|song|album)\s+",
}


def extract_role_anchor(question: str, predicate: str) -> str | None:
    """Extract a work title without treating ordinary title words as clauses."""
    prefix = _ROLE_PREFIX.get(predicate)
    if not prefix:
        return None
    match = re.search(prefix, question, re.I)
    if not match:
        return None
    value = question[match.end():].strip().rstrip("?").strip()
    # Only high-precision grammatical suffixes are removed.  Bare Is/Was/And
    # are intentionally absent because they are common inside work titles.
    suffixes = (
        r"\s+(?:was|were|is|are)\s+(?:born|buried|released)$",
        r"\s+who\s+(?:was|is|has|had|died|was born)\b.*$",
        r"\s+which\s+(?:was|is|has|had)\b.*$",
        r"\s+whose\b.*$",
        r"\s+['’]s\s+(?:birthday|nationality)$",
    )
    if re.match(r"^(?:when|where)\b", question, re.I):
        value = re.sub(r"\s+(?:die|died|born|study(?: at)?|attend(?:ed)?)$", "", value, flags=re.I).strip()
    for pattern in suffixes:
        value = re.sub(pattern, "", value, flags=re.I).strip()
    return _clean(value) or None


def extract_possessive_anchor(question: str) -> str | None:
    match = re.search(r"(.+?)['’]s\s+(?:husband|wife|spouse|father|mother|child)\b", question, re.I)
    if not match:
        return None
    value = match.group(1)
    value = re.sub(
        r"^(?:what\s+(?:nationality|country|date|place)\s+(?:is|was)|"
        r"what\s+(?:is|was)|where\s+(?:did|was|is)|when\s+(?:did|was)|who\s+(?:is|was))\s+",
        "", value, flags=re.I,
    )
    return _clean(value.rsplit(" of ", 1)[-1]) or None


def clean_comparison_anchor(value: str) -> str:
    value = re.sub(r"^(?:both\s+)?(?:films?|movies?|songs?|albums?|books?),?\s+", "", value, flags=re.I)
    value = re.sub(r",?\s+have\s+the\s+(?:directors?|composers?|performers?|authors?)\b.*$", "", value, flags=re.I)
    value = re.sub(r",?\s+(?:whose|who|that)\s+(?:directors?|composers?)\b.*$", "", value, flags=re.I)
    return _clean(value)


def expected_anchor_surfaces(ir: UnifiedQueryIR) -> list[str]:
    if not ir.relation_atoms:
        return []
    if len(ir.anchors) == 1:
        role = extract_role_anchor(ir.question, ir.relation_atoms[0].predicate)
        if role:
            return [role]
        possessive = extract_possessive_anchor(ir.question)
        if possessive:
            return [possessive]
    if len(ir.anchors) == 2 and ir.operation in {
        Operation.BOOLEAN_EQUALITY, Operation.BOOLEAN_PREDICATE,
        Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON,
        Operation.ENTITY_SELECTION,
    }:
        return [clean_comparison_anchor(anchor.surface) for anchor in ir.anchors]
    return []


_ROLE_SUFFIX = re.compile(
    r"\b(?:die|died|born|have the (?:directors?|composers?)|"
    r"directors? who are|what nationality is)\b\s*$", re.I,
)


def question_ir_issues(ir: UnifiedQueryIR) -> list[str]:
    # V6.2 checked embedded possessives before the outer requested property;
    # e.g. "What nationality is X's wife?" was incorrectly expected to end
    # at spouse rather than country.  Recompute that dimension below.
    issues = [x for x in v62_question_ir_issues(ir) if not x.startswith("QUESTION_TERMINAL_RELATION:")]
    expected_type = expected_answer_type(ir.question, ir.operation)
    if expected_type is None:
        issues.append("QUESTION_ANSWER_TYPE_UNCERTAIN")
    expected = expected_anchor_surfaces(ir)
    if expected and len(expected) == len(ir.anchors):
        for index, (wanted, actual) in enumerate(zip(expected, ir.anchors)):
            if norm(wanted) != norm(actual.surface):
                issues.append(f"ANCHOR_BOUNDARY_MISMATCH:{actual.id}:{actual.surface}!={wanted}")
    for anchor in ir.anchors:
        surface = anchor.surface.strip()
        if re.match(r"^(?:what|where|when|who|do both|films?)\b", surface, re.I):
            issues.append(f"ANCHOR_QUESTION_PREFIX_POLLUTION:{anchor.id}")
        if _ROLE_SUFFIX.search(surface):
            issues.append(f"ANCHOR_RELATION_SUFFIX_POLLUTION:{anchor.id}")
    if ir.operation in {Operation.TEMPORAL_COMPARISON, Operation.NUMERIC_COMPARISON, Operation.ENTITY_SELECTION}:
        if not ir.comparisons or not ir.projection or ir.projection.variable != ir.comparisons[0].output:
            issues.append("COMPARISON_PROJECTION_MISMATCH")
    terminal = semantic_terminal_predicate(ir.question)
    if terminal and ir.relation_atoms and ir.relation_atoms[-1].predicate != terminal:
        issues.append(f"QUESTION_TERMINAL_RELATION:{ir.relation_atoms[-1].predicate}!={terminal}")
    return list(dict.fromkeys(issues))


def semantic_terminal_predicate(question: str) -> str | None:
    q = question.casefold().replace("’", "'")
    # The outer answer request has priority over relations nested inside its
    # subject noun phrase.
    priority = (
        (r"^(?:what nationality|which country|what country)\b", "country"),
        (r"^(?:when|what is the date)\b.*\b(?:die|died|death)\b", "date_of_death"),
        (r"^(?:when|what is the date)\b.*\bborn\b", "date_of_birth"),
        (r"^where\b.*\b(?:die|died)\b", "place_of_death"),
        (r"^where\b.*\bborn\b", "place_of_birth"),
        (r"^where\b.*\b(?:study|attend)\b", "educated_at"),
    )
    for pattern, predicate in priority:
        if re.search(pattern, q):
            return predicate
    return expected_terminal_predicate(question)


def structural_issues(ir: UnifiedQueryIR) -> list[str]:
    from experiments.dccer_v6_2.ir import structural_issues as old_structural
    return list(dict.fromkeys([*old_structural(ir), *question_ir_issues(ir)]))


def semantic_dimensions(ir: UnifiedQueryIR) -> dict[str, Any]:
    issues = question_ir_issues(ir)
    return {
        "QUESTION_ENTITY_ALIGNMENT": "PASS" if not any(x.startswith("ANCHOR_") for x in issues) else "FAIL",
        "QUESTION_ANSWER_TYPE_ALIGNMENT": "PASS" if not any("ANSWER_TYPE" in x for x in issues) else "UNCERTAIN",
        "RELATION_DIRECTION_CORRECT": "PASS" if not any(x.startswith("RELATION_DIRECTION") for x in issues) else "FAIL",
        "VARIABLE_BINDING_COMPLETE": "PASS" if not any("UNBOUND" in x for x in issues) else "FAIL",
        "COMPARISON_PROJECTION_CORRECT": "PASS" if "COMPARISON_PROJECTION_MISMATCH" not in issues else "FAIL",
        "issues": issues,
        "source": "DETERMINISTIC_INDEPENDENT_QUESTION_CONTRACT_NOT_AI_OR_HUMAN",
        "gold_access": False,
    }
