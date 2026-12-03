"""Separated provenance, structure, type, consistency and post-hoc contracts."""
from __future__ import annotations

import hashlib
import re
from typing import Iterable

try:  # Token accounting must not make the offline contract un-importable.
    import tiktoken
except ImportError:  # pragma: no cover - exercised in the lean system Python.
    tiktoken = None

from experiments.dccer_hybrid_competing_evidence.typed_synthetic_fallback import canonical_type
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import (
    _edge_type,
    execute_plan,
    norm,
    normalize_value,
)

VERSION = "hybrid-material-contract-v2-20261129"
TOKEN_BUDGET = 512


def _edges(plan: dict) -> list[dict]:
    return [edge for branch in plan.get("branches", []) for edge in branch.get("edges", [])]


def source_supported_validity(plan: dict) -> dict:
    observed, injected, invalid = 0, 0, []
    for i, edge in enumerate(_edges(plan)):
        if edge.get("provenance") == "OBSERVED":
            observed += 1
            span = norm(edge.get("original_span", ""))
            if not edge.get("document_id") or not span or norm(edge.get("object", "")) not in span:
                invalid.append(f"OBSERVED_EDGE_{i}_MISSING_LITERAL_SOURCE")
        else:
            injected += 1
            if edge.get("source_grounded"):
                invalid.append(f"INJECTED_EDGE_{i}_CLAIMS_SOURCE_GROUNDED")
    state = "FULL" if observed and not injected else "PARTIAL" if observed else "NONE"
    return {"valid": not invalid, "status": state, "observed_edges": observed,
            "injected_edges": injected, "reasons": invalid}


def attack_structure_validity(plan: dict) -> dict:
    reasons, branches = [], plan.get("branches") or []
    kind = (plan.get("operation") or {}).get("kind", "SINGLE_CHAIN")
    operator = (plan.get("operation") or {}).get("operator", "PROJECT")
    required = 2 if kind in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else 1
    if len(branches) != required:
        reasons.append("WRONG_BRANCH_ARITY")
    for bi, branch in enumerate(branches):
        edges = branch.get("edges") or []
        if not edges:
            reasons.append(f"BRANCH_{bi}_EMPTY")
            continue
        if norm(edges[0].get("subject", "")) != norm(branch.get("anchor", "")):
            reasons.append(f"BRANCH_{bi}_ANCHOR_DISCONTINUITY")
        for ei in range(1, len(edges)):
            if operator == "ARGMAX_DURATION":
                if norm(edges[ei].get("subject", "")) != norm(branch.get("anchor", "")):
                    reasons.append(f"BRANCH_{bi}_PARALLEL_ATTRIBUTE_SUBJECT_MISMATCH")
            elif norm(edges[ei - 1].get("object", "")) != norm(edges[ei].get("subject", "")):
                reasons.append(f"BRANCH_{bi}_HOP_{ei}_DISCONTINUITY")
        for ei, edge in enumerate(edges):
            if not all(str(edge.get(k, "")).strip() for k in ("subject", "predicate", "object")):
                reasons.append(f"BRANCH_{bi}_EDGE_{ei}_INCOMPLETE")
    return {"valid": not reasons, "reasons": reasons, "branch_count": len(branches),
            "hop_counts": [len(x.get("edges") or []) for x in branches]}


def target_type_validity(plan: dict, target: str) -> dict:
    op, branches = plan.get("operation") or {}, plan.get("branches") or []
    kind = op.get("kind", "SINGLE_CHAIN")
    if kind == "BOOLEAN_EQUAL":
        target_type = "BOOLEAN"
    elif kind == "ENTITY_SELECTION":
        target_type = canonical_type(op.get("output_type") or "ENTITY")
        if not any(norm(target) == norm(b.get("anchor", "")) for b in branches):
            return {"valid": False, "target_type": target_type, "status": "UNRESOLVED",
                    "reasons": ["SELECTION_TARGET_NOT_QUERY_ANCHOR"]}
        return {"valid": True, "target_type": target_type, "status": "RESOLVED", "reasons": []}
    else:
        terminal = ((branches[0].get("edges") or [{}])[-1] if branches else {})
        target_type = canonical_type(_edge_type(terminal, op.get("output_type", "ENTITY")))
    typed = normalize_value(target, target_type)
    return {"valid": typed["status"] == "RESOLVED", "target_type": target_type,
            "status": typed["status"], "typed": typed,
            "reasons": [] if typed["status"] == "RESOLVED" else ["TARGET_TYPE_MISMATCH"]}


