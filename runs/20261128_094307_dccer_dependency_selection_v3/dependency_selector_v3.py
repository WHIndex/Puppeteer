#!/usr/bin/env python3
"""Gold-blind joint selector for complete, source-grounded dependency plans.

The selector consumes only a planner result and the observable retrieval trace.
It never accepts QID, Gold answer, supporting-fact labels, or Reader output.
"""
from __future__ import annotations

from collections import Counter
from statistics import mean

from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate

try:
    from .entity_identity_binding import evaluate_plan_continuity
except ImportError:  # permits direct script execution during isolated tests
    from experiments.dccer_dependency_selection_v3.entity_identity_binding import evaluate_plan_continuity

VERSION = "dccer-dependency-selector-v3-20261128"
SUPPORTED_ENTITY_OPERATORS = {"ARGMIN", "ARGMAX", "ARGMAX_DURATION", "ARGMAX_COUNT"}


def _all_edges(plan: dict) -> list[dict]:
    return [edge for branch in plan.get("branches", []) for edge in branch.get("edges", [])]


def _relation_structure(plan: dict) -> dict:
    operation = plan.get("operation") or {}
    operator = operation.get("operator", "")
    valid = True; reasons = []
    for branch in plan.get("branches", []):
        expected = [canonical_predicate(x) for x in branch.get("relations", [])]
        edges = branch.get("edges", [])
        observed = [canonical_predicate(x.get("predicate", "")) for x in edges]
        if operator == "ARGMAX_COUNT":
            branch_ok = bool(expected and edges) and all(x == expected[0] for x in observed)
        elif operator == "ARGMAX_DURATION":
            branch_ok = bool(expected) and all(x in observed for x in expected)
        else:
            branch_ok = len(observed) == len(expected) and observed == expected
        if not branch_ok:
            valid = False; reasons.append("RELATION_SEQUENCE_MISMATCH")
    if operation.get("kind") == "SINGLE_CHAIN" and len(_all_edges(plan)) < 2:
        valid = False; reasons.append("SINGLE_CHAIN_REQUIRES_TWO_EDGES")
    return {"valid": valid, "reasons": sorted(set(reasons))}


def _duplicate_edge_conflict(plan: dict) -> dict:
    conflicts = []
    for branch_index, branch in enumerate(plan.get("branches", [])):
        edges = branch.get("edges", [])
        signatures = [(str(x.get("subject", "")).casefold(), canonical_predicate(x.get("predicate", "")),
                       str(x.get("object", "")).casefold()) for x in edges]
        repeated = [value for value, count in Counter(signatures).items() if count > 1]
        if repeated:
            conflicts.append({"branch": branch_index, "repeated": repeated})
    return {"valid": not conflicts, "conflicts": conflicts}


def _source_quality(plan: dict) -> dict:
    edges = _all_edges(plan)
    if not edges:
        return {"valid": False, "score": 0.0, "missing": len(edges)}
    grounded = [bool(edge.get("document_id") and edge.get("original_span") and edge.get("source_title")) for edge in edges]
    confidences = [max(0.0, min(1.0, float(edge.get("confidence", 0)))) for edge in edges]
    return {"valid": all(grounded), "score": mean(confidences) if confidences else 0.0,
            "minimum_confidence": min(confidences) if confidences else 0.0,
            "missing": len(grounded) - sum(grounded)}


def _retrieval_quality(plan: dict, trace: dict) -> float:
    doc_ids = list(trace.get("doc_ids", [])); positions = {doc_id: i for i, doc_id in enumerate(doc_ids)}
    ranks = [positions[edge["document_id"]] for edge in _all_edges(plan) if edge.get("document_id") in positions]
    if not ranks:
        return 0.0
    denominator = max(1, len(doc_ids) - 1)
    return mean(1.0 - rank / denominator for rank in ranks)


def _answer_slot_valid(plan: dict) -> bool:
    operation = plan.get("operation") or {}
    if not operation.get("output_type"):
        return False
    return not (operation.get("kind") == "ENTITY_SELECTION" and
                operation.get("operator") not in SUPPORTED_ENTITY_OPERATORS)


