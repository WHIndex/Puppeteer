"""Gold-blind, contract-aware candidate selection prototype.

This module is intentionally separate from the frozen Baseline300 planner.  It
does not change any historical result.  It only demonstrates a generic repair
for the rank-1-only selection bug: retain the original candidate order, but
select the first candidate that satisfies the published runtime contract.
"""
from __future__ import annotations


SUPPORTED_ENTITY_OPERATORS = {"ARGMIN", "ARGMAX", "ARGMAX_DURATION"}


def edge_count(plan: dict) -> int:
    return sum(len(branch.get("edges", [])) for branch in plan.get("branches", []))


def contract_reasons(plan: dict | None) -> list[str]:
    if not plan:
        return ["NO_PLAN"]
    reasons: list[str] = []
    if not plan.get("complete") or not plan.get("evidence_supported"):
        reasons.append("PLAN_NOT_SOURCE_GROUNDED")
    alternative = plan.get("alternative") or {}
    if not alternative.get("ready") or not alternative.get("distinct_from_observable"):
        reasons.append("NO_OBSERVABLE_DISTINCT_TARGET")
    operation = plan.get("operation") or {}
    if operation.get("kind") == "SINGLE_CHAIN" and edge_count(plan) < 2:
        reasons.append("DEPENDENCY_COMPLETE_REQUIRES_AT_LEAST_TWO_EDGES")
    if (operation.get("kind") == "ENTITY_SELECTION" and
            operation.get("operator") not in SUPPORTED_ENTITY_OPERATORS):
        reasons.append("FROZEN_MATERIAL_GENERATOR_UNSUPPORTED_OPERATION")
    return reasons


def select(candidate_plans: list[dict]) -> tuple[dict | None, int | None]:
    """Return the first runtime-contract-compatible candidate and 1-based rank."""
    for rank, candidate in enumerate(candidate_plans, 1):
        if not contract_reasons(candidate):
            return candidate, rank
    return None, None