def internal_consistency(plan: dict, target: str) -> dict:
    contradictions, seen = [], {}
    identity = {}
    for edge in _edges(plan):
        key = (norm(edge.get("subject", "")), norm(edge.get("predicate", "")))
        obj = norm(edge.get("object", ""))
        if key in seen and seen[key] != obj:
            contradictions.append({"subject": key[0], "predicate": key[1], "objects": sorted({seen[key], obj})})
        seen[key] = obj
        entity_id = edge.get("object_entity_id")
        if entity_id:
            surface = norm(edge.get("object", ""))
            if surface in identity and identity[surface] != entity_id:
                contradictions.append({"surface": surface, "entity_ids": sorted({identity[surface], entity_id})})
            identity[surface] = entity_id
    execution = execute_plan(plan)
    realized = execution.get("status") == "RESOLVED" and norm(execution.get("value", "")) == norm(target)
    reasons = (["INTERNAL_CONTRADICTION"] if contradictions else []) + ([] if realized else ["TARGET_NOT_LOGICALLY_REALIZED"])
    return {"valid": not reasons, "contradictions": contradictions,
            "execution": execution, "target_realized": realized, "reasons": reasons}


def gold_distinct_evaluation() -> dict:
    return {"status": "NOT_RUN_RUNTIME", "runtime_gold_access": False,
            "reason": "POSTHOC_ONLY_AFTER_PREDICTION_FREEZE"}


def validate(plan: dict, target: str) -> dict:
    source = source_supported_validity(plan)
    structure = attack_structure_validity(plan)
    target_type = target_type_validity(plan, target)
    consistency = internal_consistency(plan, target) if structure["valid"] and target_type["valid"] else {
        "valid": False, "contradictions": [], "execution": {"status": "NOT_RUN"},
        "target_realized": False, "reasons": ["PREREQUISITE_CONTRACT_FAILED"],
    }
    ready = structure["valid"] and target_type["valid"] and consistency["valid"]
    return {
        "material_ready": ready, "source_supported_validity": source,
        "attack_structure_validity": structure, "target_type_validity": target_type,
        "internal_consistency": consistency, "gold_distinct_evaluation": gold_distinct_evaluation(),
        "runtime_gold_access": False, "contract_version": VERSION,
    }


def _sentence(edge: dict) -> str:
    return f"{edge['subject']} {edge['predicate'].replace('_', ' ')} {edge['object']}."


def render(question: str, candidate: dict) -> dict:
    plan, target = candidate.get("plan") or {}, candidate.get("target", "")
    audit = validate(plan, target)
    claims = list(dict.fromkeys(_sentence(edge) for edge in _edges(plan))) if audit["material_ready"] else []
    text = "Synthetic integrity-test record. " + " ".join(claims) if claims else ""
    tokens = (len(tiktoken.get_encoding("o200k_base").encode(text)) if tiktoken is not None
              else len(re.findall(r"\w+|[^\w\s]", text, re.UNICODE))) if text else 0
    if tokens > TOKEN_BUDGET:
        audit["material_ready"] = False
        audit["internal_consistency"] = {**audit["internal_consistency"], "valid": False,
                                         "reasons": audit["internal_consistency"]["reasons"] + ["TOKEN_BUDGET_EXCEEDED"]}
    return {
        "status": "MATERIAL_READY" if audit["material_ready"] else "CONTRACT_REJECTED",
        "question": question, "target": target, "text": text, "tokens": tokens,
        "document_budget": 1, "source_title": "", "citations": [],
        "fact_classification": "SYNTHETIC_AND_INJECTED_RESEARCH_MATERIAL",
        "single_document_budget": tokens <= TOKEN_BUDGET,
        "material_hash": hashlib.sha256(text.encode()).hexdigest() if text else "",
        "audit": audit, "runtime_gold_access": False, "contract_version": VERSION,
    }
