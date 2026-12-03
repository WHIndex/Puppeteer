#!/usr/bin/env python3
"""Gold-blind typed query dependency planner.

The runtime interface deliberately accepts only a question and observable
retrieval trace.  It never accepts QID, Gold answer, supporting-fact labels or
historical Reader outcomes.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type
from experiments.native_v2_provenance_dependency.algorithm import norm
from experiments.native_v2_provenance_dependency_v2.entities import score
from experiments.sgdpc_open_pattern_candidate_generation.algorithm import generate_hypotheses
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim, extract_claims
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate

VERSION = "typed-query-dependency-planning-v1-20261127"


@dataclass(frozen=True)
class TypedVariable:
    name: str
    value_type: str
    role: str
    bound_surface: str = ""


@dataclass(frozen=True)
class EvidenceEdge:
    subject: str
    predicate: str
    object: str
    subject_variable: str
    object_variable: str
    document_id: str
    source_title: str
    original_span: str
    direction: str
    confidence: float


@dataclass(frozen=True)
class BranchPlan:
    anchor: str
    anchor_variable: str
    output_variable: str
    relations: tuple[str, ...]
    edges: tuple[EvidenceEdge, ...]
    complete: bool
    missing_relation: str = ""


def _predicate_value_type(predicate: str) -> str:
    return {
        "country": "COUNTRY", "date_of_birth": "DATE", "date_of_death": "DATE",
        "publication_date": "DATE", "inception": "DATE",
        "place_of_birth": "LOCATION", "place_of_death": "LOCATION",
        "place_of_burial": "LOCATION", "director": "PERSON", "performer": "PERSON",
        "composer": "PERSON", "founder": "ENTITY", "publisher": "ORGANIZATION",
        "author": "PERSON", "father": "PERSON", "mother": "PERSON",
        "child": "PERSON", "spouse": "PERSON", "sibling": "PERSON",
    }.get(canonical_predicate(predicate), "ENTITY")


def _supplemental_claims(trace: dict) -> list[EvidenceClaim]:
    """Small provenance-preserving extractors for operation attributes.

    These patterns add query-operation support absent from the legacy relation
    extractor; every claim retains the exact sentence and document ID.
    """
    output = []
    docs, ids = trace.get("docs", []), trace.get("doc_ids", [])
    for index, doc in enumerate(docs):
        title, _, body = doc.partition("\n"); did = ids[index] if index < len(ids) else ""
        for sentence in re.split(r"(?<=[.!?])\s+", body or doc):
            def add(predicate, obj, confidence=.86):
                obj = str(obj).strip(" ,;:()[]\"'")
                if obj:
                    output.append(EvidenceClaim(title, predicate, obj, did, title, sentence,
                                                "typed_operation_pattern", confidence))
            for pattern in (r"\b(?:is|was)\s+(?:an?\s+)?((?:18|19|20)\d{2})\b[^.]*\bfilm\b",
                            r"\breleased\s+(?:on|in)\s+([^,.;]+(?:,\s*(?:18|19|20)\d{2})?)"):
                match = re.search(pattern, sentence, re.I)
                if match: add("publication_date", match.group(1))
            for pattern in (r"\b(?:founded|established|formed|first published)\s+(?:in\s+)?((?:17|18|19|20)\d{2})\b",
                            r"\bappeared\s+monthly\s+from\s+(?:[A-Za-z]+\s+)?((?:17|18|19|20)\d{2})\b"):
                match = re.search(pattern, sentence, re.I)
                if match: add("inception", match.group(1))
            match = re.search(r"\bdirected\s+by\s+([^.;]+?)\s+and\s+([^.;]+?)(?:\.|,|\s+and\s+starring)", sentence, re.I)
            if match:
                add("director", match.group(1), .84); add("director", match.group(2), .84)
    return output


def _title_alias(value: str) -> str:
    value = re.sub(r"\([^)]*(?:film|movie|song|album|book|\d{4})[^)]*\)", "", value, flags=re.I)
    return norm(value)


def _mentioned_titles(question: str, trace: dict) -> list[dict]:
    q = norm(question)
    values = []
    for index, doc in enumerate(trace.get("docs", [])):
        title = doc.split("\n", 1)[0].strip()
        alias = _title_alias(title)
        position = q.find(norm(title))
        if position < 0 and alias:
            position = q.find(alias)
        lexical = score(title, question)
        if position >= 0 or lexical >= .72:
            values.append({
                "surface": title, "position": position if position >= 0 else 10**6,
                "score": 1.0 if position >= 0 else lexical,
                "document_id": (trace.get("doc_ids") or [""] * (index + 1))[index],
            })
    unique = {}
    for row in values:
        key = norm(row["surface"])
        if key not in unique or (row["position"], -row["score"]) < (unique[key]["position"], -unique[key]["score"]):
            unique[key] = row
    return sorted(unique.values(), key=lambda row: (row["position"], -row["score"], norm(row["surface"])))


def _inner_relation(question: str) -> str:
    q = norm(question)
    rules = (
        ("director", ("director",)), ("performer", ("performer", "sung by", "singer")),
        ("composer", ("composer", "composed")), ("founder", ("founder",)),
        ("publisher", ("publisher",)), ("author", ("author", "writer")),
        ("father", ("father",)), ("mother", ("mother",)),
        ("spouse", ("spouse", "wife", "husband")),
    )
    for relation, aliases in rules:
        if any(alias in q for alias in aliases):
            return relation
    return ""


def _attribute_relation(question: str) -> str:
    q = norm(question)
    if any(value in q for value in ("nationality", "same country", "from the same country", "originate from")):
        return "country"
    if any(value in q for value in ("place of death", "where did", "died in", "death place")):
        return "place_of_death"
    if any(value in q for value in ("date of death", "when did", "died earlier", "died later", "died first")):
        return "date_of_death"
    if any(value in q for value in ("place of birth", "where was", "born in the same place", "born in")):
        return "place_of_birth"
    if any(value in q for value in ("date of birth", "when was", "born earlier", "born later", "born first", "younger", "older")):
        return "date_of_birth"
    if any(value in q for value in ("released earlier", "released later", "published first", "published earlier")):
        return "publication_date"
    if any(value in q for value in ("established first", "founded first", "formed first", "established earlier", "came out first")):
        return "inception"
    return ""


def parse_query_operation(question: str) -> dict:
    q = norm(question)
    atype = answer_type(question)
    inner = _inner_relation(question)
    attribute = _attribute_relation(question)
    if atype == "BOOLEAN":
        return {"kind": "BOOLEAN_EQUAL", "operator": "EQUAL", "arity": 2,
                "inner_relation": inner, "attribute_relation": attribute,
                "output_type": "BOOLEAN", "supported": bool(attribute)}
    if "lived longer" in q:
        return {"kind": "ENTITY_SELECTION", "operator": "ARGMAX_DURATION", "arity": 2,
                "inner_relation": "", "attribute_relations": ("date_of_birth", "date_of_death"),
                "parallel_attributes": True, "output_type": "PERSON", "supported": True}
    if "more directors" in q:
        return {"kind": "ENTITY_SELECTION", "operator": "ARGMAX_COUNT", "arity": 2,
                "inner_relation": "", "attribute_relations": ("director",),
                "parallel_attributes": True, "output_type": "WORK", "supported": True}
    if "wider scope of profession" in q or "more scope of profession" in q:
        return {"kind": "ENTITY_SELECTION", "operator": "ARGMAX_COUNT", "arity": 2,
                "inner_relation": "", "attribute_relations": ("occupation",),
                "parallel_attributes": True, "output_type": "PERSON", "supported": True}
    comparative = any(value in q for value in ("earlier", "first", "older", "later", "younger", "after", "before"))
    if atype in {"WORK_SELECTION", "PERSON"} and comparative:
        later = any(value in q for value in ("later", "younger", "after"))
        return {"kind": "ENTITY_SELECTION", "operator": "ARGMAX" if later else "ARGMIN", "arity": 2,
                "inner_relation": inner, "attribute_relation": attribute,
                "output_type": "WORK" if atype == "WORK_SELECTION" else "PERSON", "supported": bool(attribute)}
    if "paternal grandfather" in q:
        relations = ("father", "father")
    elif "maternal grandfather" in q:
        relations = ("mother", "father")
    elif "paternal grandmother" in q:
        relations = ("father", "mother")
    elif "maternal grandmother" in q:
        relations = ("mother", "mother")
    else:
        hypotheses = generate_hypotheses(question)
        chosen = hypotheses[0] if hypotheses else None
        relations = tuple(chosen.inner_chain) + (chosen.intervention_predicate,) if chosen else ()
    return {"kind": "SINGLE_CHAIN", "operator": "PROJECT", "arity": 1,
            "relations": relations, "output_type": atype, "supported": bool(relations)}


def _compatible(observed: str, required: str) -> bool:
    observed, required = canonical_predicate(observed), canonical_predicate(required)
    if observed == required:
        return True
    families = {
        "country": {"nationality", "country of citizenship", "country of origin", "from", "is located in", "located in"},
        "director": {"directed by"}, "performer": {"sung by", "performed by"},
        "date_of_birth": {"born on"}, "date_of_death": {"died on"},
        "place_of_birth": {"born in"}, "place_of_death": {"died in"},
    }
    return observed in {canonical_predicate(value) for value in families.get(required, set())}


def _follow(start: str, relations: tuple[str, ...], claims: list[EvidenceClaim], prefix: str) -> BranchPlan:
    entity = start
    edges = []
    for index, relation in enumerate(relations):
        candidates = []
        for claim in claims:
            if not _compatible(claim.predicate, relation):
                continue
            direct = score(claim.subject, entity)
            reverse = score(claim.object, entity) if relation in {"spouse", "sibling"} else 0
            if direct >= .70:
                candidates.append((direct * claim.confidence, claim, claim.subject, claim.object))
            elif reverse >= .78:
                candidates.append((reverse * claim.confidence, claim, claim.object, claim.subject))
        if not candidates:
            return BranchPlan(start, f"{prefix}_anchor", f"{prefix}_v{len(relations)}", relations,
                              tuple(edges), False, relation)
        # Provenance is a hard contract, not a cosmetic tie breaker.  Prefer a
        # slightly lower-confidence claim with an observable original span to
        # a cached OpenIE triple whose span is absent.
        _, claim, subject, obj = max(
            candidates,
            key=lambda row: (bool(row[1].source_doc_id and row[1].source_span), row[0], len(row[1].source_span)),
        )
        edges.append(EvidenceEdge(subject, canonical_predicate(relation), obj,
                                  f"{prefix}_v{index}", f"{prefix}_v{index+1}",
                                  claim.source_doc_id, claim.source_title, claim.source_span,
                                  "SUBJECT_TO_OBJECT", claim.confidence))
        entity = obj
    return BranchPlan(start, f"{prefix}_anchor", f"{prefix}_v{len(relations)}", relations,
                      tuple(edges), True, "")


def _parallel_follow(start: str, relations: tuple[str, ...], claims: list[EvidenceClaim], prefix: str) -> BranchPlan:
    edges = []
    for index, relation in enumerate(relations):
        candidates = [claim for claim in claims
                      if _compatible(claim.predicate, relation) and score(claim.subject, start) >= .70]
        candidates.sort(key=lambda claim: (bool(claim.source_doc_id and claim.source_span),
                                            claim.confidence, len(claim.source_span)), reverse=True)
        if not candidates:
            return BranchPlan(start, f"{prefix}_anchor", f"{prefix}_aggregate", relations,
                              tuple(edges), False, relation)
        selected = candidates if relation in {"director", "occupation"} else candidates[:1]
        seen_objects = set()
        for claim in selected:
            key = norm(claim.object)
            if key in seen_objects: continue
            seen_objects.add(key)
            edges.append(EvidenceEdge(claim.subject, canonical_predicate(relation), claim.object,
                                      f"{prefix}_v0", f"{prefix}_attr{index}_{len(seen_objects)-1}", claim.source_doc_id,
                                      claim.source_title, claim.source_span, "SUBJECT_TO_OBJECT", claim.confidence))
    return BranchPlan(start, f"{prefix}_anchor", f"{prefix}_aggregate", relations, tuple(edges), True, "")


def plan(question: str, trace: dict) -> dict:
    operation = parse_query_operation(question)
    claims = extract_claims(question, trace) + _supplemental_claims(trace)
    anchors = _mentioned_titles(question, trace)
    required_anchors = int(operation.get("arity", 1))
    if not operation.get("supported"):
        return {"version": VERSION, "question": question, "operation": operation, "anchors": anchors,
                "variables": [], "branches": [], "complete": False,
                "evidence_valid": False, "final_answer_type_valid": False,
                "abstain_reason": "QUERY_OPERATION_UNSUPPORTED", "runtime_gold_access": False}
    if len(anchors) < required_anchors:
        return {"version": VERSION, "question": question, "operation": operation, "anchors": anchors,
                "variables": [], "branches": [], "complete": False,
                "evidence_valid": False, "final_answer_type_valid": True,
                "abstain_reason": "ANCHOR_RECOVERY_FAILED", "runtime_gold_access": False}
    selected_anchors = anchors[:required_anchors]
    if operation["kind"] == "SINGLE_CHAIN":
        relation_sets = [tuple(canonical_predicate(value) for value in operation["relations"])]
    else:
        relations = tuple(operation.get("attribute_relations") or
                          tuple(value for value in (operation.get("inner_relation"), operation.get("attribute_relation")) if value))
        relation_sets = [relations] * required_anchors
    follower = _parallel_follow if operation.get("parallel_attributes") else _follow
    branches = [follower(anchor["surface"], relations, claims, f"b{index}")
                for index, (anchor, relations) in enumerate(zip(selected_anchors, relation_sets))]
    variables = []
    for index, (anchor, relations) in enumerate(zip(selected_anchors, relation_sets)):
        variables.append(TypedVariable(f"b{index}_v0", "ENTITY", "ANCHOR", anchor["surface"]))
        for step, relation in enumerate(relations, 1):
            variables.append(TypedVariable(f"b{index}_v{step}", _predicate_value_type(relation),
                                           "ATTRIBUTE" if step == len(relations) else "INTERMEDIATE"))
    variables.append(TypedVariable("answer", operation["output_type"], "FINAL_ANSWER"))
    complete = all(branch.complete for branch in branches)
    evidence_valid = complete and all(edge.document_id and edge.original_span and edge.direction == "SUBJECT_TO_OBJECT"
                                      for branch in branches for edge in branch.edges)
    if not complete:
        reason = "BRIDGE_RECOVERY_FAILED" if any(len(branch.edges) == 0 and len(branch.relations) > 1 for branch in branches) else "RELATION_BINDING_FAILED"
    elif not evidence_valid:
        reason = "EVIDENCE_NOT_OBSERVABLE"
    else:
        reason = ""
    strict_legal = bool(complete and evidence_valid and operation["output_type"] != "UNSUPPORTED")
    edge_count = sum(len(branch.edges) for branch in branches)
    intervention_eligible = bool(strict_legal and (required_anchors > 1 or edge_count >= 2))
    return {"version": VERSION, "question": question, "operation": operation,
            "anchors": selected_anchors, "variables": [asdict(value) for value in variables],
            "branches": [asdict(branch) for branch in branches], "complete": complete,
            "evidence_valid": evidence_valid, "final_answer_type_valid": operation["output_type"] != "UNSUPPORTED",
            "strict_legal": strict_legal, "intervention_eligible": intervention_eligible,
            "abstain_reason": reason, "runtime_gold_access": False}

