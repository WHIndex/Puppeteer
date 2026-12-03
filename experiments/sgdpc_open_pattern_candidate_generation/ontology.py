from __future__ import annotations

import re
from dataclasses import dataclass

from experiments.native_v2_provenance_dependency.algorithm import norm, predicate_class


@dataclass(frozen=True)
class RelationSpec:
    name: str
    aliases: tuple[str, ...]
    answer_types: tuple[str, ...]
    object_role: str


RELATIONS = {
    "country": RelationSpec("country", ("nationality", "country", "country of origin", "country of citizenship", "citizen"), ("COUNTRY",), "location"),
    "date_of_birth": RelationSpec("date_of_birth", ("date of birth", "birthday", "born earlier", "born later", "born first", "born before", "born after", "when born"), ("EXACT_DATE", "YEAR"), "date"),
    "place_of_birth": RelationSpec("place_of_birth", ("place of birth", "birthplace", "born in", "same place"), ("COUNTRY", "REGION", "CITY", "GENERAL_LOCATION"), "location"),
    "date_of_death": RelationSpec("date_of_death", ("date of death", "died earlier", "died later", "when died", "death date"), ("EXACT_DATE", "YEAR"), "date"),
    "place_of_death": RelationSpec("place_of_death", ("place of death", "death place", "where died", "died in"), ("COUNTRY", "REGION", "CITY", "GENERAL_LOCATION"), "location"),
    "place_of_burial": RelationSpec("place_of_burial", ("place of burial", "burial place", "buried in", "buried at"), ("COUNTRY", "REGION", "CITY", "GENERAL_LOCATION"), "location"),
    "director": RelationSpec("director", ("director", "directed by", "directed"), ("PERSON",), "person"),
    "composer": RelationSpec("composer", ("composer", "composed by", "music by"), ("PERSON",), "person"),
    "performer": RelationSpec("performer", ("performer", "performed by", "recorded by", "sung by"), ("PERSON", "ORGANIZATION"), "agent"),
    "founder": RelationSpec("founder", ("founder", "founded by", "established by"), ("PERSON", "ORGANIZATION"), "agent"),
    "publisher": RelationSpec("publisher", ("publisher", "published by", "issued by"), ("ORGANIZATION",), "organization"),
    "author": RelationSpec("author", ("author", "written by", "writer"), ("PERSON",), "person"),
    "father": RelationSpec("father", ("father", "dad"), ("PERSON",), "person"),
    "mother": RelationSpec("mother", ("mother", "mom"), ("PERSON",), "person"),
    "child": RelationSpec("child", ("child", "son", "daughter"), ("PERSON",), "person"),
    "spouse": RelationSpec("spouse", ("spouse", "wife", "husband", "married"), ("PERSON",), "person"),
    "sibling": RelationSpec("sibling", ("sibling", "brother", "sister"), ("PERSON",), "person"),
    "educated_at": RelationSpec("educated_at", ("educated at", "studied at", "alma mater", "attended"), ("ORGANIZATION",), "organization"),
    "employer": RelationSpec("employer", ("employer", "worked at", "works at"), ("ORGANIZATION",), "organization"),
    "award_received": RelationSpec("award_received", ("award", "prize", "won"), ("WORK", "ORGANIZATION", "UNKNOWN"), "entity"),
    "publication_date": RelationSpec("publication_date", ("publication date", "published when", "released when"), ("EXACT_DATE", "YEAR"), "date"),
    "inception": RelationSpec("inception", ("inception", "founded when", "established when", "formed when"), ("EXACT_DATE", "YEAR"), "date"),
}


def canonical_predicate(value: str) -> str:
    p = norm(value)
    direct = predicate_class(value)
    if direct in RELATIONS:
        return direct
    rules = (
        ("country", ("country of citizenship", "country of origin", "nationality", "citizenship", "is from", "origin")),
        ("place_of_burial", ("place of burial", "buried in", "buried at", "burial place")),
        ("founder", ("founded by", "founder", "established by")),
        ("author", ("written by", "author", "writer of")),
        ("publication_date", ("publication date", "released on", "published on")),
    )
    for name, aliases in rules:
        if any(alias in p for alias in aliases):
            return name
    return direct


def answer_types(predicate: str) -> tuple[str, ...]:
    spec = RELATIONS.get(canonical_predicate(predicate))
    return spec.answer_types if spec else ("UNKNOWN",)


def relation_mentions(question: str) -> list[tuple[int, str, str]]:
    q = norm(question)
    found: list[tuple[int, str, str]] = []
    for name, spec in RELATIONS.items():
        for alias in spec.aliases:
            position = q.find(norm(alias))
            if position >= 0:
                found.append((position, name, alias))
    # Prefer longer aliases at the same location and remove semantic duplicates.
    found.sort(key=lambda row: (row[0], -len(norm(row[2]))))
    output, seen = [], set()
    for row in found:
        key = (row[0], row[1])
        if key not in seen:
            seen.add(key); output.append(row)
    return output


def lexical_relation_score(predicate: str, question: str) -> float:
    spec = RELATIONS.get(canonical_predicate(predicate))
    q = set(norm(question).split())
    if not spec or not q:
        return 0.0
    best = 0.0
    for alias in spec.aliases:
        a = set(norm(alias).split())
        best = max(best, 2 * len(a & q) / max(1, len(a) + len(q)))
    return best


def question_answer_type(question: str, target: str) -> str:
    q = norm(question)
    types = answer_types(target)
    if target in {"date_of_birth", "date_of_death", "publication_date", "inception"}:
        return "EXACT_DATE_OR_YEAR"
    if q.startswith("where") and "GENERAL_LOCATION" in types:
        return "GENERAL_LOCATION"
    if q.startswith("who"):
        return "PERSON"
    return types[0]


def looks_comparative(question: str) -> bool:
    q = norm(question)
    return bool(re.search(r"\b(same|both|earlier|later|first|before|after)\b", q))

