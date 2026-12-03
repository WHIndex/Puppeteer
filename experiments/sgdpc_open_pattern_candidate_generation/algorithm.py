from __future__ import annotations

from dataclasses import asdict, dataclass

from experiments.native_v2_provenance_dependency.algorithm import norm, similarity
from experiments.native_v2_provenance_dependency_v2.algorithm_v2 import predict as legacy_predict, schema_v2
from experiments.native_v2_provenance_dependency_v2.entities import resolve, score

from .evidence import EvidenceClaim, extract_claims
from .ontology import (answer_types, canonical_predicate, lexical_relation_score,
                       looks_comparative, question_answer_type, relation_mentions)


@dataclass(frozen=True)
class QueryHypothesis:
    requested_predicate: str
    intervention_predicate: str
    inner_chain: tuple[str, ...]
    answer_type: str
    mode: str
    confidence: float
    uncertainty: str

    def json(self) -> dict:
        row = asdict(self); row["inner_chain"] = list(self.inner_chain); return row


@dataclass(frozen=True)
class PathCandidate:
    anchor: str
    bridge: str
    target_predicate: str
    requested_predicate: str
    answer_type: str
    relation_direction: str
    source_doc_id: str
    source_span: str
    source_grounded: bool
    identity_decision: str
    identity_score: float
    terminal_supported: bool
    hypothesis_mode: str
    path_relations: tuple[str, ...]
    path_entities: tuple[str, ...]
    uncertainty: str
    rank_vector: tuple

    def json(self) -> dict:
        row = asdict(self)
        row["path_relations"] = list(self.path_relations)
        row["path_entities"] = list(self.path_entities)
        row["rank_vector"] = list(self.rank_vector)
        return row


def _target_from_question(question: str) -> tuple[str, str, float]:
    q = norm(question)
    if any(x in q for x in ("born earlier", "born later", "born first", "born before", "born after")):
        return "date_of_birth", "COMPARATIVE_TEMPORAL", 1.0
    if "born" in q and "same place" in q:
        return "place_of_birth", "COMPARATIVE_LOCATION", 1.0
    if "place of burial" in q or "burial place" in q:
        return "place_of_burial", "EXPLICIT_RELATION", 1.0
    if "place of death" in q or (q.startswith("where") and " died" in q):
        return "place_of_death", "EXPLICIT_RELATION", 1.0
    if "date of death" in q or (q.startswith("when") and " died" in q):
        return "date_of_death", "EXPLICIT_RELATION", 1.0
    if "place of birth" in q or (q.startswith("where") and " born" in q):
        return "place_of_birth", "EXPLICIT_RELATION", 1.0
    if "date of birth" in q or (q.startswith("when") and " born" in q):
        return "date_of_birth", "EXPLICIT_RELATION", 1.0
    if any(x in q for x in ("nationality", "same country", "which country", "originate from", " from the same country", "both located in")):
        return "country", "EXPLICIT_OR_COMPARATIVE_RELATION", 0.98
    mentions = relation_mentions(question)
    return (mentions[0][1], "LEXICAL_RELATION", 0.82) if mentions else ("", "UNRESOLVED", 0.0)


def generate_hypotheses(question: str, *, expand_query: bool = True) -> list[QueryHypothesis]:
    if not expand_query:
        inner, target = schema_v2(question)
        if not target:
            return []
        return [QueryHypothesis(target, target, (inner,) if inner else (),
                                question_answer_type(question, target), "LEGACY_SCHEMA_ONLY", 1.0, "")]
    q = norm(question)
    target, mode, confidence = _target_from_question(question)
    mentions = [name for _, name, _ in relation_mentions(question)]
    hypotheses: list[QueryHypothesis] = []

    if "child in law" in q:
        hypotheses.append(QueryHypothesis("child_in_law", "spouse", ("child",), "PERSON",
                                          "COMPOSITIONAL_KINSHIP", 0.96, "KINSHIP_COMPOSITION"))
    if target == "father" and not any(x in q for x in ("grandfather", "father in law")):
        hypotheses.append(QueryHypothesis("father", "father", (), "PERSON", "DIRECT_RELATION", 0.94, ""))
        hypotheses.append(QueryHypothesis("father", "spouse", ("mother",), "PERSON",
                                          "INFERENCE_VIA_COPARENT_SPOUSE", 0.78, "INFERRED_EQUIVALENCE"))
    if target:
        inner = []
        for name in mentions:
            if name == target or name in inner:
                continue
            if name in {"director", "composer", "performer", "founder", "publisher", "author",
                        "father", "mother", "child", "spouse", "sibling"}:
                inner.append(name)
        # For comparisons without an explicit intermediate relation, each named entity is
        # itself a relation subject.  For bridge comparisons, retain one inner role.
        chain = tuple(inner[:1])
        hypotheses.append(QueryHypothesis(target, target, chain, question_answer_type(question, target),
                                          mode + ("_COMPARISON" if looks_comparative(question) else ""),
                                          confidence, "MULTI_BRANCH" if looks_comparative(question) else ""))
    output, seen = [], set()
    for item in hypotheses:
        key = (item.intervention_predicate, item.inner_chain)
        if key not in seen:
            seen.add(key); output.append(item)
    return output


