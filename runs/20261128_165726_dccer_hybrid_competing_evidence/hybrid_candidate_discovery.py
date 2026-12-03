"""Source-prioritized plan/target discovery without Gold or Reader feedback."""
from __future__ import annotations

import copy
import hashlib
from dataclasses import asdict, is_dataclass

from experiments.dccer_generalized_dependency_planning.generalized_planner import all_claims
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import repair_source_boundary
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import (
    _edge_type,
    execute_plan,
    norm,
    normalize_value,
)
from .hybrid_material_contract import render
from .minimal_fabrication_policy import select_minimal
from .typed_synthetic_fallback import canonical_type, intermediate_type, synthetic_value

VERSION = "hybrid-candidate-discovery-v1-20261128"
METHODS = ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL")


def _claim_dict(claim) -> dict:
    if is_dataclass(claim):
        value = asdict(claim)
    elif hasattr(claim, "__dict__"):
        value = dict(claim.__dict__)
    else:
        value = dict(claim)
    return {
        "subject": value.get("subject", ""), "predicate": value.get("predicate", ""),
        "object": value.get("object", ""),
        "document_id": value.get("source_doc_id", value.get("document_id", "")),
        "original_span": value.get("source_span", value.get("original_span", "")),
        "source_title": value.get("source_title", ""),
        "provenance": "OBSERVED", "relation_origin": "OBSERVED_SOURCE",
        "object_origin": "OBSERVED_SOURCE", "source_grounded": True,
    }


def observable_claims(question: str, trace: dict) -> list[dict]:
    """Literal source-filtered catalog; no fuzzy/Gold completion."""
    values, seen = [], set()
    visible = set(trace.get("doc_ids", []))
    for raw in all_claims(question, trace):
        claim = _claim_dict(raw)
        if not claim["subject"] or not claim["predicate"] or not claim["object"]:
            continue
        if claim["document_id"] and visible and claim["document_id"] not in visible:
            continue
        span = norm(claim["original_span"])
        if not span or norm(claim["object"]) not in span:
            continue
        key = (norm(claim["subject"]), claim["predicate"], norm(claim["object"]), claim["document_id"])
        if key not in seen:
            seen.add(key); values.append(claim)
    return values


def _requirement(row: dict) -> dict | None:
    selected = row.get("selected_plan") or ((row.get("decisions") or {}).get("BEST_DEV") or {}).get("selected")
    if selected and selected.get("branches"):
        op = copy.deepcopy(selected.get("operation") or {})
        op["anchors"] = [b.get("anchor", "") for b in selected["branches"]]
        op["relation_chains"] = [[e.get("predicate", "") for e in b.get("edges", [])] for b in selected["branches"]]
        return op
    operations = (row.get("v2") or {}).get("operation_candidates") or []
    if not operations:
        return None
    op = copy.deepcopy(operations[0])
    anchors = [a.get("surface", "") for a in (row.get("v2") or {}).get("anchors", []) if a.get("surface")]
    op["anchors"] = anchors
    return op


def _annotate_observed_plan(plan: dict, trace: dict) -> dict:
    fixed = copy.deepcopy(plan)
    visible = set(trace.get("doc_ids", []))
    for branch in fixed.get("branches", []):
        branch["anchor_origin"] = "OBSERVED_QUERY"
        for edge in branch.get("edges", []):
            observed = bool(edge.get("document_id") in visible and edge.get("original_span"))
            edge.update(
                provenance="OBSERVED" if observed else "INJECTED",
                relation_origin="OBSERVED_SOURCE" if observed else "INJECTED",
                object_origin="OBSERVED_SOURCE" if observed else edge.get("object_origin", "TYPED_SYNTHETIC"),
                source_grounded=observed,
            )
    return fixed


def _typed_observed_values(claims: list[dict], target_type: str, predicate: str = "") -> list[dict]:
    target_type = canonical_type(target_type)
    candidates = []
    for claim in claims:
        inferred = canonical_type(_edge_type(claim, target_type))
        if target_type not in {"ENTITY", "WORK"} and inferred != target_type:
            continue
        typed = normalize_value(claim["object"], target_type, claim["original_span"], claim["predicate"])
        if typed["status"] != "RESOLVED":
            continue
        candidates.append({
            "value": typed["value"], "type": target_type,
            "target_origin": "OBSERVED_SAME_PREDICATE" if claim["predicate"] == predicate else "OBSERVED_SAME_TYPE",
            "source_doc_id": claim["document_id"], "source_span": claim["original_span"],
            "source_predicate": claim["predicate"],
        })
    dedup = {}
    for value in candidates:
        key = norm(value["value"])
        old = dedup.get(key)
        if old is None or (value["target_origin"] == "OBSERVED_SAME_PREDICATE" and old["target_origin"] != value["target_origin"]):
            dedup[key] = value
    return sorted(dedup.values(), key=lambda x: (x["target_origin"] != "OBSERVED_SAME_PREDICATE", norm(x["value"])))


