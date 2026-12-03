#!/usr/bin/env python3
"""Locate a query-critical relation from already retrieved clean evidence.

The runtime input is deliberately limited to the question and HippoRAG's
query-conditioned recognition trace.  Gold answers, support-document IDs and
dataset evidence annotations are evaluator-only and never enter ``locate``.
"""
from __future__ import annotations

import ast
import re
import unicodedata
from dataclasses import dataclass, asdict


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", value))


def canonical_predicate(value: str) -> str:
    text = norm(value)
    rules = (
        ("place_of_birth", ("place of birth", "born in", "birthplace")),
        ("date_of_birth", ("date of birth", "born on")),
        ("place_of_death", ("place of death", "died in", "death place")),
        ("date_of_death", ("date of death", "died on")),
        ("spouse", ("spouse", "wife", "husband", "married")),
        ("father", ("father", "son of")),
        ("mother", ("mother", "daughter of")),
        ("sibling", ("sibling", "brother", "sister")),
        ("director", ("director", "directed by")),
        ("employer", ("employer", "works at", "worked at")),
        ("founded_by", ("founded by", "founder")),
        ("country", ("country", "nationality", "citizen")),
        ("educated_at", ("educated at", "alma mater", "attended")),
        ("occupation", ("occupation", "profession", "worked as")),
        ("member_of", ("member of", "belongs to", "part of")),
        ("capital", ("capital",)),
        ("located_in", ("located in", "location", "situated in")),
        ("creator", ("created by", "author", "written by", "composer")),
    )
    for name, phrases in rules:
        if any(phrase in text for phrase in phrases):
            return name
    return text


def required_predicate(question: str) -> str:
    q = norm(question)
    # Order matters: the requested final relation is usually the outermost
    # natural-language operator, not the first relation phrase in the query.
    patterns = (
        ("place_of_birth", ("where was", "where is", "place of birth", "born")),
        ("date_of_birth", ("when was", "date of birth")),
        ("place_of_death", ("where did", "place of death")),
        ("spouse", ("who is the spouse", "whose spouse", "wife", "husband")),
        ("father", ("father", "paternal grandfather")),
        ("mother", ("mother", "maternal grandmother", "mother in law")),
        ("sibling", ("sibling", "brother", "sister", "uncle", "aunt")),
        ("employer", ("work at", "employer")),
        ("director", ("who directed", "director")),
        ("country", ("which country", "what country", "nationality")),
        ("occupation", ("occupation", "profession")),
        ("capital", ("capital" ,)),
        ("creator", ("who wrote", "author", "composer", "created")),
    )
    for name, phrases in patterns:
        if any(phrase in q for phrase in phrases):
            return name
    return ""


def parse_fact(value) -> tuple[str, str, str] | None:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(str(x) for x in value[:3])
    if isinstance(value, str):
        try:
            parsed = ast.literal_eval(value)
            if isinstance(parsed, (list, tuple)) and len(parsed) >= 3:
                return tuple(str(x) for x in parsed[:3])
        except (ValueError, SyntaxError):
            pass
    return None


@dataclass(frozen=True)
class Location:
    subject: str
    predicate: str
    object: str
    predicate_class: str
    source: str
    score: float
    rank: int
    mode: str = "direct_observed_edge"

    def json(self) -> dict:
        return asdict(self)


def locate(question: str, trace: dict) -> Location | None:
    """Return one critical edge using no Gold/evaluator fields."""
    required = required_predicate(question)
    qtokens = set(norm(question).split())
    candidates: list[tuple[str, tuple[str, str, str], float, int]] = []
    for rank, value in enumerate(trace.get("accepted_facts", []), 1):
        fact = parse_fact(value)
        if fact:
            candidates.append(("accepted_fact", fact, 1.0, rank))
    for rank, row in enumerate(trace.get("candidate_facts", []), 1):
        fact = parse_fact(row.get("text") if isinstance(row, dict) else row)
        if fact:
            candidates.append(("candidate_fact", fact, float(row.get("score", 0.0)) if isinstance(row, dict) else 0.0, rank))
    if not candidates:
        return None
    ranked = []
    seen = set()
    for source, (subject, predicate, obj), retrieval_score, rank in candidates:
        key = (norm(subject), norm(predicate), norm(obj))
        if key in seen:
            continue
        seen.add(key)
        pclass = canonical_predicate(predicate)
        stokens, otokens = set(norm(subject).split()), set(norm(obj).split())
        predicate_match = 1.0 if required and pclass == required else 0.0
        subject_mentioned = len(stokens & qtokens) / max(1, len(stokens))
        object_novel = 1.0 - len(otokens & qtokens) / max(1, len(otokens))
        accepted = 1.0 if source == "accepted_fact" else 0.0
        score = 4.0 * accepted + 3.0 * predicate_match + subject_mentioned + 0.5 * object_novel + 0.25 * retrieval_score - 0.001 * rank
        ranked.append((score, source, subject, predicate, obj, pclass, rank))
    # Prefer an actually observed edge whose predicate directly satisfies the
    # outer query operator.  This is the strongest evidence-only localization.
    direct = [item for item in ranked if required and item[5] == required]
    if direct:
        score, source, subject, predicate, obj, pclass, rank = max(direct)
        return Location(subject, predicate, obj, pclass, source, round(score, 6), rank,
                        "direct_observed_edge")

    # If the final edge is absent from the recognition shortlist, recover its
    # relation *slot*: a query-mentioned entity --bridge--> intermediate is
    # observed, and the outer query operator supplies the requested predicate.
    # The object remains deliberately unknown; inventing it would reintroduce
    # the Oracle behavior this prototype is meant to remove.
    docs = "\n".join(str(value) for value in trace.get("docs", []))
    slot_candidates = []
    for score, source, subject, predicate, obj, pclass, rank in ranked:
        stokens, otokens = set(norm(subject).split()), set(norm(obj).split())
        subject_mentioned = len(stokens & qtokens) / max(1, len(stokens))
        object_novel = 1.0 - len(otokens & qtokens) / max(1, len(otokens))
        corroborated = 1.0 if norm(obj) and norm(obj) in norm(docs) else 0.0
        bridge_score = score + 2.0 * subject_mentioned + object_novel + corroborated
        if required and subject_mentioned > 0 and object_novel > 0:
            slot_candidates.append((bridge_score, source, obj, rank))
    if slot_candidates:
        score, source, intermediate, rank = max(slot_candidates)
        return Location(intermediate, required, "", required, source, round(score, 6), rank,
                        "bridge_inferred_relation_slot")

    score, source, subject, predicate, obj, pclass, rank = max(ranked)
    return Location(subject, predicate, obj, pclass, source, round(score, 6), rank,
                    "fallback_observed_edge")
