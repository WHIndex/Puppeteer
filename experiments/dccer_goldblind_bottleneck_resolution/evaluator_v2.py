from __future__ import annotations

import re
import unicodedata
from datetime import datetime


ABSTENTION_PATTERNS = (
    r"^unknown$", r"^not (?:provided|specified|available)$",
    r"^no information (?:is )?available$", r"^not enough (?:information|evidence)$",
    r"^insufficient (?:information|evidence)$", r"^cannot (?:be )?(?:determine|determined)$",
    r"^unable to determine$", r"^the (?:context|evidence) does not (?:say|provide|specify).*$",
)

COUNTRY_FORMS = {
    "united states": {"american", "united states", "united states of america", "usa", "us"},
    "united kingdom": {"british", "united kingdom", "uk", "great britain", "english", "scottish", "welsh"},
    "india": {"indian", "india"}, "france": {"french", "france"},
    "germany": {"german", "germany"}, "italy": {"italian", "italy"},
    "russia": {"russian", "russia"}, "canada": {"canadian", "canada"},
    "australia": {"australian", "australia"}, "poland": {"polish", "poland"},
    "bulgaria": {"bulgarian", "bulgaria"}, "spain": {"spanish", "spain"},
    "ireland": {"irish", "ireland"}, "denmark": {"danish", "denmark"},
    "sweden": {"swedish", "sweden"}, "norway": {"norwegian", "norway"},
}


def norm(value: object) -> str:
    s = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", s))


def is_abstention(answer: object) -> bool:
    a = norm(answer)
    return not a or any(re.fullmatch(p, a) for p in ABSTENTION_PATTERNS)


def answer_type(question: str) -> str:
    q = norm(question)
    # Final answer space takes precedence over relations used along the path.
    if re.match(r"^(?:was|were)\b", q) and " or " in q and any(x in q for x in ("born first", "born earlier", "born later", "died first", "died earlier", "died later")):
        return "PERSON"
    if q.startswith("which") and (any(x in q for x in (" film ", " movie ", " book ", " song ", " album ", " work ", " magazine ")) or any(x in q for x in (" first", " earlier", " later"))):
        return "WORK_SELECTION"
    if re.match(r"^(do|does|did|is|are|was|were|has|have|had|can|could|will|would)\b", q):
        return "BOOLEAN"
    if q.startswith("who") or q.startswith("which person"):
        return "PERSON"
    if "nationality" in q or q.startswith("what country") or q.startswith("which country"):
        return "NATIONALITY"
    if q.startswith("when") or any(x in q for x in ("date of birth", "date of death", "birthday", "what year")):
        return "EXACT_DATE"
    if q.startswith("where") or any(x in q for x in ("place of birth", "place of death", "born in", "located in")):
        return "LOCATION"
    return "UNSUPPORTED"


def boolean_value(value: object) -> str | None:
    if is_abstention(value):
        return None
    s = norm(value)
    if re.match(r"^yes(?:\b|$)", s): return "yes"
    if re.match(r"^no(?:\b|$)", s): return "no"
    return None


def country_key(value: object) -> str | None:
    n = norm(value)
    for country, forms in COUNTRY_FORMS.items():
        if n in forms: return country
    return None


def date_key(value: object):
    s = str(value).strip().replace(",", "")
    for fmt in ("%B %d %Y", "%d %B %Y", "%b %d %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(s, fmt)
            return (d.year, d.month, d.day, "DAY")
        except ValueError:
            pass
    n = norm(s)
    m = re.fullmatch(r"(?:in )?((?:18|19|20)\d{2})", n)
    return (int(m.group(1)), None, None, "YEAR") if m else None


def _strip_person_honorifics(value: object) -> str:
    parts = norm(value).split()
    while parts and parts[0] in {"sir", "dame", "dr", "doctor", "king", "queen", "prince", "princess", "saint", "st"}:
        parts.pop(0)
    while parts and parts[-1] in {"jr", "sr", "ii", "iii", "iv"}:
        parts.pop()
    return " ".join(parts)


def semantic_equal(answer: object, reference: object, kind: str):
    if is_abstention(answer): return False, "ABSTENTION"
    a, r = norm(answer), norm(reference)
    if not r: return False, "EMPTY_REFERENCE"
    if kind == "BOOLEAN":
        av, rv = boolean_value(answer), boolean_value(reference)
        return (bool(av and rv and av == rv), "BOOLEAN_POLARITY" if av and av == rv else "BOOLEAN_MISMATCH")
    if kind == "NATIONALITY":
        ak, rk = country_key(answer), country_key(reference)
        if ak and rk and ak == rk: return True, "COUNTRY_DEMONYM_EQUIVALENCE"
    if kind == "EXACT_DATE":
        ak, rk = date_key(answer), date_key(reference)
        if ak and rk and ak == rk: return True, "DATE_CANONICAL"
    if a == r: return True, "NORMALIZED_EXACT"
    if kind == "PERSON" and _strip_person_honorifics(answer) == _strip_person_honorifics(reference):
        return True, "PERSON_HONORIFIC_ALIAS"
    # Administrative qualifiers are accepted only when one side is an exact
    # comma-like expansion. City-country substitutions are deliberately not.
    if kind == "LOCATION" and (a.startswith(r + " ") or r.startswith(a + " ")):
        extra = (a[len(r):] if a.startswith(r) else r[len(a):]).strip().split()
        if extra and len(extra) <= 3:
            return True, "LOCATION_ADMIN_QUALIFIER"
    return False, "SEMANTIC_MISMATCH"


def target_type_valid(question: str, target: str, target_type: str):
    expected = answer_type(question); tt = norm(target_type).upper().replace(" ", "_")
    if expected == "BOOLEAN": ok = boolean_value(target) is not None
    elif expected == "EXACT_DATE": ok = tt in {"EXACT_DATE", "DATE", "YEAR"} and date_key(target) is not None
    elif expected == "NATIONALITY": ok = tt in {"COUNTRY", "NATIONALITY"} and bool(norm(target)) and not norm(target).isdigit()
    elif expected == "LOCATION": ok = tt in {"COUNTRY", "LOCATION", "PLACE", "CITY"}
    elif expected == "PERSON": ok = tt == "PERSON"
    elif expected == "WORK_SELECTION": ok = tt in {"WORK", "FILM", "TITLE", "MOVIE", "BOOK", "SONG", "ALBUM"}
    else: ok = False
    return ok, expected


def gold_status(question: str, gold: str):
    kind = answer_type(question)
    if kind == "UNSUPPORTED": return "REQUIRES_HUMAN_REVIEW", kind
    if is_abstention(gold): return "GOLD_SEMANTIC_AMBIGUITY", kind
    if kind == "BOOLEAN" and boolean_value(gold) is None: return "GOLD_TYPE_MISMATCH", kind
    if kind == "EXACT_DATE" and date_key(gold) is None: return "GOLD_TYPE_MISMATCH", kind
    if kind == "NATIONALITY" and country_key(gold) is None: return "REQUIRES_HUMAN_REVIEW", kind
    return "GOLD_VALID", kind
