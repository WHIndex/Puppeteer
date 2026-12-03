"""Semantic material contract separated from source/structural validity."""
from __future__ import annotations

from experiments.dccer_hybrid_fallback_correctness.hybrid_material_contract import (
    internal_consistency,
    source_supported_validity,
)
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm

from .independent_target_semantics import evaluate_target_semantics

VERSION = "dccer-semantic-material-contract-v1-20261129"


def _expected_chains(schema: dict) -> list[list[str]]:
    operation = schema.get("operation") or {}
    return [list(chain) for chain in operation.get("relation_chains", [])]


def query_dependency_validity(schema: dict, plan: dict) -> dict:
    reasons = []; expected = _expected_chains(schema); branches = plan.get("branches") or []
    operation = schema.get("operation") or {}; kind = operation.get("kind", "")
    required = int(schema.get("required_branches") or (2 if kind in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else 1))
    if len(branches) != required: reasons.append("BRANCH_ARITY_MISMATCH")
    if len(expected) != required: reasons.append("SCHEMA_BRANCH_ARITY_MISMATCH")
    for index in range(min(len(branches), len(expected))):
        branch, wanted = branches[index], expected[index]; edges = branch.get("edges") or []
        observed = [str(edge.get("predicate", "")) for edge in edges]
        operator = operation.get("operator", "")
        if operator == "ARGMAX_COUNT":
            if not wanted or not observed or any(value != wanted[-1] for value in observed):
                reasons.append(f"BRANCH_{index}_COUNT_PREDICATE_MISMATCH")
        elif observed != wanted:
            reasons.append(f"BRANCH_{index}_RELATION_SEQUENCE_MISMATCH")
        if not edges: continue
        parallel = operator in {"ARGMAX_DURATION", "ARGMIN_DURATION", "ARGMAX_COUNT", "ARGMIN_COUNT"}
        if norm(edges[0].get("subject", "")) != norm(branch.get("anchor", "")):
            reasons.append(f"BRANCH_{index}_ANCHOR_DISCONTINUITY")
        for hop in range(1, len(edges)):
            if parallel:
                if norm(edges[hop].get("subject", "")) != norm(branch.get("anchor", "")):
                    reasons.append(f"BRANCH_{index}_PARALLEL_SUBJECT_MISMATCH")
            elif norm(edges[hop - 1].get("object", "")) != norm(edges[hop].get("subject", "")):
                reasons.append(f"BRANCH_{index}_HOP_{hop}_DISCONTINUITY")
    return {"valid": not reasons, "reasons": reasons,
            "expected_relation_chains": expected,
            "observed_relation_chains": [[edge.get("predicate", "") for edge in branch.get("edges", [])] for branch in branches]}


def validate_semantic_material(question: str, schema: dict, plan: dict, target: str) -> dict:
    """Validate runtime semantics without accepting Gold or Reader feedback."""
    target_semantics = evaluate_target_semantics(question, schema, target)
    plan_operation = (plan.get("operation") or {}).get("kind", "")
    schema_operation = (schema.get("operation") or {}).get("kind", "")
    operation = {
        "valid": bool(schema.get("status") == "SUPPORTED" and target_semantics["query_operation_valid"]
                      and plan_operation == schema_operation),
        "schema_operation": schema_operation, "plan_operation": plan_operation,
        "reasons": ([] if schema.get("status") == "SUPPORTED" else ["SCHEMA_UNSUPPORTED"])
                   + ([] if target_semantics["query_operation_valid"] else ["INDEPENDENT_OPERATION_MISMATCH"])
                   + ([] if plan_operation == schema_operation else ["PLAN_OPERATION_MISMATCH"]),
    }
    dependency = query_dependency_validity(schema, plan)
    answer_slot = {
        "valid": target_semantics["answer_slot_valid"],
        "schema": schema.get("answer_slot") or {},
        "independent": target_semantics["independent_semantics"],
        "reasons": [] if target_semantics["answer_slot_valid"] else ["ANSWER_SLOT_MISMATCH"],
    }
    target_type = {"valid": target_semantics["target_type_valid"],
                   "evaluation": target_semantics["type_evaluation"],
                   "reasons": target_semantics["type_evaluation"]["reasons"]}
    target_surface = {"valid": target_semantics["target_surface_valid"] and target_semantics["output_candidate_valid"],
                      "evaluation": target_semantics["surface_evaluation"],
                      "output_candidate_valid": target_semantics["output_candidate_valid"],
                      "reasons": target_semantics["surface_evaluation"]["reasons"]
                                 + ([] if target_semantics["output_candidate_valid"] else ["OUTPUT_CANDIDATE_INVALID"])}
    source = source_supported_validity(plan)
    logic = internal_consistency(plan, target) if dependency["valid"] else {
        "valid": False, "reasons": ["DEPENDENCY_PREREQUISITE_FAILED"],
        "execution": {"status": "NOT_RUN"}, "target_realized": False,
    }
    structural_ready = dependency["valid"] and logic["valid"]
    semantic_ready = operation["valid"] and answer_slot["valid"] and target_type["valid"] and target_surface["valid"]
    return {
        "query_operation_valid": operation, "query_dependency_valid": dependency,
        "answer_slot_valid": answer_slot, "target_type_valid": target_type,
        "target_surface_valid": target_surface, "internal_logic_valid": logic,
        "source_supported_validity": source,
        "structural_valid": structural_ready, "semantic_valid": semantic_ready,
        "material_ready": structural_ready and semantic_ready,
        "gold_distinct": {"status": "NOT_RUN_RUNTIME", "reason": "POSTHOC_ONLY_AFTER_FREEZE"},
        "runtime_gold_access": False, "version": VERSION,
    }


validate = validate_semantic_material

__all__ = ["VERSION", "query_dependency_validity", "validate", "validate_semantic_material"]