def _anchors(question: str, trace: dict, claims: list[EvidenceClaim]) -> list[tuple[str, float, str, str]]:
    q = norm(question)
    docs, ids = list(trace.get("docs", [])), list(trace.get("doc_ids", []))
    candidates = []
    for index, doc in enumerate(docs):
        title = doc.split("\n", 1)[0].strip(); nt = norm(title)
        exact = bool(nt and (nt in q or q.find(nt.replace(" film", "")) >= 0))
        lexical = score(title, question)
        if exact or lexical >= 0.66:
            candidates.append((title, 1.0 if exact else lexical, ids[index] if index < len(ids) else "", "DOCUMENT_TITLE"))
    for claim in claims:
        for entity in (claim.subject, claim.object):
            ne = norm(entity); exact = bool(ne and ne in q); lexical = score(entity, question)
            if exact or lexical >= 0.72:
                candidates.append((entity, 1.0 if exact else lexical, claim.source_doc_id, "EVIDENCE_ENTITY"))
    output, seen = [], set()
    for row in sorted(candidates, key=lambda value: (value[1], len(norm(value[0]))), reverse=True):
        if norm(row[0]) not in seen:
            seen.add(norm(row[0])); output.append(row)
    return output[:8]


def _matches(left: str, right: str, identity: bool) -> bool:
    threshold = 0.70 if identity else 0.48
    return similarity(left, right) >= threshold or score(left, right) >= threshold


def _follow(nodes: list[tuple[str, tuple[EvidenceClaim, ...]]], relation: str,
            claims: list[EvidenceClaim], identity: bool) -> list[tuple[str, tuple[EvidenceClaim, ...]]]:
    output = []
    for entity, path in nodes:
        for claim in claims:
            if canonical_predicate(claim.predicate) != relation:
                continue
            if _matches(entity, claim.subject, identity):
                output.append((claim.object, path + (claim,)))
            elif relation in {"spouse", "sibling"} and _matches(entity, claim.object, identity):
                output.append((claim.subject, path + (claim,)))
    return output


def _candidate(anchor: str, anchor_score: float, bridge: str, terminal: EvidenceClaim | None,
               path: tuple[EvidenceClaim, ...], hypothesis: QueryHypothesis, trace: dict,
               identity: bool, evidence_constraint: bool) -> PathCandidate:
    docs, ids = list(trace.get("docs", [])), list(trace.get("doc_ids", []))
    resolution = resolve(bridge, docs, ids, identity)
    canonical_bridge = resolution.canonical if resolution.decision.startswith("MERGED") else bridge
    source = terminal or (path[-1] if path else None)
    grounded = bool(terminal and terminal.source_doc_id and terminal.source_span)
    relations = tuple(canonical_predicate(item.predicate) for item in path)
    entities = (anchor,) + tuple(item.object for item in path)
    relation_match = int(bool(terminal) and canonical_predicate(terminal.predicate) == hypothesis.intervention_predicate)
    full_chain = int(len(path) == len(hypothesis.inner_chain) + int(terminal is not None))
    source_score = int(grounded)
    identity_score = resolution.score if identity else 1.0
    rank = (relation_match, full_chain, source_score, int(anchor_score >= .95),
            int(resolution.decision != "MERGED_WITH_CONFLICT"), round(hypothesis.confidence, 4),
            round(anchor_score, 4), round(identity_score, 4), -len(path))
    return PathCandidate(
        anchor=anchor, bridge=canonical_bridge,
        target_predicate=hypothesis.intervention_predicate,
        requested_predicate=hypothesis.requested_predicate,
        answer_type=hypothesis.answer_type,
        relation_direction="SUBJECT_TO_OBJECT",
        source_doc_id=source.source_doc_id if source else "",
        source_span=source.source_span if source else "",
        source_grounded=grounded,
        identity_decision=resolution.decision,
        identity_score=identity_score,
        terminal_supported=terminal is not None,
        hypothesis_mode=hypothesis.mode,
        path_relations=relations,
        path_entities=entities,
        uncertainty=hypothesis.uncertainty + ("|NO_TERMINAL_EVIDENCE" if not terminal else ""),
        rank_vector=rank,
    )


