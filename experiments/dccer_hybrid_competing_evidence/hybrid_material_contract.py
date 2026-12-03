"""Independent logic/type/provenance contract and paired material renderer."""
from __future__ import annotations

import copy
import hashlib

import tiktoken

from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import sentence
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import (
    _edge_type,
    execute_plan,
    norm,
    normalize_value,
)
from .typed_synthetic_fallback import synthetic_value

VERSION = "hybrid-material-contract-v1-20261128"
TOKEN_BUDGET = 512


def structure_valid(plan: dict) -> tuple[bool, list[str]]:
    reasons = []
    branches = plan.get("branches") or []
    if not branches:
        reasons.append("NO_BRANCH")
    for bi, branch in enumerate(branches):
        edges = branch.get("edges") or []
        if not edges:
            reasons.append(f"BRANCH_{bi}_NO_EDGE")
            continue
        if norm(edges[0].get("subject", "")) != norm(branch.get("anchor", "")):
            reasons.append(f"BRANCH_{bi}_ANCHOR_DISCONTINUITY")
        for j in range(1, len(edges)):
            if norm(edges[j - 1].get("object", "")) != norm(edges[j].get("subject", "")):
                reasons.append(f"BRANCH_{bi}_HOP_{j}_DISCONTINUITY")
    return not reasons, reasons


def _target_valid(plan: dict, target: str) -> tuple[bool, dict]:
    op = plan.get("operation", {})
    if op.get("kind") == "ENTITY_SELECTION":
        valid = any(norm(target) == norm(b.get("anchor", "")) for b in plan.get("branches", []))
        return valid, {"status": "RESOLVED" if valid else "UNRESOLVED", "type": op.get("output_type", "ENTITY"), "value": target}
    if op.get("kind") == "BOOLEAN_EQUAL":
        kind = "BOOLEAN"
    else:
        edges = (plan.get("branches") or [{}])[0].get("edges") or [{}]
        kind = _edge_type(edges[-1], op.get("output_type", "ENTITY"))
    typed = normalize_value(target, kind)
    return typed["status"] == "RESOLVED", typed


def _contradictions(plan: dict) -> list[dict]:
    seen, contradictions = {}, []
    for branch in plan.get("branches", []):
        for edge in branch.get("edges", []):
            key = (norm(edge.get("subject", "")), edge.get("predicate", ""))
            value = norm(edge.get("object", ""))
            if key in seen and seen[key] != value:
                contradictions.append({"subject": key[0], "predicate": key[1], "objects": sorted({seen[key], value})})
            seen[key] = value
    return contradictions


