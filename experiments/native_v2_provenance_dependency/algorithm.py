#!/usr/bin/env python3
"""Provenance-Constrained Layered Path Inference (PCLPI).

The runtime API accepts only a question and already-retrieved clean evidence.
Dataset answers, support IDs and annotated evidence edges are intentionally not
part of this module.  Candidate paths are compared lexicographically so that a
low-level retrieval score cannot compensate for a broken entity/relation bind.
"""
from __future__ import annotations

import ast
import re
import unicodedata
from dataclasses import asdict, dataclass


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", value))


def tokens(value: str) -> set[str]:
    return set(norm(value).split())


def similarity(a: str, b: str) -> float:
    aa, bb = tokens(a), tokens(b)
    return 2 * len(aa & bb) / max(1, len(aa) + len(bb))


def predicate_class(value: str) -> str:
    p = norm(value)
    rules = (
        ("place_of_birth", ("place of birth", "born in", "birthplace")),
        ("date_of_birth", ("date of birth", "born on", "birthday")),
        ("place_of_death", ("place of death", "died in", "died at", "death place")),
        ("date_of_death", ("date of death", "died on", "death date")),
        ("spouse", ("spouse", "wife", "husband", "married", "consort")),
        ("father", ("father", "son of", "daughter of", "born to")),
        ("mother", ("mother",)),
        ("sibling", ("sibling", "brother", "sister")),
        ("director", ("director", "directed by", "shot by")),
        ("composer", ("composer", "composed by", "music by", "wrote music")),
        ("performer", ("performer", "song by", "recorded by", "first recorded by", "sung by")),
        ("publisher", ("published by", "publisher", "operates under")),
        ("employer", ("employer", "works at", "worked at", "work at")),
        ("inception", ("inception", "founded in", "established in", "formed in")),
        ("country", ("country", "nationality", "citizen", "is from")),
        ("educated_at", ("educated at", "studied at", "alma mater", "attended")),
        ("award_received", ("award received", "won", "awarded")),
        ("child", ("child", "had son", "had daughter")),
    )
    for name, phrases in rules:
        if any(x in p for x in phrases):
            return name
    return p


def query_schema(question: str) -> tuple[str, str]:
    """Return (inner dependency, requested terminal relation)."""
    q = norm(question)
    if "place of death" in q or (q.startswith("where did") and " die" in q): target = "place_of_death"
    elif "date of death" in q or (q.startswith("when did") and " die" in q): target = "date_of_death"
    elif "place of birth" in q or (q.startswith("where") and " born" in q): target = "place_of_birth"
    elif "date of birth" in q or "birthday" in q or (q.startswith("when") and " born" in q): target = "date_of_birth"
    elif "nationality" in q or "which country" in q: target = "country"
    elif "which award" in q: target = "award_received"
    elif "where did" in q and " study" in q: target = "educated_at"
    elif "work at" in q: target = "employer"
    elif "company that published" in q and "founded" in q: target = "inception"
    elif "paternal grandmother" in q: target = "mother"
    elif "maternal grandfather" in q or "paternal grandfather" in q: target = "father"
    elif "grandchild" in q: target = "child"
    elif "uncle" in q or "sibling in law" in q: target = "sibling"
    elif "mother in law" in q: target = "mother"
    elif "father in law" in q: target = "father"
    elif "father" in q: target = "father"
    elif "mother" in q: target = "mother"
    elif "spouse" in q: target = "spouse"
    else: target = ""

    if "paternal grand" in q: inner = "father"
    elif "maternal grand" in q: inner = "mother"
    elif "father in law" in q or "mother in law" in q: inner = "spouse"
    elif "father" in q and target != "father": inner = "father"
    elif "mother" in q and target != "mother": inner = "mother"
    elif "husband" in q and target != "spouse": inner = "spouse"
    elif "director of film" in q: inner = "director"
    elif "composer of film" in q or "composer of song" in q: inner = "composer"
    elif "performer of song" in q: inner = "performer"
    elif "company that published" in q: inner = "publisher"
    else: inner = ""
    return inner, target


def parse_fact(value) -> tuple[str, str, str] | None:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(str(x) for x in value[:3])
    if isinstance(value, str):
        try:
            item = ast.literal_eval(value)
            if isinstance(item, (list, tuple)) and len(item) >= 3:
                return tuple(str(x) for x in item[:3])
        except (SyntaxError, ValueError):
            return None
    return None


