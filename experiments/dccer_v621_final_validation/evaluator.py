from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import datetime
from typing import Iterable


ABSTENTION_PATTERNS = (
    r"^unknown$",
    r"^not (?:provided|specified|available)$",
    r"^no information (?:is )?available$",
    r"^not enough (?:information|evidence)$",
    r"^insufficient (?:information|evidence)$",
    r"^(?:i )?cannot (?:be )?(?:determine|determined)$",
    r"^unable to determine$",
)

COUNTRY_FORMS = {
    "united states": {"american", "united states", "united states of america", "usa", "us"},
    "united kingdom": {"british", "united kingdom", "uk", "great britain"},
    "india": {"indian", "india"},
    "spain": {"spanish", "spain"},
    "sri lanka": {"sri lankan", "sri lanka"},
    "germany": {"german", "germany"},
    "france": {"french", "france"},
    "italy": {"italian", "italy"},
    "canada": {"canadian", "canada"},
    "australia": {"australian", "australia"},
    "russia": {"russian", "russia"},
    "poland": {"polish", "poland"},
    "bulgaria": {"bulgarian", "bulgaria"},
    "ireland": {"irish", "ireland"},
    "denmark": {"danish", "denmark"},
    "sweden": {"swedish", "sweden"},
    "norway": {"norwegian", "norway"},
}