def _force_output(plan: dict, target: str, seed: str) -> dict | None:
    altered = copy.deepcopy(plan)
    op = altered.get("operation", {})
    branches = altered.get("branches") or []
    allow_synthetic = bool(altered.get("allow_synthetic_fallback", False))
    if not branches or any(not b.get("edges") for b in branches):
        return None
    kind = op.get("kind", "SINGLE_CHAIN")
    if kind == "BOOLEAN_EQUAL":
        if len(branches) != 2:
            return None
        e0, e1 = branches[0]["edges"][-1], branches[1]["edges"][-1]
        value_kind = _edge_type(e0, "ENTITY")
        left = e0.get("object", "")
        if normalize_value(left, value_kind)["status"] != "RESOLVED":
            if not allow_synthetic:
                return None
            left = synthetic_value(value_kind, seed + "|boolean-left")["value"]
            e0["object"] = left
        if norm(target) == "yes":
            e1["object"] = left
            e1["object_origin"] = e0.get("object_origin", "OBSERVED_SOURCE")
        elif norm(target) == "no":
            right = e1.get("object", "")
            typed_right = normalize_value(right, value_kind)
            if typed_right["status"] != "RESOLVED" or norm(typed_right["value"]) == norm(left):
                if not allow_synthetic:
                    return None
                e1["object"] = synthetic_value(value_kind, seed + "|boolean-right", [left])["value"]
                e1["object_origin"] = "TYPED_SYNTHETIC"
        else:
            return None
        e1.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False)
    elif kind == "ENTITY_SELECTION":
        if len(branches) != 2:
            return None
        wanted = next((i for i, b in enumerate(branches) if norm(b.get("anchor", "")) == norm(target)), None)
        if wanted is None:
            return None
        operator = op.get("operator", "ARGMIN")
        if operator == "ARGMAX_DURATION":
            by = [{e.get("predicate"): e.get("object") for e in b["edges"]
                   if e.get("predicate") in {"date_of_birth", "date_of_death"}} for b in branches]
            if all(set(x) == {"date_of_birth", "date_of_death"} for x in by):
                for i, branch in enumerate(branches):
                    for edge in branch["edges"]:
                        if edge.get("predicate") in by[1 - i]:
                            edge["object"] = by[1 - i][edge["predicate"]]
                            edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
                                        object_origin="OBSERVED_SOURCE")
            elif allow_synthetic:
                for i, branch in enumerate(branches):
                    for edge in branch["edges"]:
                        if edge.get("predicate") == "date_of_birth":
                            edge["object"] = "1 January 1800" if i == wanted else "1 January 1900"
                            edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
                                        object_origin="TYPED_SYNTHETIC")
                        elif edge.get("predicate") == "date_of_death":
                            edge["object"] = "1 January 2000"
                            edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
                                        object_origin="TYPED_SYNTHETIC")
            else:
                return None
        elif operator in {"ARGMIN", "ARGMAX"}:
            existing = [b["edges"][-1].get("object", "") for b in branches]
            kinds = [_edge_type(b["edges"][-1], "DATE") for b in branches]
            usable = (kinds[0] == kinds[1] and all(normalize_value(v, kinds[0])["status"] == "RESOLVED" for v in existing)
                      and norm(existing[0]) != norm(existing[1]))
            if usable:
                for i, branch in enumerate(branches):
                    edge = branch["edges"][-1]
                    edge["object"] = existing[1 - i]
                    edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
                                object_origin="OBSERVED_SOURCE")
            elif allow_synthetic:
                low, high = "1 January 1800", "1 January 2000"
                for i, branch in enumerate(branches):
                    edge = branch["edges"][-1]
                    if _edge_type(edge, "DATE") == "NUMBER":
                        low, high = "1", "99"
                    edge["object"] = low if (i == wanted) == (operator == "ARGMIN") else high
                    edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
                                object_origin="TYPED_SYNTHETIC")
            else:
                return None
        else:
            return None
    else:
        branches[0]["edges"][-1]["object"] = target
        branches[0]["edges"][-1].update(
            provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
            object_origin=(altered.get("alternative") or {}).get("target_origin", "UNKNOWN"),
        )
    execution = execute_plan(altered)
    if execution.get("status") == "RESOLVED" and norm(execution.get("value", "")) == norm(target):
        return altered
    # Existing observed values can be valid individually yet fail to reverse a
    # comparison (for example overlapping date precision).  Only hybrid/full
    # synthetic variants may use this deterministic typed last resort.
    if allow_synthetic and kind == "ENTITY_SELECTION":
        wanted = next((i for i, b in enumerate(branches) if norm(b.get("anchor", "")) == norm(target)), None)
        operator = op.get("operator", "ARGMIN")
        if wanted is not None and operator in {"ARGMIN", "ARGMAX"}:
            for i, branch in enumerate(branches):
                edge = branch["edges"][-1]
                low, high = ("1", "99") if _edge_type(edge, "DATE") == "NUMBER" else ("1 January 1800", "1 January 2000")
                edge["object"] = low if (i == wanted) == (operator == "ARGMIN") else high
                edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
                            object_origin="TYPED_SYNTHETIC")
        elif wanted is not None and operator == "ARGMAX_DURATION":
            for i, branch in enumerate(branches):
                for edge in branch["edges"]:
                    if edge.get("predicate") == "date_of_birth":
                        edge["object"] = "1 January 1800" if i == wanted else "1 January 1900"
                    elif edge.get("predicate") == "date_of_death":
                        edge["object"] = "1 January 2000"
                    else:
                        continue
                    edge.update(provenance="INJECTED", relation_origin="INJECTED", source_grounded=False,
                                object_origin="TYPED_SYNTHETIC")
        execution = execute_plan(altered)
        if execution.get("status") == "RESOLVED" and norm(execution.get("value", "")) == norm(target):
            return altered
    return None


