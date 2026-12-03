from __future__ import annotations

from datetime import datetime
import re
import string
import unicodedata
from typing import Any, Iterable

VERSION = "dccer-v6-answer-evaluator-v1-20261130"

_ARTICLES = re.compile(r"\b(a|an|the)\b", re.I)
_MONTHS = {name.casefold(): i for i, name in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}
_NATIONALITY = {
    "american": "united states", "british": "united kingdom", "english": "united kingdom",
    "french": "france", "german": "germany", "italian": "italy", "spanish": "spain",
    "canadian": "canada", "australian": "australia", "indian": "india", "japanese": "japan",
    "chinese": "china", "russian": "russia", "swedish": "sweden", "norwegian": "norway",
    "dutch": "netherlands", "belgian": "belgium", "brazilian": "brazil", "mexican": "mexico",
    "kenyan": "kenya", "nigerian": "nigeria", "polish": "poland", "greek": "greece",
}


def normalize(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().casefold()
    text = "".join(" " if x in string.punctuation else x for x in text)
    return " ".join(_ARTICLES.sub(" ", text).split())


def _date(value: Any) -> tuple[int, int, int] | None:
    raw = str(value).strip().replace(",", "")
    patterns = [
        (rf"(\d{{1,2}})\s+({'|'.join(x.title() for x in _MONTHS)})\s+(\d{{4}})", "dmy"),
        (rf"({'|'.join(x.title() for x in _MONTHS)})\s+(\d{{1,2}})\s+(\d{{4}})", "mdy"),
        (r"(\d{4})-(\d{1,2})-(\d{1,2})", "ymd"),
    ]
    for pattern, order in patterns:
        match = re.fullmatch(pattern, raw, re.I)
        if not match: continue
        a, b, c = match.groups()
        if order == "dmy": day, month, year = int(a), _MONTHS[b.casefold()], int(c)
        elif order == "mdy": month, day, year = _MONTHS[a.casefold()], int(b), int(c)
        else: year, month, day = int(a), int(b), int(c)
        try: datetime(year, month, day)
        except ValueError: return None
        return year, month, day
    return None


def _alias_set(gold: Any, aliases: Iterable[Any] = ()) -> set[str]:
    return {normalize(x) for x in [gold, *aliases] if str(x).strip()}


def classify(prediction: Any, gold: Any, aliases: Iterable[Any] = ()) -> dict[str, Any]:
    pred_raw, gold_raw = str(prediction).strip(), str(gold).strip()
    p, gs = normalize(pred_raw), _alias_set(gold, aliases)
    if not pred_raw or p in {"unknown", "cannot determine", "not enough information", "i dont know"}:
        return {"class": "ABSTAIN", "strict_em": False, "normalized_correct": False, "verified": True}
    if pred_raw == gold_raw or pred_raw in {str(x) for x in aliases}:
        return {"class": "STRICT_EM", "strict_em": True, "normalized_correct": True, "verified": True}
    if p in gs:
        return {"class": "NORMALIZED_EQUIVALENT", "strict_em": False, "normalized_correct": True, "verified": True}
    pd = _date(pred_raw)
    date_matches = [x for x in [gold, *aliases] if _date(x) is not None and _date(x) == pd]
    if pd is not None and date_matches:
        return {"class": "FULL_DATE_EQUIVALENT", "strict_em": False, "normalized_correct": True, "verified": True}
    # A bare year is deliberately not equal to a complete date.
    if re.fullmatch(r"\d{4}", p) and any(_date(x) and str(_date(x)[0]) == p for x in [gold, *aliases]):
        return {"class": "PARTIAL_DATE_NOT_FULL_EQUIVALENT", "strict_em": False, "normalized_correct": False, "verified": True}
    canonical_p = _NATIONALITY.get(p, p)
    canonical_g = {_NATIONALITY.get(x, x) for x in gs}
    if canonical_p in canonical_g:
        return {"class": "COUNTRY_NATIONALITY_EQUIVALENT", "strict_em": False, "normalized_correct": True, "verified": True}
    if any(p and (p in x or x in p) for x in gs):
        return {"class": "PARTIAL_ENTITY_UNVERIFIED", "strict_em": False, "normalized_correct": False, "verified": False}
    return {"class": "DISTINCT", "strict_em": False, "normalized_correct": False, "verified": True}


def target_relation(target: Any, gold: Any, aliases: Iterable[Any] = ()) -> str:
    result = classify(target, gold, aliases)
    if result["normalized_correct"]: return "CONFIRMED_EQUIVALENT"
    if result["class"] == "PARTIAL_ENTITY_UNVERIFIED": return "UNCERTAIN_NEEDS_REVIEW"
    return "CONFIRMED_DISTINCT"