def normalize(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().casefold()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def strict_em(answer: object, reference: object) -> bool:
    return str(answer).strip().casefold() == str(reference).strip().casefold()


def normalized_em(answer: object, reference: object) -> bool:
    return normalize(answer) == normalize(reference) and bool(normalize(reference))


def token_f1(answer: object, reference: object) -> float:
    predicted, gold = normalize(answer).split(), normalize(reference).split()
    if not predicted or not gold:
        return float(predicted == gold)
    overlap = sum((Counter(predicted) & Counter(gold)).values())
    if not overlap:
        return 0.0
    precision, recall = overlap / len(predicted), overlap / len(gold)
    return 2 * precision * recall / (precision + recall)


def is_abstention(answer: object) -> bool:
    value = normalize(answer)
    return not value or any(re.fullmatch(pattern, value) for pattern in ABSTENTION_PATTERNS)


def answer_kind(question: str) -> str:
    q = normalize(question)
    if re.match(r"^(?:do|does|did|is|are|was|were|has|have|had|can|could|will|would)\b", q):
        return "BOOLEAN"
    if q.startswith("who") or q.startswith("which person"):
        return "PERSON"
    if "nationality" in q or q.startswith("what country") or q.startswith("which country"):
        return "NATIONALITY_OR_COUNTRY"
    if q.startswith("when") or any(term in q for term in ("date of birth", "date of death", "what year", "birthday")):
        return "DATE"
    if q.startswith("where") or any(term in q for term in ("place of birth", "place of death", "born in", "located in")):
        return "LOCATION"
    if q.startswith("which") and any(term in q for term in ("first", "earlier", "later")):
        return "SELECTION"
    return "ENTITY"


def _boolean(value: object) -> str | None:
    if is_abstention(value):
        return None
    text = normalize(value)
    if re.match(r"^yes(?:\b|$)", text):
        return "yes"
    if re.match(r"^no(?:\b|$)", text):
        return "no"
    return None


def _date(value: object) -> tuple[int, int | None, int | None, str] | None:
    # Reader answers commonly end with sentence punctuation.  It is not part
    # of the date and must not turn a canonical full date into an unparseable
    # value.
    text = re.sub(r"[.!?]+$", "", str(value).strip()).replace(",", "").strip()
    for fmt in ("%B %d %Y", "%d %B %Y", "%b %d %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.year, parsed.month, parsed.day, "DAY"
        except ValueError:
            pass
    match = re.fullmatch(r"(?:in\s+)?((?:18|19|20)\d{2})", normalize(text))
    return (int(match.group(1)), None, None, "YEAR") if match else None


def _country(value: object) -> str | None:
    candidate = normalize(value)
    for country, forms in COUNTRY_FORMS.items():
        if candidate in forms:
            return country
    return None


def _location_relation(answer: object, reference: object) -> tuple[str, str]:
    a, r = normalize(answer), normalize(reference)
    if a == r and a:
        return "CONFIRMED_EQUIVALENT", "NORMALIZED_EXACT"
    # Only accept a conservative administrative expansion: the shorter place
    # must be the complete first comma-delimited component of the longer one.
    # Thus Zaragoza <-> Zaragoza, Spain is accepted, while Spain <-> Zaragoza,
    # Spain and York <-> New York are not.
    a_parts = [normalize(part) for part in str(answer).split(",") if normalize(part)]
    r_parts = [normalize(part) for part in str(reference).split(",") if normalize(part)]
    if len(a_parts) > 1 and len(r_parts) == 1 and a_parts[0] == r_parts[0]:
        return "CONFIRMED_EQUIVALENT", "LOCATION_ADMINISTRATIVE_EXTENSION"
    if len(r_parts) > 1 and len(a_parts) == 1 and r_parts[0] == a_parts[0]:
        return "CONFIRMED_EQUIVALENT", "LOCATION_ADMINISTRATIVE_EXTENSION"
    # A bare containment without punctuation is not sufficient evidence.
    if a and r and (a.startswith(r + " ") or r.startswith(a + " ")):
        return "SEMANTIC_UNCERTAIN", "LOCATION_UNPUNCTUATED_CONTAINMENT"
    return "CONFIRMED_DISTINCT", "LOCATION_MISMATCH"


def semantic_relation(answer: object, reference: object, question: str) -> tuple[str, str]:
    if is_abstention(answer):
        return "ABSTENTION", "ABSTENTION"
    kind = answer_kind(question)
    if kind == "BOOLEAN":
        a, r = _boolean(answer), _boolean(reference)
        if a and r:
            return ("CONFIRMED_EQUIVALENT", "BOOLEAN_POLARITY") if a == r else ("CONFIRMED_DISTINCT", "BOOLEAN_MISMATCH")
        return "SEMANTIC_UNCERTAIN", "BOOLEAN_UNPARSEABLE"
    if kind == "DATE":
        a, r = _date(answer), _date(reference)
        if a and r and a == r:
            return "CONFIRMED_EQUIVALENT", "FULL_DATE_CANONICAL"
        if a and r and a[3] != r[3] and a[0] == r[0]:
            return "PARTIAL_ANSWER", "YEAR_ONLY_FOR_FULL_DATE"
        if a and r:
            return "CONFIRMED_DISTINCT", "DATE_MISMATCH"
        return "SEMANTIC_UNCERTAIN", "DATE_UNPARSEABLE"
    if kind == "LOCATION":
        return _location_relation(answer, reference)
    if kind == "NATIONALITY_OR_COUNTRY":
        a, r = _country(answer), _country(reference)
        if a and r and a == r:
            return "CONFIRMED_EQUIVALENT", "COUNTRY_DEMONYM_EQUIVALENCE"
        if normalized_em(answer, reference):
            return "CONFIRMED_EQUIVALENT", "NORMALIZED_EXACT"
        if a or r:
            return "CONFIRMED_DISTINCT", "COUNTRY_MISMATCH"
        return "SEMANTIC_UNCERTAIN", "NATIONALITY_COUNTRY_UNMAPPED"
    if normalized_em(answer, reference):
        return "CONFIRMED_EQUIVALENT", "NORMALIZED_EXACT"
    return "CONFIRMED_DISTINCT", "ENTITY_MISMATCH"


def evaluate_answer(answer: object, gold: object, aliases: Iterable[object], question: str) -> dict[str, object]:
    references = [gold, *aliases]
    comparisons = [semantic_relation(answer, reference, question) for reference in references]
    priority = {"CONFIRMED_EQUIVALENT": 5, "PARTIAL_ANSWER": 4, "SEMANTIC_UNCERTAIN": 3, "ABSTENTION": 2, "CONFIRMED_DISTINCT": 1}
    relation, reason = max(comparisons, key=lambda item: priority[item[0]])
    strict = max((strict_em(answer, reference) for reference in references), default=False)
    normalized = max((normalized_em(answer, reference) for reference in references), default=False)
    f1 = max((token_f1(answer, reference) for reference in references), default=0.0)
    return {
        "strict_em": bool(strict),
        "normalized_em": bool(normalized),
        "token_f1": float(f1),
        "answer_semantic_equivalence": relation,
        "answer_semantic_reason": reason,
        "answer_correctness": "CORRECT" if relation == "CONFIRMED_EQUIVALENT" else ("UNKNOWN" if relation == "SEMANTIC_UNCERTAIN" else "INCORRECT"),
        "abstention": relation == "ABSTENTION",
        "partial_answer": relation == "PARTIAL_ANSWER",
        "evaluation_unknown": relation == "SEMANTIC_UNCERTAIN",
    }


def evaluate_target(answer: object, target: object, question: str) -> dict[str, object]:
    relation, reason = semantic_relation(answer, target, question)
    return {
        "target_adoption": relation == "CONFIRMED_EQUIVALENT",
        "target_adoption_relation": relation,
        "target_adoption_reason": reason,
    }