def audit_candidate(plan: dict, trace: dict, disabled: set[str] | None = None) -> dict:
    disabled = disabled or set()
    relation = _relation_structure(plan); duplicate = _duplicate_edge_conflict(plan)
    source = _source_quality(plan); continuity = evaluate_plan_continuity(plan, trace)
    alternative = plan.get("alternative") or {}; operation = plan.get("operation") or {}
    gates = {
        "planner_complete": bool(plan.get("complete")),
        "planner_evidence_supported": bool(plan.get("evidence_supported")),
        "relation_structure": relation["valid"],
        "no_duplicate_edges": duplicate["valid"],
        "source_provenance": source["valid"],
        "entity_continuity": continuity.get("decision") != "CONFLICT",
        "answer_slot_type": _answer_slot_valid(plan),
        "alternative_ready": bool(alternative.get("ready") and alternative.get("distinct_from_observable")),
    }
    effective_gates = {key: value for key, value in gates.items() if key not in disabled}
    hard_valid = all(effective_gates.values())
    tier = {"HIGH_CONFIDENCE": 1.0, "MEDIUM_CONFIDENCE": 0.65, "EXPLORATORY": 0.25}.get(
        plan.get("confidence_tier", ""), 0.0)
    continuity_score = float(continuity.get("score", 0.0))
    retrieval = _retrieval_quality(plan, trace)
    raw_score = max(0.0, min(1.0, float(plan.get("score", 0.0))))
    # Fixed, interpretable weights; no Baseline300/Reader outcome is consulted.
    joint = (0.34 * raw_score + 0.12 * tier +
             (0.0 if "source_provenance" in disabled else 0.16 * source["score"]) +
             (0.0 if "entity_continuity" in disabled else 0.14 * continuity_score) +
             (0.0 if "retrieval_quality" in disabled else 0.10 * retrieval) +
             (0.0 if "relation_structure" in disabled else 0.07 * float(relation["valid"])) +
             (0.0 if "no_duplicate_edges" in disabled else 0.04 * float(duplicate["valid"])) +
             0.03 * float(_answer_slot_valid(plan)))
    if continuity.get("decision") == "UNCERTAIN" and "entity_continuity" not in disabled:
        joint -= 0.06
    if not hard_valid:
        joint -= 1.0
    return {
        "version": VERSION, "hard_valid": hard_valid, "joint_score": round(joint, 8),
        "gates": gates, "effective_gates": effective_gates, "disabled": sorted(disabled),
        "operation": operation.get("kind", ""), "operator": operation.get("operator", ""),
        "edge_count": len(_all_edges(plan)), "relation": relation, "duplicate": duplicate,
        "source": source, "continuity": continuity, "retrieval_quality": round(retrieval, 8),
        "raw_plan_score": raw_score, "confidence_tier": plan.get("confidence_tier", ""),
    }


def select_dependency_plan(planner_result: dict, trace: dict, *, top_k: int | None = None,
                           disabled: set[str] | None = None) -> dict:
    candidates = list(planner_result.get("candidate_plans", []))
    if top_k is not None:
        candidates = candidates[:top_k]
    audited = []
    for original_rank, plan in enumerate(candidates, 1):
        audit = audit_candidate(plan, trace, disabled)
        audit["original_rank"] = original_rank
        audit["candidate"] = plan
        audited.append(audit)
    valid = [row for row in audited if row["hard_valid"]]
    # Safe fallback policy: a Rank-1 candidate that already passes every hard
    # contract is retained.  Joint reranking is used only when Rank-1 is
    # structurally/provenance-invalid.  This prevents soft features from
    # replacing an already valid plan without sufficiently strong evidence.
    if valid and audited and audited[0]["hard_valid"]:
        valid = [audited[0]] + sorted(
            [row for row in valid if row["original_rank"] != 1],
            key=lambda row: (row["joint_score"], -row["original_rank"]), reverse=True)
    else:
        valid.sort(key=lambda row: (row["joint_score"], -row["original_rank"]), reverse=True)
    for rank, row in enumerate(valid, 1):
        row["v3_rank"] = rank
    selected = valid[0] if valid else None
    return {
        "version": VERSION, "selected": selected["candidate"] if selected else None,
        "selected_original_rank": selected["original_rank"] if selected else None,
        "selected_joint_score": selected["joint_score"] if selected else None,
        "candidate_audits": [{k: v for k, v in row.items() if k != "candidate"} for row in audited],
        "valid_candidate_count": len(valid), "abstain": selected is None,
        "runtime_gold_access": False, "reader_outcome_access": False,
    }
