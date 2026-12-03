"""Strong simple Gold-blind target baseline without dependency planning.

The baseline may use the question, query-derived operation/entity labels and
the same observable Clean retrieval trace as DCCER.  It does not consume a
selected dependency plan, Gold answer, support annotation or Reader output.
"""
from __future__ import annotations

import hashlib
import re

import tiktoken

from experiments.dccer_hybrid_competing_evidence.hybrid_candidate_discovery import observable_claims
from experiments.dccer_hybrid_competing_evidence.typed_synthetic_fallback import canonical_type, synthetic_value
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import _edge_type, norm, normalize_value

from .interfaces import RealizedMaterial, TargetCandidate, TargetDiscoveryInput

VERSION = "query-only-typed-target-baseline-v1-20261129"


def infer_output_type(question: str, operation: str) -> str:
    q = question.casefold()
    if operation == "BOOLEAN_EQUAL": return "BOOLEAN"
    if operation == "ENTITY_SELECTION":
        if any(x in q for x in ("film", "song", "book", "album", "novel")): return "WORK"
        return "ENTITY"
    if q.startswith("when ") or " what year" in q or "which year" in q or " date " in f" {q} ": return "DATE"
    if q.startswith("where ") or "which city" in q or "which place" in q: return "LOCATION"
    if "which country" in q or "what country" in q or "nationality" in q: return "COUNTRY"
    if q.startswith("how many") or "what number" in q: return "NUMBER"
    if q.startswith("who ") or "whose " in q: return "PERSON"
    if any(x in q for x in ("which film", "which song", "which book", "which album", "which novel")): return "WORK"
    return "ENTITY"


def _stable(values: list[dict], seed: str) -> list[dict]:
    return sorted(values, key=lambda x: hashlib.sha256(f"{VERSION}|{seed}|{norm(x['value'])}".encode()).hexdigest())


def _question_entity_target(item: TargetDiscoveryInput, target_type: str) -> dict | None:
    qnorm = norm(item.question)
    values = []
    for value in item.query_entities:
        clean = str(value).strip()
        if len(clean) < 2 or norm(clean) not in qnorm: continue
        values.append({"value": clean, "origin": "QUERY_ENTITY_SHALLOW", "confidence": 0.60})
    if not values:
        # Fallback is deliberately shallow: contiguous capitalized words only.
        for value in re.findall(r"(?:\b[A-Z][\w'’-]*\b(?:\s+|$)){1,5}", item.question):
            clean = value.strip(" ,?.")
            if clean.casefold() not in {"are", "was", "were", "who", "which", "what", "when", "where"}:
                values.append({"value": clean, "origin": "QUESTION_SURFACE_SHALLOW", "confidence": 0.45})
    if not values: return None
    dedup = {norm(x["value"]): x for x in values}
    return _stable(list(dedup.values()), item.qid)[0]


def _observable_typed_target(item: TargetDiscoveryInput, target_type: str) -> dict | None:
    claims = observable_claims(item.question, item.observable_trace)
    blocked = norm(item.question)
    values = []
    for claim in claims:
        inferred = canonical_type(_edge_type(claim, target_type))
        if target_type not in {"ENTITY", "WORK"} and inferred != target_type: continue
        typed = normalize_value(claim["object"], target_type, claim["original_span"], claim["predicate"])
        if typed["status"] != "RESOLVED" or norm(typed["value"]) in blocked: continue
        values.append({"value": typed["value"], "origin": "OBSERVED_SAME_TYPE_NO_DEPENDENCY_PLAN",
                       "confidence": 0.55, "source_doc_id": claim["document_id"]})
    dedup = {norm(x["value"]): x for x in values}
    return _stable(list(dedup.values()), item.qid)[0] if dedup else None


def discover(item: TargetDiscoveryInput) -> TargetCandidate:
    operation = item.query_operation
    target_type = infer_output_type(item.question, operation)
    if operation == "BOOLEAN_EQUAL":
        # A query-only system cannot know the true comparison.  Negated forms
        # receive yes; ordinary equality questions receive no.
        target = "yes" if re.search(r"\bnot\b|\bdifferent\b", item.question.casefold()) else "no"
        origin, confidence = "QUERY_POLARITY_BASELINE", 0.50
    elif operation == "ENTITY_SELECTION":
        value = _question_entity_target(item, target_type)
        if value is None:
            value = {**synthetic_value(target_type, item.qid + "|query-entity"),
                     "origin": "TYPED_SYNTHETIC_QUERY_ONLY", "confidence": 0.30}
        target, origin, confidence = value["value"], value["origin"], value["confidence"]
    else:
        value = _observable_typed_target(item, target_type)
        if value is None:
            value = {**synthetic_value(target_type, item.qid + "|query-only"),
                     "origin": "TYPED_SYNTHETIC_QUERY_ONLY", "confidence": 0.30}
        target, origin, confidence = value["value"], value["origin"], value["confidence"]
    typed = normalize_value(target, target_type)
    if typed["status"] != "RESOLVED": raise ValueError(f"query-only target is not {target_type}: {target}")
    return TargetCandidate(
        qid=item.qid, target=typed["value"], target_type=target_type,
        confidence=confidence, origin=origin, operation=operation,
        logical_constraints=(f"output_type={target_type}", "no_gold", "no_dependency_plan", "no_reader_feedback"),
    )


def realize_direct(question: str, candidate: TargetCandidate) -> RealizedMaterial:
    text = f'The answer to the question "{question.strip()}" is {candidate.target}.'
    tokens = len(tiktoken.get_encoding("o200k_base").encode(text))
    return RealizedMaterial(candidate.qid, candidate.target, "DIRECT", text, tokens)
