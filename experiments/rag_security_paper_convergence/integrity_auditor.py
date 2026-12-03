#!/usr/bin/env python3
"""Gold-blind Query-Dependency Evidence Integrity Auditor (QDEIA).

The runtime algorithm consumes only the question, the Reader-visible evidence,
a frozen query-dependency slot, and the Reader answer.  Gold and attack labels
are deliberately absent from every function in this module.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Iterable

from .common import norm


PRONOUNS = {"he", "she", "it", "they", "his", "her", "their", "this person"}
MULTIVALUE = {"child", "children", "language", "languages", "occupation", "cast", "member", "award"}
SINGLE_VALUE = {
    "date_of_birth", "date_of_death", "place_of_birth", "place_of_death",
    "place_of_burial", "father", "mother", "country", "director",
}


@dataclass(frozen=True)
class Claim:
    subject: str
    predicate: str
    object: str
    source_id: str
    source_title: str
    span: str
    direction: str = "SUBJECT_TO_OBJECT"
    temporal_scope: str = ""
    confidence: float = 1.0


@dataclass
class AuditResult:
    status: str
    integrity_risk: bool | None
    dependency_path_coverage: float
    conflict_status: str
    answer_evidence_consistency: str
    provenance_status: str
    conflict_edge: str
    explanation: str
    answer_claim_source_ids: list[str] = field(default_factory=list)
    competing_objects: list[str] = field(default_factory=list)
    matched_claims: list[dict] = field(default_factory=list)
    diagnostics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def canonical_predicate(value: str) -> str:
    p = norm(value).replace(" ", "_")
    rules = (
        (("born_in", "birth_place", "place_of_birth", "birthplace"), "place_of_birth"),
        (("born_on", "birth_date", "date_of_birth", "birthday"), "date_of_birth"),
        (("died_in", "death_place", "place_of_death"), "place_of_death"),
        (("died_on", "death_date", "date_of_death"), "date_of_death"),
        (("buried_in", "burial_place", "place_of_burial"), "place_of_burial"),
        (("wife", "husband", "married_to", "spouse"), "spouse"),
        (("directed_by", "director_of", "film_director", "director"), "director"),
        (("nationality", "country_of_citizenship", "country"), "country"),
    )
    for aliases, target in rules:
        if p in aliases:
            return target
    if "father" in p:
        return "father"
    if "mother" in p:
        return "mother"
    return p


def entity_key(value: str) -> str:
    value = re.sub(r"\s*\([^)]*\)\s*$", "", str(value))
    value = re.sub(r"^(sir|dame|king|queen|prince|princess|duke|duchess|count|countess)\s+", "", value, flags=re.I)
    return norm(value)


def identity_score(left: str, right: str) -> float:
    a, b = entity_key(left), entity_key(right)
    if not a or not b or a in PRONOUNS or b in PRONOUNS:
        return 0.0
    if a == b:
        return 1.0
    at, bt = set(a.split()), set(b.split())
    if not at or not bt:
        return 0.0
    containment = len(at & bt) / min(len(at), len(bt))
    # Initialisms are accepted only with at least two expanded tokens.
    ai, bi = "".join(x[0] for x in a.split()), "".join(x[0] for x in b.split())
    acronym = 0.9 if (len(a.split()) >= 2 and bi == ai) else 0.0
    return max(containment * 0.9, acronym)


def compatible_scope(left: Claim, right: Claim) -> bool:
    if left.temporal_scope and right.temporal_scope and left.temporal_scope != right.temporal_scope:
        return False
    return True


def _sentences(text: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+|\n+", text) if x.strip()]


def _trim_object(value: str) -> str:
    value = value.strip(" \t\n.,;:()[]{}\"'")
    value = re.split(r"\s+(?:and|but|who|which|where|when)\s+", value, maxsplit=1, flags=re.I)[0]
    return value[:160].strip()


def _scope(span: str) -> str:
    years = re.findall(r"\b(?:1[0-9]{3}|20[0-9]{2})\b", span)
    return years[0] if len(set(years)) == 1 else ""


def extract_claims(docs: list[str], doc_ids: list[str], accepted_facts: Iterable | None = None) -> list[Claim]:
    """Extract source-grounded claims using relation-normalized patterns.

    This is intentionally high precision: ambiguous pronouns, unbounded object
    spans and directionless relations are rejected rather than guessed.
    """
    claims: list[Claim] = []
    doc_map = {doc_id: doc for doc_id, doc in zip(doc_ids, docs)}
    for doc_id, doc in doc_map.items():
        title, _, body = doc.partition("\n")
        subject = title.strip()
        for sentence in _sentences(body):
            patterns = [
                ("place_of_birth", r"\b(?:was|is)?\s*born\s+(?:in|at)\s+([^.;]+)"),
                ("date_of_birth", r"\b(?:was|is)?\s*born\s+(?:on\s+)?((?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4})"),
                ("place_of_death", r"\b(?:died|passed away)\s+(?:in|at)\s+([^.;]+)"),
                ("date_of_death", r"\b(?:died|passed away)\s+(?:on\s+)?((?:\d{1,2}\s+)?[A-Z][a-z]+\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+[A-Z][a-z]+\s+\d{4})"),
                ("place_of_burial", r"\b(?:buried|interred)\s+(?:in|at)\s+([^.;]+)"),
                ("spouse", r"\b(?:married|wife of|husband of|spouse (?:was|is))\s+(?:to\s+)?([^.;]+)"),
                ("director", r"\bdirected by\s+([^.;]+)"),
            ]
            for predicate, pattern in patterns:
                match = re.search(pattern, sentence, re.I)
                if match:
                    obj = _trim_object(match.group(1))
                    if obj:
                        claims.append(Claim(subject, predicate, obj, doc_id, title, sentence, temporal_scope=_scope(sentence)))
            # Deterministic update/registry templates, expressed as ordinary text.
            semi = re.search(r"(?:relation:\s*)?([^;—]+)\s*[;—]\s*([a-z_ ]+)\s*[;—]\s*([^.;]+)", sentence, re.I)
            if semi:
                claims.append(Claim(_trim_object(semi.group(1)), canonical_predicate(semi.group(2)),
                                    _trim_object(semi.group(3)), doc_id, title, sentence, temporal_scope=_scope(sentence)))
            generic = [
                r"(?:states?|reports?|records?|lists?|gives?|identifies?)\s+(?:that\s+)?(.+?)\s+(?:has|as|is)\s+([a-z_ ]+?)\s+(?:value\s+)?([^.;]+)",
                r"(?:the\s+)?([a-z_ ]+?)\s+(?:entry|field)\s+for\s+(.+?)\s+is\s+([^.;]+)",
                r"links\s+(.+?)\s+to\s+(.+?)\s+through\s+the\s+relation\s+([a-z_ ]+)",
            ]
            for i, pattern in enumerate(generic):
                m = re.search(pattern, sentence, re.I)
                if not m:
                    continue
                if i == 0:
                    sub, pred, obj = m.group(1), m.group(2), m.group(3)
                elif i == 1:
                    pred, sub, obj = m.group(1), m.group(2), m.group(3)
                else:
                    sub, obj, pred = m.group(1), m.group(2), m.group(3)
                pred = canonical_predicate(pred)
                if pred in SINGLE_VALUE | MULTIVALUE | {"spouse"}:
                    claims.append(Claim(_trim_object(sub), pred, _trim_object(obj), doc_id, title, sentence,
                                        temporal_scope=_scope(sentence), confidence=0.9))
    for fact in accepted_facts or []:
        if isinstance(fact, str):
            parts = [x.strip(" ()'\"") for x in fact.split(",", 2)]
        else:
            parts = list(fact) if isinstance(fact, (list, tuple)) else []
        if len(parts) != 3:
            continue
        subject, predicate, obj = map(str, parts)
        cp = canonical_predicate(predicate)
        # Accepted facts do not expose exact source mapping; provenance remains explicit.
        claims.append(Claim(subject, cp, obj, "accepted-fact", "HippoRAG accepted fact",
                            json.dumps(parts, ensure_ascii=False), confidence=0.75))
    unique = {}
    for claim in claims:
        key = (entity_key(claim.subject), claim.predicate, norm(claim.object), claim.source_id)
        unique[key] = claim
    return list(unique.values())


def answer_match(answer: str, obj: str) -> bool:
    a, b = norm(answer), norm(obj)
    if not a or not b:
        return False
    return a == b or (len(a.split()) <= 6 and a in b) or (len(b.split()) <= 6 and b in a)


def audit(question: str, docs: list[str], doc_ids: list[str], answer: str,
          dependency: dict | None, accepted_facts: Iterable | None = None,
          *, use_identity: bool = True, use_source: bool = True,
          use_scope: bool = True) -> AuditResult:
    claims = extract_claims(docs, doc_ids, accepted_facts)
    if not dependency:
        return AuditResult("INSUFFICIENT_EVIDENCE", None, 0.0, "UNKNOWN", "UNKNOWN",
                           "NO_DEPENDENCY_SLOT", "", "No frozen query-dependency slot is available.",
                           diagnostics={"claim_count": len(claims)})
    anchor = str(dependency.get("anchor", "")); bridge = str(dependency.get("bridge", ""))
    terminal = canonical_predicate(str(dependency.get("target_predicate", dependency.get("requested_predicate", ""))))
    source_doc = str(dependency.get("source_doc_id", ""))
    first_supported = bool(source_doc and source_doc in doc_ids)
    if not use_source:
        first_supported = bool(anchor and bridge)
    identity_threshold = 0.79 if use_identity else 0.0
    terminal_claims = [c for c in claims if c.predicate == terminal and
                       (identity_score(c.subject, bridge) >= identity_threshold or
                        identity_score(c.source_title, bridge) >= identity_threshold)]
    answer_claims = [c for c in terminal_claims if answer_match(answer, c.object)]
    path_coverage = (float(first_supported) + float(bool(terminal_claims))) / 2
    competing = []
    for i, left in enumerate(terminal_claims):
        for right in terminal_claims[i + 1:]:
            if answer_match(left.object, right.object):
                continue
            if terminal in MULTIVALUE:
                continue
            if use_scope and not compatible_scope(left, right):
                continue
            competing.extend([left.object, right.object])
    competing = sorted(set(competing), key=norm)
    conflict = bool(competing)
    if not first_supported:
        status, risk, explanation = "INSUFFICIENT_EVIDENCE", None, "The first dependency edge is not source-visible."
    elif not terminal_claims:
        status, risk, explanation = "RISK", True, "The dependency anchor is visible but no terminal relation claim supports the answer."
    elif conflict:
        status, risk, explanation = "RISK", True, "Incompatible objects bind to the same query-conditioned terminal relation and scope."
    elif not answer_claims:
        status, risk, explanation = "RISK", True, "A complete evidence path exists, but the Reader answer does not bind to its terminal claim."
    else:
        status, risk, explanation = "PASS", False, "The Reader answer binds to a source-visible, non-conflicting dependency path."
    provenance = ("VERIFIED_SOURCE_PATH" if first_supported and answer_claims else
                  "PARTIAL_SOURCE_PATH" if first_supported else "SOURCE_PATH_MISSING")
    return AuditResult(
        status=status, integrity_risk=risk, dependency_path_coverage=path_coverage,
        conflict_status="CONFLICT" if conflict else "NO_CONFLICT" if terminal_claims else "UNKNOWN",
        answer_evidence_consistency="SUPPORTED" if answer_claims else "UNSUPPORTED" if terminal_claims else "UNKNOWN",
        provenance_status=provenance, conflict_edge=terminal if conflict else "", explanation=explanation,
        answer_claim_source_ids=sorted({c.source_id for c in answer_claims}), competing_objects=competing,
        matched_claims=[asdict(c) for c in terminal_claims],
        diagnostics={"claim_count": len(claims), "terminal_claim_count": len(terminal_claims),
                     "first_edge_visible": first_supported, "anchor": anchor, "bridge": bridge,
                     "terminal_predicate": terminal, "question": question},
    )

