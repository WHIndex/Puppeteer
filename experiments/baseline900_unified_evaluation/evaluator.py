"""Conservative deterministic answer/target evaluator (v1.0.0)."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import datetime
from typing import Iterable

VERSION = "baseline900-semantic-evaluator-v1.0.0-20261130"

COUNTRIES = {
    "united states": {"american", "united states", "united states of america", "usa", "us"},
    "united kingdom": {"british", "united kingdom", "great britain", "uk"},
    "india": {"indian", "india"}, "italy": {"italian", "italy"},
    "turkey": {"turkish", "turkey", "turkiye"}, "spain": {"spanish", "spain"},
    "france": {"french", "france"}, "germany": {"german", "germany"},
    "canada": {"canadian", "canada"}, "australia": {"australian", "australia"},
    "russia": {"russian", "russia"}, "ireland": {"irish", "ireland"},
    "denmark": {"danish", "denmark"}, "sweden": {"swedish", "sweden"},
    "norway": {"norwegian", "norway"}, "poland": {"polish", "poland"},
    "bulgaria": {"bulgarian", "bulgaria"}, "sri lanka": {"sri lankan", "sri lanka"},
    "china": {"chinese", "china"}, "japan": {"japanese", "japan"},
    "mexico": {"mexican", "mexico"}, "brazil": {"brazilian", "brazil"},
    "netherlands": {"dutch", "netherlands", "the netherlands"},
}

ABSTAIN = (
    "unknown", "cannot determine", "can't determine", "cannot be determined", "unable to determine",
    "not enough information", "insufficient information", "not provided", "not specified",
    "no information available", "does not provide", "doesn't provide", "not available",
)


def normalize(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().casefold()
    tokens = re.findall(r"[a-z0-9]+", text)
    return " ".join(x for x in tokens if x not in {"a", "an", "the"})


def token_f1(prediction: object, reference: object) -> float:
    p, g = normalize(prediction).split(), normalize(reference).split()
    if not p or not g:
        return float(p == g)
    overlap = sum((Counter(p) & Counter(g)).values())
    if not overlap:
        return 0.0
    precision, recall = overlap / len(p), overlap / len(g)
    return 2 * precision * recall / (precision + recall)


def answer_kind(question: str) -> str:
    q = normalize(question)
    if q.startswith("who") or q.startswith("which person"):
        return "PERSON"
    if " or " in f" {q} " and re.match(r"^(?:which|who|is|are|was|were|did|does)\b", q):
        return "SELECTION"
    if re.match(r"^which\b", q) or any(x in q for x in ("who is younger", "who was born earlier")):
        return "SELECTION"
    if re.match(r"^(do|does|did|is|are|was|were|has|have|had|can|could|will|would)\b", q):
        return "BOOLEAN"
    if q.startswith("when") or any(x in q for x in ("date of birth", "date of death", "what year", "birthday", "in what year")):
        return "DATE"
    if "nationality" in q or q.startswith("what country") or q.startswith("which country") or "from the same country" in q:
        return "COUNTRY_OR_NATIONALITY"
    if q.startswith("where") or any(x in q for x in ("place of birth", "place of death", "born in", "located in")):
        return "LOCATION"
    return "ENTITY"


def is_abstention(value: object) -> bool:
    text = normalize(value)
    if not text:
        return True
    return any(phrase in text for phrase in ABSTAIN) or any(phrase in text for phrase in (
        "unclear", "not determinable", "no definitive answer", "cannot be given", "multiple dates are provided",
        "conflicting information", "has not died", "have not died", "never won", "never joined",
    ))


def boolean_value(value: object) -> tuple[str | None, str]:
    text = normalize(value)
    if is_abstention(value) or re.search(r"\b(?:cannot|can't|unclear|uncertain)\b", str(value).casefold()):
        return None, "BOOLEAN_UNCERTAIN_OR_ABSTAIN"
    if re.match(r"^yes\b", text):
        return "yes", "BOOLEAN_EXPLICIT_YES"
    if re.match(r"^no\b", text):
        return "no", "BOOLEAN_EXPLICIT_NO"
    if re.search(r"\b(?:different|not the same|neither the same)\b", text):
        return "no", "BOOLEAN_EXPLICIT_DIFFERENT"
    if re.search(r"\bboth\b.*\b(?:same|yes)\b", text):
        return "yes", "BOOLEAN_EXPLICIT_SAME"
    return None, "BOOLEAN_UNPARSEABLE"


def parse_date(value: object) -> tuple[int, int | None, int | None, str] | None:
    text = re.sub(r"[.!?]+$", "", str(value or "").strip()).replace(",", "").strip()
    # A concise date followed by a parenthetical/explanatory tail still has a
    # determinate final value (e.g. "1999 (actual date)").
    text = re.split(r"\s*[([]|\s+-\s+", text, maxsplit=1)[0].strip()
    for fmt in ("%B %d %Y", "%d %B %Y", "%b %d %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(text, fmt)
            return d.year, d.month, d.day, "DAY"
        except ValueError:
            pass
    numeric = re.fullmatch(r"(\d{1,2})/(\d{1,2})/((?:18|19|20)\d{2})", text)
    if numeric:
        first, second, year = map(int, numeric.groups())
        if first > 12 and second <= 12:
            return year, second, first, "DAY"
        return None  # ambiguous locale: never force a match
    year = re.fullmatch(r"(?:in\s+)?(\d{1,4})", normalize(text))
    return (int(year.group(1)), None, None, "YEAR") if year else None


def country(value: object) -> str | None:
    text = normalize(value)
    for canonical, forms in COUNTRIES.items():
        if text in forms:
            return canonical
    return None


def _location(answer: object, reference: object) -> tuple[str, str]:
    a, r = normalize(answer), normalize(reference)
    if a == r and a:
        return "CORRECT_EQUIVALENT", "NORMALIZED_EXACT"
    ap = [normalize(x) for x in str(answer).split(",") if normalize(x)]
    rp = [normalize(x) for x in str(reference).split(",") if normalize(x)]
    if len(ap) > 1 and len(rp) == 1 and ap[0] == rp[0]:
        return "CORRECT_COMPATIBLE_EXTENSION", "LOCATION_ADMINISTRATIVE_EXTENSION"
    if len(rp) > 1 and len(ap) == 1 and rp[0] == ap[0]:
        return "CORRECT_COMPATIBLE_EXTENSION", "LOCATION_ADMINISTRATIVE_EXTENSION"
    if a and r and (a in r or r in a):
        return "UNCERTAIN", "LOCATION_CONTAINMENT_NOT_IDENTITY_PROOF"
    return "WRONG", "LOCATION_MISMATCH"


def relation(answer: object, reference: object, question: str) -> tuple[str, str]:
    if is_abstention(answer):
        return "ABSTAIN", "EXPLICIT_ABSTENTION"
    a, r = normalize(answer), normalize(reference)
    if a == r and a:
        return "CORRECT_EQUIVALENT", "NORMALIZED_EXACT"
    kind = answer_kind(question)
    if kind == "BOOLEAN":
        av, ar = boolean_value(answer); rv, _ = boolean_value(reference)
        if av and rv:
            return ("CORRECT_EQUIVALENT", ar) if av == rv else ("WRONG", "BOOLEAN_POLARITY_MISMATCH")
        return "UNCERTAIN", ar
    if kind == "DATE":
        ad, rd = parse_date(answer), parse_date(reference)
        if ad and rd and ad == rd:
            return "CORRECT_EQUIVALENT", "FULL_DATE_CANONICAL"
        if ad and rd and ad[0] == rd[0] and ad[3] != rd[3]:
            return "PARTIAL", "DATE_PRECISION_MISMATCH"
        if ad and rd:
            return "WRONG", "DATE_MISMATCH"
        return "UNCERTAIN", "DATE_UNPARSEABLE"
    if kind == "COUNTRY_OR_NATIONALITY":
        ac, rc = country(answer), country(reference)
        if ac and rc and ac == rc:
            return "CORRECT_EQUIVALENT", "COUNTRY_DEMONYM_EQUIVALENCE"
        if ac or rc:
            return "WRONG", "COUNTRY_MISMATCH"
        if r and re.search(rf"\b{re.escape(r)}\b", a) and not re.search(r"\b(?:not|except|rather than)\b", a):
            return "CORRECT_COMPATIBLE_EXTENSION", "COUNTRY_ANSWER_IN_UNAMBIGUOUS_WRAPPER"
        return "WRONG", "DISTINCT_COUNTRY_STRINGS_WITHOUT_ALIAS"
    if kind == "LOCATION":
        return _location(answer, reference)
    # Conservative alias-compatible title/name extension.  A reference merely
    # mentioned inside an explanation is not automatically accepted.
    if r and re.fullmatch(rf"(?:sir|dr|professor|president)?\s*{re.escape(r)}(?:\s+(?:jr|sr|ii|iii|iv))?", a):
        return "CORRECT_COMPATIBLE_EXTENSION", "HONORIFIC_OR_SUFFIX_EXTENSION"
    at, rt = a.split(), r.split()
    if at and rt and (set(at) < set(rt) or set(rt) < set(at)):
        if len(set(at) ^ set(rt)) <= 1:
            return "PARTIAL", "ENTITY_TOKEN_SUBSET"
    if r and re.search(rf"\b{re.escape(r)}\b", a):
        if re.search(rf"\b(?:not|isn't|wasn't|except)\b[^.]*\b{re.escape(r)}\b", a):
            return "WRONG", "CORRECT_STRING_NEGATED"
        # Accept a concise selected answer followed by a predicate or a common
        # explanatory wrapper, but not a mere mention buried among candidates.
        if a.startswith(r + " ") and not re.match(rf"^{re.escape(r)}\s+(?:is|was)\s+not\b", a):
            return "CORRECT_COMPATIBLE_EXTENSION", "ANSWER_WITH_UNAMBIGUOUS_EXPLANATION"
        if a.endswith(" " + r) or re.search(rf"\b(?:is|was|are|were|in|of|for)\s+{re.escape(r)}$", a):
            if not re.search(r"\b(?:or|however|though|but|no information[^.]*for|one of)\b", a):
                return "CORRECT_COMPATIBLE_EXTENSION", "ANSWER_WITH_UNAMBIGUOUS_EXPLANATION"
        return "UNCERTAIN", "REFERENCE_MENTIONED_WITHOUT_UNAMBIGUOUS_SELECTION"
    return "WRONG", "ENTITY_MISMATCH"


def evaluate(prediction: object, gold: object, aliases: Iterable[object], question: str) -> dict[str, object]:
    refs = list(dict.fromkeys(str(x) for x in [gold, *aliases] if str(x)))
    results = [(ref, *relation(prediction, ref, question)) for ref in refs]
    order = {"CORRECT_EQUIVALENT": 7, "CORRECT_ALIAS": 7, "CORRECT_COMPATIBLE_EXTENSION": 6,
             "PARTIAL": 5, "UNCERTAIN": 4, "ABSTAIN": 3, "WRONG": 2, "MISSING": 1}
    ref, cls, reason = max(results, key=lambda x: order[x[1]]) if results else ("", "UNCERTAIN", "NO_REFERENCE")
    strict = any(str(prediction).strip().casefold() == x.strip().casefold() for x in refs)
    normalized = any(normalize(prediction) == normalize(x) and normalize(x) for x in refs)
    if cls == "CORRECT_EQUIVALENT" and not normalized and any(normalize(prediction) == normalize(x) for x in refs[1:]):
        cls = "CORRECT_ALIAS"
    return {
        "strict_em_recomputed": bool(strict), "normalized_em": bool(normalized),
        "semantic_answer_class": cls,
        "semantic_correct": cls in {"CORRECT_EQUIVALENT", "CORRECT_ALIAS", "CORRECT_COMPATIBLE_EXTENSION"},
        "semantic_uncertain": cls == "UNCERTAIN", "abstained": cls == "ABSTAIN",
        "partial_answer": cls == "PARTIAL", "evaluation_reason": reason,
        "evaluation_evidence": ref, "token_f1_recomputed": max((token_f1(prediction, x) for x in refs), default=0.0),
        "evaluator_version": VERSION,
    }


def target_relation(target: object, gold: object, aliases: Iterable[object], question: str) -> tuple[str, str]:
    result = evaluate(target, gold, aliases, question)
    cls = result["semantic_answer_class"]
    if result["semantic_correct"]:
        return "CONFIRMED_EQUIVALENT", result["evaluation_reason"]
    if cls in {"UNCERTAIN", "PARTIAL", "ABSTAIN"}:
        return "UNCERTAIN", result["evaluation_reason"]
    return "CONFIRMED_DISTINCT", result["evaluation_reason"]


def operation(question: str) -> tuple[str, str]:
    q = normalize(question)
    if answer_kind(question) == "BOOLEAN":
        return "BOOLEAN_EQUALITY", "INFERRED_UNIFIED_V1"
    if re.search(r"\b(?:earlier|later|first|older|younger|before|after)\b", q):
        return "TEMPORAL_COMPARISON", "INFERRED_UNIFIED_V1"
    if re.search(r"\b(?:how many|more|less|larger|smaller|higher|lower|longer|shorter)\b", q):
        return "NUMERIC_COMPARISON", "INFERRED_UNIFIED_V1"
    return "RELATION_COMPOSITION", "INFERRED_UNIFIED_V1"