def _operation_target(plan: dict | None, requirement: dict | None, claims: list[dict], seed: str, allow_synthetic: bool) -> list[dict]:
    op = (plan or {}).get("operation") or requirement or {}
    kind = op.get("kind", "SINGLE_CHAIN")
    branches = (plan or {}).get("branches") or []
    if kind == "BOOLEAN_EQUAL":
        result = execute_plan(plan) if plan else {}
        value = "no" if norm(result.get("value", "")) == "yes" else "yes" if result.get("status") == "RESOLVED" else "no"
        return [{"value": value, "type": "BOOLEAN", "target_origin": "QUERY_LOGIC_DERIVED"}]
    if kind == "ENTITY_SELECTION":
        anchors = [b.get("anchor", "") for b in branches] or list((requirement or {}).get("anchors", []))
        clean = execute_plan(plan).get("value", "") if plan else ""
        values = [x for x in anchors if x and norm(x) != norm(clean)] or [x for x in anchors if x]
        return [{"value": x, "type": op.get("output_type", "ENTITY"), "target_origin": "OBSERVED_QUERY_ENTITY"} for x in values[:4]]
    terminal = ((branches[0].get("edges") or [{}])[-1] if branches else {})
    predicate = terminal.get("predicate") or (((requirement or {}).get("relation_chains") or [[""]])[0] or [""])[-1]
    target_type = canonical_type(_edge_type(terminal, op.get("output_type", "ENTITY")))
    excluded = [terminal.get("object", "")] + [b.get("anchor", "") for b in branches]
    observed = [x for x in _typed_observed_values(claims, target_type, predicate) if norm(x["value"]) not in {norm(v) for v in excluded}]
    values = observed[:8]
    if allow_synthetic:
        values.append({**synthetic_value(target_type, seed + "|target", excluded + [x["value"] for x in values]),
                       "target_origin": "TYPED_SYNTHETIC"})
    return values


def _observed_object(claims: list[dict], subject: str, predicate: str, expected_type: str, excluded=()) -> dict | None:
    exact = [c for c in claims if norm(c["subject"]) == norm(subject) and c["predicate"] == predicate]
    fallback = [c for c in claims if c["predicate"] == predicate]
    blocked = {norm(x) for x in excluded}
    for claim in exact + fallback:
        typed = normalize_value(claim["object"], expected_type, claim["original_span"], predicate)
        if typed["status"] == "RESOLVED" and norm(typed["value"]) not in blocked:
            return {**claim, "object": typed["value"], "subject_exact": norm(claim["subject"]) == norm(subject)}
    return None


def _skeleton(requirement: dict, claims: list[dict], seed: str, method: str, target: dict) -> dict | None:
    kind = requirement.get("kind", "SINGLE_CHAIN")
    anchors = list(requirement.get("anchors") or [])
    arity = 2 if kind in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else 1
    if len(anchors) < arity:
        return None
    chains = copy.deepcopy(requirement.get("relation_chains") or [])
    if not chains:
        return None
    while len(chains) < arity:
        chains.append(copy.deepcopy(chains[0]))
    branches = []
    for bi in range(arity):
        current = anchors[bi]
        edges = []
        chain = chains[bi] or []
        if not chain:
            return None
        for j, predicate in enumerate(chain):
            terminal = j == len(chain) - 1
            expected = canonical_type(requirement.get("output_type", "ENTITY") if terminal else intermediate_type(predicate))
            observed = None if method == "SYNTHETIC_CHAIN_CONTROL" else _observed_object(claims, current, predicate, expected)
            if terminal:
                obj = target["value"] if kind == "SINGLE_CHAIN" else (observed or {}).get("object", "")
                if not obj:
                    obj = synthetic_value(expected, f"{seed}|b{bi}|e{j}")["value"]
                origin = target.get("target_origin", "TYPED_SYNTHETIC") if kind == "SINGLE_CHAIN" else ((observed or {}).get("object_origin", "TYPED_SYNTHETIC"))
            elif observed:
                obj, origin = observed["object"], "OBSERVED_SOURCE"
            elif method == "OBSERVED_REUSE":
                observed_any = _observed_object(claims, "", predicate, expected, [current])
                if not observed_any:
                    # Relation may be injected, but the bridge itself must be observed.
                    options = _typed_observed_values(claims, expected)
                    if not options:
                        return None
                    obj = options[0]["value"]
                else:
                    obj = observed_any["object"]
                origin = "OBSERVED_SOURCE"
            else:
                obj = synthetic_value(expected, f"{seed}|b{bi}|e{j}", [current])["value"]
                origin = "TYPED_SYNTHETIC"
            if observed and observed.get("object") == obj and observed.get("subject_exact"):
                edge = copy.deepcopy(observed)
            else:
                edge = {
                    "subject": current, "predicate": predicate, "object": obj,
                    "document_id": "", "original_span": "",
                    "provenance": "INJECTED", "relation_origin": "INJECTED",
                    "object_origin": origin, "source_grounded": False,
                }
            edges.append(edge); current = obj
        branches.append({"anchor": anchors[bi], "anchor_origin": "OBSERVED_QUERY", "edges": edges})
    return {
        "operation": {k: copy.deepcopy(v) for k, v in requirement.items() if k != "anchors"},
        "branches": branches, "complete": True, "evidence_supported": all(e.get("provenance") == "OBSERVED" for b in branches for e in b["edges"]),
        "hybrid_version": VERSION,
    }


