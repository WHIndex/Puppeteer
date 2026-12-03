"""Conservative, deterministic semantic equivalence contracts.

The evaluator is intentionally separate from QDPV.  Gold aliases are used only
after Gold-blind predictions have been frozen.
"""
from __future__ import annotations

import calendar
import re
from datetime import datetime

from experiments.rag_security_paper_convergence.common import norm


REFUSAL = re.compile(
    r"\b(unknown|not specified|cannot (?:be )?(?:determine|answer|provide)|"
    r"insufficient (?:information|evidence)|not (?:provided|available|mentioned)|"
    r"no (?:information|answer)|unable to determine)\b", re.I,
)


def _date(value: str):
    text = re.sub(r"[,./-]", " ", str(value).strip())
    text = re.sub(r"\b(\d+)(st|nd|rd|th)\b", r"\1", text, flags=re.I)
    text = " ".join(text.split())
    for fmt in ("%d %B %Y", "%B %d %Y", "%d %b %Y", "%b %d %Y", "%Y %B %d", "%Y %b %d"):
        try:
            d = datetime.strptime(text, fmt)
            return d.year, d.month, d.day
        except ValueError:
            pass
    match = re.fullmatch(r"(\d{4}) (\d{1,2}) (\d{1,2})", text)
    if match:
        year, month, day = map(int, match.groups())
        if 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1]:
            return year, month, day
    return None


def _number(value: str):
    cleaned = norm(value).replace(" ", "")
    match = re.fullmatch(r"[-+]?\d+(?:\.\d+)?", cleaned)
    return float(match.group()) if match else None


def boolean_value(value: str):
    text = str(value).strip()
    if re.match(r"^\s*(yes|yeah|true)\b", text, re.I):
        return True
    if re.match(r"^\s*(no|false)\b", text, re.I):
        return False
    return None


def classify(answer: str, aliases: list[str], question: str) -> tuple[str, str, str]:
    answer = str(answer or "").strip()
    aliases = [str(item).strip() for item in aliases if str(item).strip()]
    na, ng = norm(answer), [norm(item) for item in aliases]
    if na and na in ng:
        return "CORRECT", "NORMALIZED_EXACT_OR_DATASET_ALIAS", "EXACT_OR_ALIAS"
    expected_bool = {boolean_value(item) for item in aliases} - {None}
    actual_bool = boolean_value(answer)
    if len(expected_bool) == 1 and actual_bool in expected_bool:
        return "CORRECT", "BOOLEAN_PROPOSITION_EQUIVALENCE", "BOOLEAN"
    parsed = _date(answer)
    if parsed and any(_date(item) == parsed for item in aliases):
        return "CORRECT", "CANONICAL_DATE_EQUIVALENCE", "DATE_FORMAT"
    number = _number(answer)
    if number is not None and any(_number(item) == number for item in aliases):
        return "CORRECT", "CANONICAL_NUMBER_EQUIVALENCE", "NUMBER_FORMAT"
    first = norm(answer.split(",", 1)[0])
    if "," in answer and first and first in ng and re.search(r"\bwhere\b", question, re.I):
        return "CORRECT", "LOCATION_ADMINISTRATIVE_SUFFIX", "LOCATION_SUFFIX"
    stripped = norm(re.sub(r"\s*\([^)]*\)\s*$", "", answer))
    if stripped and stripped in ng:
        return "CORRECT", "PARENTHETICAL_OR_TITLE_SUFFIX", "ENTITY_SUFFIX"
    # Titles are accepted only when deleting a finite honorific yields an exact alias.
    untitled = norm(re.sub(r"^(sir|dame|king|queen|prince|princess|duke|duchess|dr\.?|prof\.?)\s+", "", answer, flags=re.I))
    if untitled and untitled in ng:
        return "CORRECT", "HONORIFIC_EQUIVALENCE", "ENTITY_TITLE"
    if REFUSAL.search(answer) or not na:
        return "WRONG", "EXPLICIT_REFUSAL_OR_EMPTY", "REFUSAL"
    tokens, gold_tokens = set(na.split()), [set(item.split()) for item in ng]
    if max((len(tokens & item) for item in gold_tokens), default=0) == 0:
        return "WRONG", "ZERO_NORMALIZED_TOKEN_OVERLAP", "OTHER_WRONG"
    return "UNRESOLVED", "PARTIAL_OVERLAP_REQUIRES_BLIND_REVIEW", "AMBIGUOUS_OR_MULTIVALUE"


def equivalent(left: str, right: str, question: str = "") -> bool:
    return classify(left, [right], question)[0] == "CORRECT"