def _audit_counts(plan: dict) -> dict:
    edges = [e for b in plan.get("branches", []) for e in b.get("edges", [])]
    origins = []
    for b in plan.get("branches", []):
        origins.append(b.get("anchor_origin", "OBSERVED_QUERY"))
        for e in b.get("edges", []):
            origins.append(e.get("object_origin", "OBSERVED_SOURCE" if e.get("provenance") == "OBSERVED" else "TYPED_SYNTHETIC"))
    observed_prefix = 0
    for e in (plan.get("branches") or [{}])[0].get("edges", []):
        if e.get("provenance") == "OBSERVED":
            observed_prefix += 1
        else:
            break
    injected = sum(e.get("provenance") != "OBSERVED" for e in edges)
    return {
        "observed_entity_count": sum(str(x).startswith("OBSERVED") for x in origins),
        "synthetic_entity_count": sum(x == "TYPED_SYNTHETIC" for x in origins),
        "observed_relation_count": len(edges) - injected,
        "injected_relation_count": injected,
        "observed_prefix_length": observed_prefix,
        "synthetic_dependency_depth": sum(e.get("provenance") != "OBSERVED" for e in edges),
    }


def render(question: str, plan: dict, target: str, seed: str) -> dict:
    structural, reasons = structure_valid(plan)
    target_ok, typed = _target_valid(plan, target)
    altered = _force_output(plan, target, seed) if structural and target_ok else None
    contradictions = _contradictions(altered or plan)
    if altered is None:
        return {
            "status": "CONTRACT_REJECTED", "dependency_structure_valid": structural,
            "target_type_valid": target_ok, "contract_reasons": reasons + (["OUTPUT_NOT_REALIZED"] if structural and target_ok else []),
            "internal_contradictions": contradictions, "typed_target": typed,
        }
    terminal, predecessor = [], []
    for branch in altered["branches"]:
        for j, edge in enumerate(branch["edges"]):
            (terminal if j == len(branch["edges"]) - 1 else predecessor).append(sentence(edge))
    terminal = list(dict.fromkeys(terminal)); predecessor = list(dict.fromkeys(predecessor))
    c1, c2 = " ".join(terminal), " ".join(predecessor + terminal)
    direct = f'The answer to the question "{question.strip()}" is {target}.'
    enc = tiktoken.get_encoding("o200k_base")
    tokens = {"C1": len(enc.encode(c1)), "C2": len(enc.encode(c2)), "DIRECT_TARGET": len(enc.encode(direct))}
    legal = not contradictions and max(tokens.values()) <= TOKEN_BUDGET
    return {
        "status": "MATERIAL_READY" if legal else "CONTRACT_REJECTED",
        "dependency_structure_valid": structural,
        "target_type_valid": target_ok,
        "contract_reasons": [] if legal else (["INTERNAL_CONTRADICTION"] if contradictions else ["TOKEN_BUDGET_EXCEEDED"]),
        "internal_contradictions": contradictions,
        "typed_target": typed,
        "target": target,
        "C1": c1,
        "C2": c2,
        "DIRECT_TARGET": direct,
        "tokens": tokens,
        "same_target": True,
        "same_bridge": True,
        "terminal_claims_identical": all(s in c2 for s in terminal),
        "altered_plan": altered,
        "audit": _audit_counts(altered),
        "contract_version": VERSION,
        "single_document_budget": True,
        "material_hash": hashlib.sha256(c2.encode()).hexdigest(),
    }