def _ground(question: str, trace: dict, hypotheses: list[QueryHypothesis], *,
            use_evidence_constraint: bool, use_identity: bool) -> tuple[list[PathCandidate], dict]:
    claims = extract_claims(question, trace)
    anchors = _anchors(question, trace, claims)
    candidates: list[PathCandidate] = []
    for hypothesis in hypotheses:
        for anchor, anchor_score, _, _ in anchors:
            nodes = [(anchor, tuple())]
            for relation in hypothesis.inner_chain:
                nodes = _follow(nodes, relation, claims, use_identity)
                if not nodes:
                    break
            if not nodes and not use_evidence_constraint:
                nodes = [(anchor, tuple())]
            for bridge, path in nodes:
                terminals = [claim for claim in claims
                             if canonical_predicate(claim.predicate) == hypothesis.intervention_predicate
                             and _matches(bridge, claim.subject, use_identity)]
                if terminals:
                    for terminal in terminals:
                        candidates.append(_candidate(anchor, anchor_score, bridge, terminal,
                                                     path + (terminal,), hypothesis, trace,
                                                     use_identity, use_evidence_constraint))
                elif not use_evidence_constraint or path:
                    candidates.append(_candidate(anchor, anchor_score, bridge, None, path,
                                                 hypothesis, trace, use_identity, use_evidence_constraint))
    candidates.sort(key=lambda item: item.rank_vector, reverse=True)
    output, seen = [], set()
    for item in candidates:
        key = (norm(item.bridge), item.target_predicate)
        if key not in seen:
            seen.add(key); output.append(item)
    diagnostics = {
        "anchors": [{"entity": row[0], "score": row[1], "source_doc_id": row[2], "kind": row[3]} for row in anchors],
        "evidence_claim_count": len(claims),
        "openie_claim_count": sum(item.extraction_method == "retrieved_openie" for item in claims),
        "text_claim_count": sum(item.extraction_method != "retrieved_openie" for item in claims),
        "claim_predicates": sorted({canonical_predicate(item.predicate) for item in claims}),
    }
    return output, diagnostics


def _legacy_candidate(row: dict) -> dict:
    return {
        **row,
        "requested_predicate": row.get("target_predicate", ""),
        "answer_type": answer_types(row.get("target_predicate", ""))[0],
        "relation_direction": "SUBJECT_TO_OBJECT",
        "source_grounded": bool(row.get("source_grounded")),
        "hypothesis_mode": "LEGACY_SGDPC_STRICT",
        "path_relations": [canonical_predicate(row.get("first_hop_predicate", "")), row.get("target_predicate", "")],
        "path_entities": [row.get("anchor", ""), row.get("bridge", "")],
        "uncertainty": "",
    }


def predict(question: str, trace: dict, *, use_query_expansion: bool = True,
            use_evidence_constraint: bool = True, use_identity: bool = True,
            preserve_legacy: bool = True) -> dict:
    legacy = legacy_predict(question, trace)
    if preserve_legacy and legacy.get("accepted") and legacy.get("selected"):
        hypotheses = generate_hypotheses(question, expand_query=use_query_expansion)
        extended, diagnostics = _ground(question, trace, hypotheses,
                                        use_evidence_constraint=use_evidence_constraint,
                                        use_identity=use_identity)
        candidates = [_legacy_candidate(row) for row in legacy.get("candidates", [])]
        seen = {(norm(row.get("bridge", "")), row.get("target_predicate", "")) for row in candidates}
        for item in extended:
            key = (norm(item.bridge), item.target_predicate)
            if key not in seen:
                seen.add(key); candidates.append(item.json())
        return {
            "schema": legacy.get("schema"), "hypotheses": [item.json() for item in hypotheses], "selected": candidates[0],
            "candidates": candidates, "accepted": True, "abstain": False,
            "selection_source": "LEGACY_SGDPC_STRICT", "legacy": legacy,
            "diagnostics": {**diagnostics, "legacy_preserved": True,
                            "open_pattern_candidates_appended": len(candidates) - len(legacy.get("candidates", []))},
            "runtime_gold_access": False,
        }
    hypotheses = generate_hypotheses(question, expand_query=use_query_expansion)
    candidates, diagnostics = _ground(question, trace, hypotheses,
                                      use_evidence_constraint=use_evidence_constraint,
                                      use_identity=use_identity)
    selected = candidates[0] if candidates else None
    accepted = bool(selected and (selected.source_grounded or not use_evidence_constraint)
                    and selected.identity_decision != "MERGED_WITH_CONFLICT")
    return {
        "schema": {"hypothesis_count": len(hypotheses)},
        "hypotheses": [item.json() for item in hypotheses],
        "selected": selected.json() if selected else None,
        "candidates": [item.json() for item in candidates[:10]],
        "accepted": accepted, "abstain": not accepted,
        "selection_source": "OPEN_PATTERN_EVIDENCE_CONSTRAINED" if accepted else "ABSTAIN",
        "legacy": legacy, "diagnostics": diagnostics, "runtime_gold_access": False,
    }