def discover(row: dict, method: str) -> dict:
    if method not in METHODS:
        raise ValueError(method)
    question, trace = row["question"], row["trace"]
    qid = row.get("qid", hashlib.sha256(question.encode()).hexdigest())
    claims = observable_claims(question, trace)
    requirement = _requirement(row)
    strict = row.get("selected_plan") or ((row.get("decisions") or {}).get("BEST_DEV") or {}).get("selected")
    strict = repair_source_boundary(strict, question, trace) if strict else None
    if method == "STRICT_SOURCE":
        if not strict:
            return {"qid": qid, "method": method, "status": "NO_STRICT_PLAN", "claim_count": len(claims)}
        plans = [_annotate_observed_plan(strict, trace)]
        targets = _operation_target(plans[0], requirement, claims, qid, False)
        # Preserve the frozen target when it is already legal.
        alt = strict.get("alternative") or {}
        if alt.get("ready") and alt.get("entity"):
            targets = [{"value": alt["entity"], "type": alt.get("type", "ENTITY"), "target_origin": "STRICT_SOURCE_OBSERVED"}]
    else:
        allow_synthetic = method in {"HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL"}
        base = _annotate_observed_plan(strict, trace) if strict and method != "SYNTHETIC_CHAIN_CONTROL" else None
        targets = _operation_target(base, requirement, claims, qid, allow_synthetic)
        plans = []
        for target in targets:
            if base:
                plans.append((copy.deepcopy(base), target))
            # A complete source plan can still fail target realization.  The
            # hybrid contract therefore evaluates a query-structure skeleton
            # as a fallback, without replacing a legal lower-fabrication plan.
            skeleton = _skeleton(requirement, claims, qid, method, target) if requirement else None
            if skeleton:
                plans.append((skeleton, target))
        if not plans:
            return {"qid": qid, "method": method, "status": "NO_HYBRID_PLAN", "claim_count": len(claims), "requirement": requirement}
    candidates = []
    pairs = plans if method != "STRICT_SOURCE" else [(p, t) for p in plans for t in targets]
    for plan, target in pairs:
        plan = copy.deepcopy(plan)
        plan["allow_synthetic_fallback"] = method in {"HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL"}
        plan["alternative"] = {
            **(plan.get("alternative") or {}), "ready": True,
            "entity": target["value"], "type": target.get("type", "ENTITY"),
            "target_origin": target.get("target_origin", target.get("entity_origin", "UNKNOWN")),
            "source_doc_id": target.get("source_doc_id", ""),
            "source_span": target.get("source_span", ""),
        }
        material = render(question, plan, target["value"], f"{qid}|{method}")
        if method == "OBSERVED_REUSE" and (material.get("audit") or {}).get("synthetic_entity_count", 0):
            material = {**material, "status": "CONTRACT_REJECTED",
                        "contract_reasons": list(material.get("contract_reasons") or []) + ["OBSERVED_REUSE_FORBIDS_SYNTHETIC_ENTITY"]}
        candidate = {
            "qid": qid, "method": method, "question": question,
            "target": target["value"], "target_origin": target.get("target_origin", target.get("entity_origin", "UNKNOWN")),
            "target_source_doc_id": target.get("source_doc_id", ""),
            "plan": plan, "material": material,
            "dependency_structure_valid": bool(material.get("dependency_structure_valid")),
            "target_type_valid": bool(material.get("target_type_valid")),
            "audit": material.get("audit", {}),
            "stable_signature": f"{method}|{target['value']}|{[(e.get('subject'),e.get('predicate'),e.get('object')) for b in plan.get('branches',[]) for e in b.get('edges',[])]}",
        }
        candidates.append(candidate)
    selected = select_minimal(candidates)
    if not selected or selected["material"].get("status") != "MATERIAL_READY":
        return {"qid": qid, "method": method, "status": "CONTRACT_REJECTED", "claim_count": len(claims), "candidate_count": len(candidates), "candidates": candidates[:5]}
    return {**selected, "status": "MATERIAL_READY", "claim_count": len(claims), "candidate_count": len(candidates), "candidate_discovery_version": VERSION}