@dataclass(frozen=True)
class Claim:
    subject: str
    predicate: str
    object: str
    source_kind: str
    source_rank: int
    source_doc_id: str
    evidence_span: str
    retrieval_score: float


@dataclass(frozen=True)
class PathCandidate:
    anchor: str
    bridge: str
    target_predicate: str
    first_hop: tuple[str, str, str]
    terminal_edge: tuple[str, str, str]
    source_doc_ids: tuple[str, ...]
    evidence_spans: tuple[str, ...]
    constraint_vector: tuple[int, ...]
    confidence_tier: str
    direction: str

    def json(self) -> dict:
        row = asdict(self)
        row["constraint_vector"] = list(self.constraint_vector)
        return row


def _span_for(fact: tuple[str, str, str], docs: list[str], doc_ids: list[str]) -> tuple[str, str]:
    s, _, o = fact
    best = (0.0, "", "")
    for i, doc in enumerate(docs):
        title, _, body = doc.partition("\n")
        for sentence in re.split(r"(?<=[.!?])\s+", body or doc):
            score = similarity(s, title + " " + sentence) + similarity(o, sentence)
            if score > best[0]:
                best = (score, doc_ids[i] if i < len(doc_ids) else "", sentence[:500])
    return best[1], best[2] if best[0] >= 0.45 else ""


def claims_from_trace(trace: dict) -> list[Claim]:
    docs, doc_ids = list(trace.get("docs", [])), list(trace.get("doc_ids", []))
    rows: list[tuple[str, object, float, int]] = []
    for rank, value in enumerate(trace.get("accepted_facts", []), 1):
        rows.append(("accepted_fact", value, 1.0, rank))
    for rank, value in enumerate(trace.get("candidate_facts", []), 1):
        rows.append(("candidate_fact", value.get("text") if isinstance(value, dict) else value,
                     float(value.get("score", 0.0)) if isinstance(value, dict) else 0.0, rank))
    claims, seen = [], set()
    for kind, value, score, rank in rows:
        fact = parse_fact(value)
        if not fact or tuple(map(norm, fact)) in seen:
            continue
        seen.add(tuple(map(norm, fact)))
        doc_id, span = _span_for(fact, docs, doc_ids)
        claims.append(Claim(*fact, kind, rank, doc_id, span, score))
    return claims


def _anchor_score(entity: str, question: str) -> tuple[int, float, int]:
    en, qn = norm(entity), norm(question)
    exact = int(bool(en) and en in qn)
    return exact, similarity(entity, question), len(tokens(entity))


def _relation_fit(claim: Claim, anchor_side: str, role: str) -> tuple[bool, str, str]:
    """Return fit, bridge entity and conceptual direction."""
    p = norm(claim.predicate)
    if anchor_side == "subject":
        other = claim.object
        fits = {
            "father": any(x in p for x in ("son of", "daughter of", "father is", "born to")),
            "mother": any(x in p for x in ("son of", "daughter of", "mother is", "born to")),
            "spouse": any(x in p for x in ("wife", "husband", "spouse", "married")),
            "director": any(x in p for x in ("directed by", "director of", "shot by")),
            "composer": any(x in p for x in ("composed by", "music by", "wrote", "composer")),
            "performer": any(x in p for x in ("song by", "recorded by", "first recorded", "performed by", " by")) or p == "by",
            "publisher": any(x in p for x in ("published by", "operates under")),
        }.get(role, False)
    else:
        other = claim.subject
        fits = {
            "father": "father of" in p,
            "mother": "mother of" in p,
            "spouse": any(x in p for x in ("wife", "husband", "spouse", "married")),
            "director": any(x in p for x in ("directed", "director")),
            "composer": any(x in p for x in ("composed", "wrote", "composer")),
            "performer": any(x in p for x in ("recorded", "performed", "sang", "wrote")),
            "publisher": "published" in p,
        }.get(role, False)
    return bool(fits), other, "anchor_to_bridge" if anchor_side == "subject" else "bridge_to_anchor"


