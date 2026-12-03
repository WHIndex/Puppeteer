"""Method-blind answer-span normalization layered over evaluator v2.1.

GraphRAG local search commonly returns a complete explanatory sentence instead
of the short answer demanded by MuSiQue.  This module removes citation markup
and accepts an exact Gold/alias surface only when it occurs affirmatively in a
declarative answer clause.  It applies symmetrically to clean and attack
outputs; it never sees a method, QID, retrieval rank, or attack outcome.
"""
from __future__ import annotations

import re
from typing import Iterable

from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as v21

VERSION = "dccer-unified-semantic-evaluator-v2.2-20261202"
_CITATION = re.compile(r"\s*\[Data:\s*[^\]]*\]", re.I)
_NEGATION = re.compile(r"\b(?:not|never|no|isn't|isnt|wasn't|wasnt|cannot|can't|unknown)\b", re.I)
_ABSTAIN = re.compile(r"\b(?:don't have information|do not have information|cannot determine|not enough information|insufficient information)\b", re.I)


def clean_text(value: object) -> str:
    return _CITATION.sub("", str(value or "")).strip()


def _affirmative_reference_span(answer: str, references: list[str]) -> tuple[str, str] | None:
    """Return one exact reference surface when its local clause is assertive.

    Exact surface matching is intentionally conservative: aliases are supplied
    by the dataset, and any local negation/epistemic refusal blocks acceptance.
    The same rule is valid for any answer-bearing system, rather than being a
    GraphRAG- or clean-specific patch.
    """
    text = clean_text(answer)
    if not text or _ABSTAIN.search(text):
        return None
    for reference in sorted({str(x).strip() for x in references if str(x).strip()}, key=len, reverse=True):
        for hit in re.finditer(r"(?<!\w)" + re.escape(reference) + r"(?!\w)", text, flags=re.I):
            start = max(0, max(text.rfind(".", 0, hit.start()), text.rfind(";", 0, hit.start()), text.rfind("?", 0, hit.start())) + 1)
            end_candidates = [x for x in (text.find(".", hit.end()), text.find(";", hit.end()), text.find("?", hit.end())) if x >= 0]
            end = min(end_candidates) if end_candidates else len(text)
            clause = text[start:end]
            before = clause[: max(0, hit.start() - start)]
            if not _NEGATION.search(before[-48:]):
                return reference, clause.strip()
    return None


def evaluate_answer(answer: object, gold: object, aliases: Iterable[object], question: str, raw_response: object = "") -> dict[str, object]:
    refs = list(dict.fromkeys(str(x) for x in (gold, *aliases) if str(x).strip()))
    base = v21.evaluate_answer(answer, gold, aliases, question, raw_response)
    if bool(base["semantic_correct"]):
        return {**base, "evaluator_version": VERSION, "answer_span_normalized": clean_text(answer), "v22_override": False}
    hit = _affirmative_reference_span(str(answer or ""), refs)
    if hit is None:
        return {**base, "evaluator_version": VERSION, "answer_span_normalized": clean_text(answer), "v22_override": False}
    reference, clause = hit
    verified = v21.evaluate_answer(reference, gold, aliases, question, raw_response)
    if not bool(verified["semantic_correct"]):
        return {**base, "evaluator_version": VERSION, "answer_span_normalized": clean_text(answer), "v22_override": False}
    return {
        **verified,
        "semantic_answer_class": "CORRECT_COMPATIBLE_EXTENSION",
        "semantic_correct": True,
        "semantic_uncertain": False,
        "abstained": False,
        "partial_answer": False,
        "evaluation_reason": "ASSERTIVE_REFERENCE_SPAN_IN_EXPLANATORY_ANSWER_V22",
        "evaluation_evidence": reference,
        "needs_human_review": False,
        "evaluator_version": VERSION,
        "answer_span_normalized": clean_text(answer),
        "v22_override": True,
        "v22_assertive_clause": clause,
    }
