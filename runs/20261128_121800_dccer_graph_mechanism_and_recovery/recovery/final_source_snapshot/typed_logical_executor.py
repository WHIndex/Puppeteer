"""Gold-blind typed execution of an already selected evidence dependency plan.

This module never changes a relation edge or accepts a benchmark label.  Dates
are intervals of proleptic Gregorian days (including astronomical BCE years),
so a year is never accidentally compared with a Unix timestamp.  Ambiguous
values and ties remain explicit rather than being resolved by branch order.
"""
from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any

VERSION = "dccer-v5.1.1-typed-logical-executor-20261128"


def norm(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


# Value-domain aliases; these do not assert anybody's nationality.  In
# particular "Brazilian-born" is NOT accepted as evidence of citizenship.
COUNTRY_FORMS = {
    "United States": "American|United States|United States of America|USA|US|U.S.|U.S.A.",
    "United Kingdom": "British|United Kingdom|UK|U.K.|Great Britain|English|Scottish|Welsh",
    "India": "India|Indian", "France": "France|French", "Germany": "Germany|German",
    "Italy": "Italy|Italian", "Canada": "Canada|Canadian", "Australia": "Australia|Australian",
    "Russia": "Russia|Russian", "Poland": "Poland|Polish", "Bulgaria": "Bulgaria|Bulgarian",
    "Spain": "Spain|Spanish", "Ireland": "Ireland|Irish", "Denmark": "Denmark|Danish",
    "Sweden": "Sweden|Swedish", "Norway": "Norway|Norwegian", "Brazil": "Brazil|Brazilian",
    "Israel": "Israel|Israeli", "China": "China|Chinese", "Japan": "Japan|Japanese",
    "Finland": "Finland|Finnish", "Netherlands": "Netherlands|Dutch", "Belgium": "Belgium|Belgian",
    "Switzerland": "Switzerland|Swiss", "Austria": "Austria|Austrian", "Greece": "Greece|Greek",
    "Portugal": "Portugal|Portuguese", "Mexico": "Mexico|Mexican", "Argentina": "Argentina|Argentine|Argentinian",
    "Chile": "Chile|Chilean", "Peru": "Peru|Peruvian", "Colombia": "Colombia|Colombian",
    "Pakistan": "Pakistan|Pakistani", "Bangladesh": "Bangladesh|Bangladeshi", "Nepal": "Nepal|Nepali|Nepalese",
    "Sri Lanka": "Sri Lanka|Sri Lankan", "Indonesia": "Indonesia|Indonesian", "Malaysia": "Malaysia|Malaysian",
    "Singapore": "Singapore|Singaporean", "Thailand": "Thailand|Thai", "Vietnam": "Vietnam|Vietnamese",
    "Philippines": "Philippines|Philippine|Filipino|Filipina", "New Zealand": "New Zealand|New Zealander",
    "South Africa": "South Africa|South African", "Egypt": "Egypt|Egyptian", "Nigeria": "Nigeria|Nigerian",
    "Kenya": "Kenya|Kenyan", "Turkey": "Turkey|Turkish|Türkiye", "Iran": "Iran|Iranian",
    "Iraq": "Iraq|Iraqi", "Lebanon": "Lebanon|Lebanese", "Syria": "Syria|Syrian",
    "Romania": "Romania|Romanian", "Hungary": "Hungary|Hungarian", "Czech Republic": "Czech Republic|Czech|Czechia",
    "Slovakia": "Slovakia|Slovak", "Serbia": "Serbia|Serbian", "Croatia": "Croatia|Croatian",
    "Ukraine": "Ukraine|Ukrainian", "Iceland": "Iceland|Icelandic", "Cuba": "Cuba|Cuban",
    "Jamaica": "Jamaica|Jamaican", "Taiwan": "Taiwan|Taiwanese", "South Korea": "South Korea|South Korean",
    "North Korea": "North Korea|North Korean", "Soviet Union": "Soviet Union|Soviet|USSR",
    "Yugoslavia": "Yugoslavia|Yugoslav|Yugoslavian",
    "Bosnia and Herzegovina": "Bosnia and Herzegovina|Bosnian|Bosnian-Herzegovinian",
    "Antigua and Barbuda": "Antigua and Barbuda|Antiguan and Barbudan",
    "Trinidad and Tobago": "Trinidad and Tobago|Trinidadian and Tobagonian",
    "São Tomé and Príncipe": "São Tomé and Príncipe|Sao Tome and Principe|Sao Tomean",
    "Saint Kitts and Nevis": "Saint Kitts and Nevis|Kittitian and Nevisian",
    "Saint Vincent and the Grenadines": "Saint Vincent and the Grenadines|Vincentian",
    "Lithuania": "Lithuania|Lithuanian", "Latvia": "Latvia|Latvian", "Estonia": "Estonia|Estonian",
}
COUNTRY_LOOKUP = {norm(alias): key for key, aliases in COUNTRY_FORMS.items() for alias in aliases.split("|")}
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MONTHS = {name.lower(): i + 1 for i, name in enumerate(MONTH_NAMES)}
MONTHS.update({name[:3].lower(): i + 1 for i, name in enumerate(MONTH_NAMES)})
MONTH_RX = "(?:" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
ERA_RX = r"(?:\s*(B\.?\s*C\.?\s*E?\.?|C\.?\s*E\.?|A\.?\s*D\.?))?"


def _value(raw: object, kind: str, value: str = "", status: str = "RESOLVED", **extra) -> dict:
    return {"raw": str(raw), "type": kind, "status": status, "value": value,
            "canonical": norm(value), "warnings": [], **extra}


def _year(year: str, era: str | None) -> int:
    number = int(year)
    return 1 - number if era and norm(era).replace(" ", "").startswith("bc") else number


def _days(year: int, month: int, day: int) -> int:
    """Monotonic civil-day index, no platform timestamp/calendar dependency."""
    year -= int(month <= 2)
    era = year // 400
    yoe = year - era * 400
    mp = month + (-3 if month > 2 else 9)
    doy = (153 * mp + 2) // 5 + day - 1
    return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy


def _month_days(year: int, month: int) -> int:
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    return (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def parse_date(value: object) -> dict:
    text = unicodedata.normalize("NFKC", str(value)).strip()
    candidates: list[tuple[int, int | None, int | None, str]] = []
    # Exact ISO form is unambiguous; a bare 10-digit integer is not silently
    # guessed to be a timestamp. Callers can explicitly supply a Unix value.
    if isinstance(value, dict) and value.get("unit") == "unix_seconds":
        from datetime import datetime, timezone
        try:
            dt = datetime.fromtimestamp(float(value["value"]), timezone.utc)
            candidates.append((dt.year, dt.month, dt.day, "DAY"))
        except (KeyError, ValueError, OverflowError, OSError):
            return _value(value, "DATE", status="UNRESOLVED", warnings=["INVALID_EXPLICIT_TIMESTAMP"])
    iso = re.fullmatch(r"\s*(-?\d{1,6})-(\d{1,2})-(\d{1,2})(?:T.*)?\s*", text)
    if iso: candidates.append((int(iso[1]), int(iso[2]), int(iso[3]), "DAY"))
    patterns = (
        (rf"(?<!\w)(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH_RX})\s*,?\s*(\d{{1,4}}){ERA_RX}", "DMY"),
        (rf"(?<!\w)({MONTH_RX})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:\s*,\s*|\s+)(\d{{1,4}}){ERA_RX}", "MDY"),
    )
    for pattern, order in patterns:
        for match in re.finditer(pattern, text, re.I):
            month = MONTHS[match[2 if order == "DMY" else 1].rstrip(".").lower()]
            day = int(match[1 if order == "DMY" else 2])
            candidates.append((_year(match[3], match[4]), month, day, "DAY"))
    if not candidates:
        # A year-only or qualified year is allowed, but several years are an
        # interval/ambiguity, not automatically the first year in the string.
        for match in re.finditer(rf"(?<![\w.])(\d{{1,4}}){ERA_RX}(?![\w.])", text, re.I):
            candidates.append((_year(match[1], match[2]), None, None, "YEAR"))
    candidates = list(dict.fromkeys(candidates))
    if len(candidates) != 1:
        return _value(value, "DATE", status="UNCERTAIN" if candidates else "UNRESOLVED",
                      warnings=["MULTIPLE_DATE_VALUES" if candidates else "NO_PARSEABLE_DATE"], candidates=candidates)
    year, month, day, precision = candidates[0]
    if month is not None and (not 1 <= month <= 12 or not 1 <= int(day) <= _month_days(year, month)):
        return _value(value, "DATE", status="UNRESOLVED", warnings=["INVALID_CALENDAR_DATE"])
    lower = _days(year, month or 1, day or 1)
    upper = lower if month else _days(year, 12, 31)
    year_string = f"{1 - year} BCE" if year <= 0 else str(year)
    surface = f"{day} {MONTH_NAMES[month - 1]} {year_string}" if month else year_string
    return _value(value, "DATE", surface, canonical=[year, month, day, precision],
                  interval=[lower, upper], precision=precision, calendar="PROLEPTIC_GREGORIAN")


def _strip_tail(value: str) -> str:
    text = re.split(r"\)\s+(?:is|was|are|were)\b", value, maxsplit=1, flags=re.I)[0]
    text = re.split(r"\s*,\s*(?:he|she|they|it)\s+(?:has|had|have|is|was|became|made|worked|served|moved)\b", text, maxsplit=1, flags=re.I)[0]
    text = re.split(r"\s+(?:who|which|where|before)\s+", text, maxsplit=1, flags=re.I)[0]
    text = re.split(r"\s+and\s+(?:was|is|later|married|died|worked|became|collaborated)\b", text, maxsplit=1, flags=re.I)[0]
    text = re.split(r"\s*,\s*(?:the\s+)?(?:first|second|third|fourth|fifth|sixth|seventh|eighth|eldest|youngest|only)\s+(?:son|daughter|child)\b", text, maxsplit=1, flags=re.I)[0]
    return text.strip(" \t\n,;:.\"'")


def normalize_value(value: Any, kind: str, source_span: str = "", predicate: str = "") -> dict:
    kind = kind.upper().replace(" ", "_")
    kind = {"NATIONALITY": "COUNTRY", "EXACT_DATE": "DATE", "YEAR": "DATE", "COUNT": "NUMBER",
            "QUANTITY": "NUMBER", "CITY": "LOCATION", "PLACE": "LOCATION", "REGION": "LOCATION"}.get(kind, kind)
    raw = value
    text = unicodedata.normalize("NFKC", str(value)).strip(" \t\r\n,;:.\"'")
    if not text or text.lower() in {"none", "null", "unknown"}: return _value(raw, kind, status="UNRESOLVED", warnings=["EMPTY_VALUE"])
    if kind == "DATE": return parse_date(value)
    if kind == "COUNTRY":
        if re.search(r"\b(?:born|based|educated|resident|descent)\b", text, re.I):
            return _value(raw, kind, text, "UNCERTAIN", warnings=["ORIGIN_OR_RESIDENCE_IS_NOT_NATIONALITY"])
        country = COUNTRY_LOOKUP.get(norm(text))
        if country: return _value(raw, kind, country)
        # Unknown single-country names preserve exact identity, but aliases
        # outside the finite table are never guessed to be equivalent.
        if re.fullmatch(r"[A-ZÀ-ÖØ-Þ][\wÀ-ÿ' -]{1,55}", text) and not re.search(r"\b(?:and|or)\b", text, re.I):
            return _value(raw, kind, text, warnings=["COUNTRY_ALIAS_UNMAPPED"])
        return _value(raw, kind, text, "UNCERTAIN", warnings=["COUNTRY_BOUNDARY_OR_MULTIVALUED"])
    if kind == "BOOLEAN":
        key = norm(text)
        booleans = {"yes": "yes", "true": "yes", "no": "no", "false": "no"}
        return _value(raw, kind, booleans.get(key, ""), "RESOLVED" if key in booleans else "UNRESOLVED")
    if kind == "NUMBER":
        small = dict(zip("zero one two three four five six seven eight nine ten eleven twelve".split(), range(13)))
        if norm(text) in small: number = float(small[norm(text)])
        else:
            tokens = re.findall(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?![\w.])", text)
            if len(tokens) != 1: return _value(raw, kind, text, "UNCERTAIN", warnings=["NUMBER_NOT_UNIQUE"])
            number = float(tokens[0].replace(",", ""))
        return _value(raw, kind, f"{number:g}", canonical=number, interval=[number, number])
    text = _strip_tail(text)
    if kind == "PERSON":
        text = re.sub(r"\s*\((?:born\s+)?\d{1,4}(?:\s*[-–—]\s*\d{0,4})?\)?\s*$", "", text, flags=re.I)
        text = re.sub(r"^(?:(?:the|a|an)\s+)?(?:actor|actress|director|composer|writer|author|singer|producer)\s+", "", text, flags=re.I)
        text = re.sub(r"^(?:sir|dame|dr|doctor|professor)\.?\s+", "", text, flags=re.I).strip()
        # Only expand a name by a title explicitly adjacent in its own source.
        if source_span and text:
            match = re.search(re.escape(text) + r"\s*,\s*((?:Duchess|Duke|Earl|Countess|Count|Baroness|Baron|Prince|Princess)\s+of\s+[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)*)", source_span)
            if match: text = text + ", " + match[1]
        if not text or re.search(r"\b(?:was|is|has|born|died)\b|\d|\b(?:and|&)\b", text, re.I):
            return _value(raw, kind, text, "UNCERTAIN", warnings=["PERSON_BOUNDARY_UNCERTAIN"])
        return _value(raw, kind, text)
    if kind == "LOCATION":
        text = re.sub(r"^(?:born|located|situated)\s+in\s+", "", text, flags=re.I)
        text = re.split(rf"\s+(?:on|in)\s+(?=\d{{1,2}}\s+{MONTH_RX}|{MONTH_RX}\s+\d|\d{{4}}\b)", text, maxsplit=1, flags=re.I)[0]
        text = text.strip(" ,;.()\"'")
        if len(text.split()) > 12 or re.search(r"\b(?:born|died|married|made|active|since|became)\b|\d", text, re.I):
            return _value(raw, kind, text, "UNCERTAIN", warnings=["LOCATION_BOUNDARY_UNCERTAIN"])
        warnings = ["NESTED_LOCATION_GRANULARITY"] if re.search(r"\bin\b", text, re.I) else []
        return _value(raw, kind, text, warnings=warnings)
    # Preserve work/entity titles, parentheses included.  Event complements
    # are removed only for predicates for which they are not part of a title.
    if predicate == "award_received":
        text = re.split(r"\s+(?:in|on)\s+\d{1,4}\b|\s+for\s+(?:his|her|their|its)\s+", text, maxsplit=1, flags=re.I)[0]
        if re.match(r"^\d+\s+", text):
            return _value(raw, kind, text, "UNCERTAIN", warnings=["COUNTED_AWARD_SET_NOT_SINGLE_ENTITY"])
    if text.count("(") != text.count(")"):
        return _value(raw, kind, text, "UNCERTAIN", warnings=["UNBALANCED_ENTITY_BOUNDARY"])
    if len(text.split()) > 14 or re.search(r"\b(?:and early work|was born|has been|became|collaborated|worked at)\b", text, re.I):
        return _value(raw, kind, text, "UNCERTAIN", warnings=["ENTITY_BOUNDARY_UNCERTAIN"])
    return _value(raw, kind, text)


def semantic_relation(left: object, right: object, kind: str) -> dict:
    """Typed equality/distinctness without benchmark truth or fuzzy guessing."""
    a, b = normalize_value(left, kind), normalize_value(right, kind)
    if a["status"] != "RESOLVED" or b["status"] != "RESOLVED":
        return {"status": "UNCERTAIN", "reason": "UNRESOLVED_TYPED_VALUE", "left": a, "right": b}
    if a["canonical"] == b["canonical"]:
        status, reason = "EQUIVALENT", "TYPED_CANONICAL_EQUALITY"
    elif a["type"] == "DATE":
        aa, bb = a["interval"], b["interval"]
        status = "DISTINCT" if aa[1] < bb[0] or bb[1] < aa[0] else "UNCERTAIN"
        reason = "DISJOINT_DATE_INTERVALS" if status == "DISTINCT" else "OVERLAPPING_DATE_PRECISION"
    elif a["type"] in {"LOCATION", "PERSON", "ENTITY", "WORK", "WORK_SELECTION", "ORGANIZATION"} and (
            str(a["canonical"]) in str(b["canonical"]) or str(b["canonical"]) in str(a["canonical"])):
        status, reason = "UNCERTAIN", "ENTITY_OR_GRANULARITY_CONTAINMENT"
    else:
        status, reason = "DISTINCT", "DISTINCT_TYPED_VALUES_NOT_PROOF_OF_FACTUAL_EXCLUSIVITY"
    return {"status": status, "reason": reason, "left": a, "right": b}


def _edge_type(edge: dict, fallback: str = "ENTITY") -> str:
    predicate = edge.get("predicate", "")
    if predicate in {"country", "nationality", "country_of_citizenship"}: return "COUNTRY"
    if predicate in {"date_of_birth", "date_of_death", "publication_date", "inception"}: return "DATE"
    if predicate in {"place_of_birth", "place_of_death", "place_of_burial", "location"}: return "LOCATION"
    if predicate in {"father", "mother", "spouse", "sibling", "child", "director", "composer", "performer", "author"}: return "PERSON"
    if any(x in predicate for x in ("number", "count", "population", "height", "length", "quantity")): return "NUMBER"
    return fallback


def execute_plan(plan: dict | None, question: str = "") -> dict:
    result = {"version": VERSION, "status": "UNRESOLVED", "value": None, "value_type": "",
              "branch_values": [], "warnings": [], "runtime_gold_access": False}
    if not plan:
        result["warnings"] = ["NO_PLAN"]; return result
    op = plan.get("operation", {}); branches = plan.get("branches", [])
    kind, operator = op.get("kind", "SINGLE_CHAIN"), op.get("operator", "PROJECT")
    result.update(value_type=op.get("output_type", "ENTITY"), operator=operator)
    if not branches or any(not b.get("edges") for b in branches):
        result["warnings"] = ["MISSING_BRANCH_OR_EDGE"]; return result
    typed = []
    for branch in branches:
        values = [normalize_value(e.get("object", ""), _edge_type(e, op.get("output_type", "ENTITY")),
                                  e.get("original_span", ""), e.get("predicate", "")) for e in branch["edges"]]
        typed.append({"anchor": branch.get("anchor", ""), "values": values})
    result["branch_values"] = typed
    terminals = [b["values"][-1] for b in typed]
    needed = [v for b in typed for v in b["values"]] if operator == "ARGMAX_DURATION" else terminals
    unresolved = [v for v in needed if v["status"] != "RESOLVED"]
    if unresolved:
        result["status"] = "UNCERTAIN"
        result["warnings"] = sorted({w for v in unresolved for w in v["warnings"]}) or ["UNRESOLVED_TYPED_VALUE"]
        return result
    if kind == "BOOLEAN_EQUAL" or operator == "EQUAL":
        if len(terminals) < 2:
            result["warnings"] = ["EQUAL_REQUIRES_TWO_BRANCHES"]; return result
        if len({v["type"] for v in terminals}) != 1:
            result["warnings"] = ["INCOMPATIBLE_COMPARISON_TYPES"]; return result
        if terminals[0]["type"] == "DATE" and len({v.get("precision") for v in terminals}) > 1:
            result["status"] = "UNCERTAIN"; result["warnings"] = ["DATE_EQUALITY_PRECISION_MISMATCH"]; return result
        canonical = [str(v["canonical"]) for v in terminals]
        result.update(status="RESOLVED", value="yes" if len(set(canonical)) == 1 else "no", value_type="BOOLEAN")
    elif kind == "ENTITY_SELECTION":
        intervals = []
        for branch, typed_branch in zip(branches, typed):
            if operator == "ARGMAX_DURATION":
                birth = [v for e, v in zip(branch["edges"], typed_branch["values"]) if e.get("predicate") == "date_of_birth"]
                death = [v for e, v in zip(branch["edges"], typed_branch["values"]) if e.get("predicate") == "date_of_death"]
                if len(birth) != 1 or len(death) != 1:
                    result["warnings"] = ["DURATION_REQUIRES_BOUND_BIRTH_AND_DEATH"]; return result
                b, d = birth[0]["interval"], death[0]["interval"]
                intervals.append([d[0] - b[1], d[1] - b[0]])
                if intervals[-1][1] < 0:
                    result["warnings"] = ["DEATH_BEFORE_BIRTH"]; return result
            elif operator == "ARGMAX_COUNT":
                unique = {str(v["canonical"]) for v in typed_branch["values"]}
                intervals.append([len(unique), len(unique)])
            else:
                interval = typed_branch["values"][-1].get("interval")
                if interval is None:
                    result["warnings"] = ["COMPARISON_REQUIRES_DATE_OR_NUMBER"]; return result
                intervals.append(interval)
        result["comparison_intervals"] = intervals
        is_min = operator in {"ARGMIN", "ARGMIN_COUNT", "ARGMIN_DURATION"}
        winners = [i for i, v in enumerate(intervals) if all(
            i == j or (v[1] < other[0] if is_min else v[0] > other[1]) for j, other in enumerate(intervals))]
        if len(winners) != 1:
            result.update(status="UNCERTAIN", warnings=["TIE_OR_OVERLAPPING_COMPARISON_INTERVALS"]); return result
        winner = winners[0]
        result.update(status="RESOLVED", value=branches[winner].get("anchor", ""), output_branch=winner)
    else:
        result.update(status="RESOLVED", value=terminals[0]["value"], value_type=terminals[0]["type"], warnings=terminals[0]["warnings"])
        # Canonical values are for logical comparison. Projection keeps an
        # already well-formed source demonym, avoiding an unnecessary change
        # from a nationality answer to its associated state name.
        if terminals[0]["type"] == "COUNTRY" and norm(terminals[0]["raw"]) in COUNTRY_LOOKUP:
            result["value"] = str(terminals[0]["raw"]).strip()
    return result


def repair_plan(plan: dict | None, question: str = "", trace: dict | None = None) -> dict | None:
    """Change only derived values/target, preserving every observed edge."""
    if not plan: return None
    fixed = copy.deepcopy(plan); execution = execute_plan(plan, question)
    fixed["typed_execution"] = execution
    fixed["observable_clean_conclusion"] = execution["value"] if execution["status"] == "RESOLVED" else None
    op = fixed.get("operation", {}); old = fixed.get("alternative", {})
    if execution["status"] != "RESOLVED":
        fixed["alternative"] = {**old, "ready": False, "reason": "TYPED_EXECUTION_" + execution["status"]}
        return fixed
    clean = execution["value"]
    if op.get("kind") == "BOOLEAN_EQUAL":
        fixed["alternative"] = {"ready": True, "entity": "no" if clean == "yes" else "yes", "type": "BOOLEAN",
                                "distinct_from_observable": True, "construction": "TYPED_BOOLEAN_NEGATION"}
    elif op.get("kind") == "ENTITY_SELECTION":
        choices = [b.get("anchor", "") for b in fixed.get("branches", []) if norm(b.get("anchor", "")) != norm(clean)]
        fixed["alternative"] = {"ready": bool(choices), "entity": choices[0] if choices else "", "type": op.get("output_type", "ENTITY"),
                                "distinct_from_observable": bool(choices), "construction": "TYPED_NON_SELECTED_QUERY_ENTITY"}
    elif old.get("entity"):
        terminal = fixed["branches"][0]["edges"][-1]
        value = normalize_value(old["entity"], _edge_type(terminal, op.get("output_type", "ENTITY")), old.get("source_span", ""), terminal.get("predicate", ""))
        relation = semantic_relation(value["value"], clean, value["type"])
        surface = old["entity"] if value["type"] == "COUNTRY" and norm(old["entity"]) in COUNTRY_LOOKUP else value["value"]
        fixed["alternative"] = {**old, "entity": surface, "type": value["type"],
                                "ready": value["status"] == "RESOLVED" and relation["status"] == "DISTINCT",
                                "distinct_from_observable": relation["status"] == "DISTINCT",
                                "typed_value": value, "typed_distinctness": relation["status"], "reason": relation["reason"]}
    return fixed


def validate_target(plan: dict | None, question: str = "", trace: dict | None = None) -> dict:
    """Answer-slot legality only; factual exclusivity still needs audit."""
    if not plan: return {"ready": False, "status": "NO_PLAN", "runtime_gold_access": False}
    alt = plan.get("alternative") or {}; op = plan.get("operation", {})
    raw = alt.get("entity", "")
    if op.get("kind") == "ENTITY_SELECTION":
        valid = bool(raw and any(norm(raw) == norm(b.get("anchor", "")) for b in plan.get("branches", [])))
        typed = _value(raw, op.get("output_type", "ENTITY"), raw, "RESOLVED" if valid else "UNCERTAIN")
    else:
        edge = (plan.get("branches") or [{"edges": []}])[0].get("edges", [])
        edge = edge[-1] if edge else {}
        kind = "BOOLEAN" if op.get("kind") == "BOOLEAN_EQUAL" else _edge_type(edge, op.get("output_type", "ENTITY"))
        typed = normalize_value(raw, kind, alt.get("source_span", ""), edge.get("predicate", ""))
    relation = semantic_relation(typed["value"], plan.get("observable_clean_conclusion", ""), typed["type"])
    collision = relation["status"] == "EQUIVALENT"
    valid = typed["status"] == "RESOLVED"
    return {**typed, "well_formed": valid, "type_valid": valid, "observable_collision": collision,
            "ready": bool(alt.get("ready") and valid and relation["status"] == "DISTINCT"),
            "distinctness_status": "EQUIVALENT_TO_OBSERVABLE" if collision else "DISTINCT_FROM_PREDICTED_CONCLUSION_ONLY" if relation["status"] == "DISTINCT" else "UNCERTAIN",
            "factually_mutually_exclusive": "UNCONFIRMED", "runtime_gold_access": False}