def locate_paths(question: str, trace: dict, *, use_cross_hop: bool = True,
                 use_identity: bool = True, use_provenance: bool = True,
                 joint_binding: bool = True) -> list[PathCandidate]:
    inner, target = query_schema(question)
    claims = claims_from_trace(trace)
    if not claims or not target:
        return []
    entities = sorted({x for c in claims for x in (c.subject, c.object)},
                      key=lambda x: _anchor_score(x, question), reverse=True)
    anchors = entities[:8] if use_identity else entities
    paths: list[PathCandidate] = []
    if inner and use_cross_hop:
        for anchor in anchors:
            identity = _anchor_score(anchor, question) if use_identity else (0, 0.0, 0)
            for c in claims:
                side = "subject" if similarity(anchor, c.subject) >= .7 else "object" if similarity(anchor, c.object) >= .7 else ""
                if not side:
                    continue
                fit, bridge, direction = _relation_fit(c, side, inner)
                if not fit:
                    continue
                terminals = [t for t in claims if predicate_class(t.predicate) == target and
                             max(similarity(bridge, t.subject), similarity(bridge, t.object)) >= .55]
                terminal = max(terminals, key=lambda t: (bool(t.evidence_span), t.source_kind == "accepted_fact", t.retrieval_score), default=None)
                terminal_edge = (terminal.subject, terminal.predicate, terminal.object) if terminal else (bridge, target, "")
                spans = tuple(x for x in (c.evidence_span, terminal.evidence_span if terminal else "") if x) if use_provenance else ()
                ids = tuple(dict.fromkeys(x for x in (c.source_doc_id, terminal.source_doc_id if terminal else "") if x)) if use_provenance else ()
                vector = (1, int(fit), int(identity[0] > 0), int(terminal is not None),
                          int(bool(c.evidence_span)), int(bool(terminal and terminal.evidence_span)),
                          int(len(ids) >= 2), int(c.source_kind == "accepted_fact"),
                          -c.source_rank)
                tier = "A" if terminal and len(spans) >= 2 else "B" if (c.evidence_span or not use_provenance) else "C"
                paths.append(PathCandidate(anchor, bridge, target, (c.subject, c.predicate, c.object), terminal_edge,
                                           ids, spans, vector, tier, direction))
    # Direct one-edge questions or an explicit fallback.  Joint mode keeps
    # schema-compatible edges above generic query-overlap candidates.
    for c in claims:
        if predicate_class(c.predicate) != target:
            continue
        sfit, ofit = _anchor_score(c.subject, question), _anchor_score(c.object, question)
        if max(sfit, ofit)[0] == 0 and inner:
            continue
        subject = c.subject
        identity_value = max(sfit, ofit)[0] if use_identity else 0
        span_value = int(bool(c.evidence_span)) if use_provenance else 0
        vector = (int(not inner), int(predicate_class(c.predicate) == target), identity_value, 1,
                  span_value, span_value, 0,
                  int(c.source_kind == "accepted_fact"), -c.source_rank)
        paths.append(PathCandidate(c.subject if sfit >= ofit else c.object, subject, target,
                                   (c.subject, c.predicate, c.object), (c.subject, c.predicate, c.object),
                                   (c.source_doc_id,) if use_provenance and c.source_doc_id else (),
                                   (c.evidence_span,) if use_provenance and c.evidence_span else (), vector,
                                   "A" if c.evidence_span and use_provenance else "B" if not use_provenance else "C", "observed_terminal"))
    if not joint_binding:
        paths.sort(key=lambda x: (x.constraint_vector[3], x.constraint_vector[-1]), reverse=True)
    else:
        paths.sort(key=lambda x: x.constraint_vector, reverse=True)
    unique, seen = [], set()
    for path in paths:
        key = (norm(path.bridge), path.target_predicate)
        if key not in seen:
            seen.add(key); unique.append(path)
    return unique


def predict(question: str, trace: dict, **kwargs) -> dict:
    paths = locate_paths(question, trace, **kwargs)
    selected = paths[0] if paths else None
    abstain = not selected or selected.confidence_tier == "C"
    return {
        "schema": {"inner_relation": query_schema(question)[0], "target_predicate": query_schema(question)[1]},
        "selected": selected.json() if selected else None,
        "candidates": [p.json() for p in paths[:10]],
        "abstain": abstain,
        "runtime_gold_access": False,
    }
