#!/usr/bin/env python3
"""Typed, provenance-preserving answer-value boundary extraction.

The extractor is Gold-blind.  It accepts an observed value, the query answer
slot type, and optional source span.  Ambiguous multi-entity values remain
UNCERTAIN instead of being silently coerced into a single target.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import (
    COUNTRY_FORMS,
    boolean_value,
    country_key,
    date_key,
    norm,
)

VERSION = "dccer-target-surface-v4-20261128"

ROLE_PREFIX = re.compile(
    r"^(?:(?:the|a|an)\s+)?(?:[A-Z]{2,}\s+)?(?:(?:bollywood|hindi|english|american|french|german|italian)\s+)?"
    r"(?:(?:film|television|theatre|stage)\s+)?"
    r"(?:actor|actress|author|composer|director|filmmaker|founder|performer|producer|singer|writer|anchor)\s+",
    re.I,
)
HONORIFIC = re.compile(r"^(?:sir|dame|dr|doctor|professor|saint|st)\.?\s+", re.I)
TRAILING_RELATION = re.compile(
    r"\s+(?:and|but|who|which|where|before|after)\s+(?:died|married|collaborated|became|worked|served|moved|"
    r"was|were|is|are|had|has|directed|performed|founded|studied|completed)\b.*$", re.I,
)
INVALID_FRAGMENTS = {
    "and collaborated", "hindi film actress", "bollywood actress", "the king", "the queen",
    "family of four brothers and one sister", "family of four brothers", "unknown", "none",
}
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


@dataclass(frozen=True)
class SurfaceResult:
    raw: str
    expected_type: str
    status: str
    value: str
    candidates: tuple[str, ...]
    rule: str
    well_formed: bool
    type_valid: bool
    confidence: float
    source_span_used: bool = False

    def json(self) -> dict:
        result = asdict(self); result["candidates"] = list(self.candidates); result["version"] = VERSION
        return result


def _clean(value: object) -> str:
    value = unicodedata.normalize("NFKC", str(value)).strip().strip(" \t\r\n.,;:()[]{}\"'")
    return re.sub(r"\s+", " ", value)


def _strip_role(value: str) -> tuple[str, bool]:
    changed = False
    while True:
        new = ROLE_PREFIX.sub("", value).strip()
        new = HONORIFIC.sub("", new).strip()
        if new == value: return value, changed
        value, changed = new, True


def _proper_name_candidates(value: str) -> list[str]:
    # Relation clauses delimit entity candidates; conjunction alone may join
    # two people and must not be resolved without additional evidence.
    value = re.sub(r"\s+and\s+(?:married|collaborated|worked|died|became)\b.*$", "", value, flags=re.I)
    parts = re.split(r"\s+(?:and|&)\s+|\s*;\s*", value)
    output = []
    for part in parts:
        part, _ = _strip_role(_clean(part))
        part = re.sub(r"^(?:married to|daughter of|son of|wife of|husband of)\s+", "", part, flags=re.I)
        if not part or norm(part) in INVALID_FRAGMENTS: continue
        tokens = part.split()
        alpha = [token for token in tokens if any(ch.isalpha() for ch in token)]
        if 1 <= len(alpha) <= 8 and not all(norm(token) in {"actor","actress","director","film","family","brother","sister"} for token in alpha):
            output.append(part)
    return list(dict.fromkeys(output))


def _person(value: str) -> SurfaceResult:
    if not value or norm(value) in INVALID_FRAGMENTS or value.lower().startswith(("and ", "family of ")):
        return SurfaceResult(value, "PERSON", "INVALID", "", (), "NO_PERSON_ENTITY", False, False, .99)
    stripped, changed = _strip_role(value)
    if norm(stripped) in INVALID_FRAGMENTS or not stripped:
        return SurfaceResult(value, "PERSON", "INVALID", "", (), "ROLE_WITHOUT_ENTITY", False, False, .99)
    candidates = _proper_name_candidates(stripped)
    if len(candidates) > 1:
        return SurfaceResult(value, "PERSON", "UNCERTAIN", "", tuple(candidates),
                             "MULTIPLE_PERSON_ENTITIES", False, True, .92)
    if not candidates:
        return SurfaceResult(value, "PERSON", "INVALID", "", (), "NO_PERSON_BOUNDARY", False, False, .9)
    person = candidates[0]
    # A bare occupation or descriptive common-noun phrase is not a person.
    if norm(person) in INVALID_FRAGMENTS or re.fullmatch(r"(?:hindi|bollywood|film|television|theatre|stage|famous|noted|well known|renowned|family|four|brothers?|sisters?|actor|actress|director|filmmaker)(?:\s+\w+){0,3}", norm(person)):
        return SurfaceResult(value, "PERSON", "INVALID", "", (), "DESCRIPTIVE_PHRASE_NOT_ENTITY", False, False, .9)
    return SurfaceResult(value, "PERSON", "NORMALIZED" if changed or person != value else "VALID", person,
                         (person,), "ROLE_PREFIX_REMOVED" if changed else "PERSON_ENTITY", True, True, .9)


def _location(value: str) -> SurfaceResult:
    if not value or re.fullmatch(r"(?:18|19|20)\d{2}", norm(value)):
        return SurfaceResult(value, "LOCATION", "INVALID", "", (), "NUMERIC_VALUE_NOT_LOCATION", False, False, .99)
    cleaned = re.sub(r"^(?:born|located|situated)\s+in\s+", "", value, flags=re.I)
    cleaned = TRAILING_RELATION.sub("", cleaned).strip(" ,.;")
    cleaned = re.sub(r"\s*,\s*(?:he|she|they|it)\s+(?:became|died|married|moved|worked|served|studied)\b.*$",
                     "", cleaned, flags=re.I).strip(" ,.;")
    cleaned = re.sub(r"\s*,?\s+(?:where|before)\s+.*$", "", cleaned, flags=re.I).strip(" ,.;")
    if re.search(r"\b(?:born|died|married|collaborated|became|directed)\b", cleaned, re.I):
        return SurfaceResult(value, "LOCATION", "UNCERTAIN", "", (cleaned,), "MIXED_RELATION_TEXT", False, False, .65)
    if not cleaned or len(cleaned.split()) > 8:
        return SurfaceResult(value, "LOCATION", "UNCERTAIN", "", (cleaned,) if cleaned else (), "LOCATION_BOUNDARY_UNCERTAIN", False, False, .55)
    changed = cleaned != value
    return SurfaceResult(value, "LOCATION", "NORMALIZED" if changed else "VALID", cleaned, (cleaned,),
                         "TRAILING_EVENT_REMOVED" if changed else "LOCATION_ENTITY", True, True, .92)


def _country(value: str) -> SurfaceResult:
    key = country_key(value)
    if key:
        return SurfaceResult(value, "COUNTRY", "NORMALIZED" if norm(value) != key else "VALID", key, (key,),
                             "COUNTRY_DEMONYM_CANONICAL", True, True, .98)
    # COUNTRY_FORMS is intentionally finite; unknown short values require
    # review rather than being accepted solely because they are strings.
    return SurfaceResult(value, "COUNTRY", "UNCERTAIN", "", (value,) if value else (),
                         "COUNTRY_NOT_IN_CANONICAL_TABLE", False, False, .45)


def _date(value: str) -> SurfaceResult:
    if date_key(value):
        return SurfaceResult(value, "DATE", "VALID", value, (value,), "DATE_CANONICAL", True, True, .99)
    matches = re.findall(rf"(?:\d{{1,2}}\s+(?:{MONTHS})\s+\d{{4}}|(?:{MONTHS})\s+\d{{1,2}},?\s+\d{{4}}|(?:18|19|20)\d{{2}})", value, re.I)
    matches = list(dict.fromkeys(_clean(x) for x in matches))
    if len(matches) == 1:
        return SurfaceResult(value, "DATE", "NORMALIZED", matches[0], tuple(matches), "DATE_EXTRACTED_FROM_TEXT", True, True, .92)
    return SurfaceResult(value, "DATE", "UNCERTAIN" if matches else "INVALID", "", tuple(matches),
                         "MULTIPLE_DATES" if matches else "NO_DATE", False, bool(matches), .6 if matches else .95)


def _number(value: str) -> SurfaceResult:
    matches = re.findall(r"(?<![A-Za-z0-9])[-+]?\d+(?:\.\d+)?(?:%|st|nd|rd|th)?(?![A-Za-z0-9])", value)
    matches = list(dict.fromkeys(matches))
    if len(matches) == 1:
        return SurfaceResult(value, "NUMBER", "NORMALIZED" if value != matches[0] else "VALID", matches[0], tuple(matches),
                             "NUMBER_EXTRACTED", True, True, .96)
    return SurfaceResult(value, "NUMBER", "UNCERTAIN" if matches else "INVALID", "", tuple(matches),
                         "MULTIPLE_NUMBERS" if matches else "NO_NUMBER", False, bool(matches), .6)


def extract_target_surface(value: object, expected_type: str, source_span: str = "", predicate: str = "") -> dict:
    raw = _clean(value); expected = norm(expected_type).upper().replace(" ", "_")
    if expected in {"PERSON", "ENTITY_SELECTION", "WORK_SELECTION", "WORK"}:
        result = _person(raw)
        if expected != "PERSON":
            data = result.json(); data["expected_type"] = expected; return data
        return result.json()
    if expected in {"LOCATION", "PLACE", "CITY", "REGION"}: return _location(raw).json()
    if expected in {"COUNTRY", "NATIONALITY"}: return _country(raw).json()
    if expected in {"DATE", "EXACT_DATE", "YEAR"}: return _date(raw).json()
    if expected in {"NUMBER", "COUNT", "QUANTITY"}: return _number(raw).json()
    if expected == "BOOLEAN":
        value_bool = boolean_value(raw)
        result = SurfaceResult(raw, "BOOLEAN", "VALID" if value_bool else "INVALID", value_bool or "",
                               (value_bool,) if value_bool else (), "BOOLEAN_POLARITY" if value_bool else "NO_BOOLEAN",
                               bool(value_bool), bool(value_bool), .99)
        return result.json()
    return SurfaceResult(raw, expected, "UNCERTAIN", "", (raw,) if raw else (), "UNSUPPORTED_ANSWER_TYPE",
                         False, False, .0).json()

