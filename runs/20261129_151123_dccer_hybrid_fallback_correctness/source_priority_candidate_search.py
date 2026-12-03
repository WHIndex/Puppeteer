"""Source-first candidate construction with independent synthetic completion."""
from __future__ import annotations

import copy
import hashlib
from typing import Iterable

from experiments.dccer_hybrid_competing_evidence.typed_synthetic_fallback import canonical_type
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import _edge_type, norm, normalize_value

from .independent_synthetic_fallback import generate, schema_support

VERSION = "source-priority-candidate-search-v2-20261129"


def _claims(values: Iterable[dict]) -> list[dict]:
    rows = []
    for raw in values:
        value = dict(raw)
        subject, predicate, obj = (str(value.get(x, "")).strip() for x in ("subject", "predicate", "object"))
        if not subject or not predicate or not obj:
            continue
        rows.append({
            **value, "subject": subject, "predicate": predicate, "object": obj,
            "document_id": value.get("document_id", value.get("source_doc_id", "")),
            "original_span": value.get("original_span", value.get("source_span", "")),
        })
    return rows


def _observed(claims: list[dict], subject: str, predicate: str, expected_type: str,
              blocked: set[str]) -> dict | None:
    exact = [x for x in claims if norm(x["subject"]) == norm(subject) and norm(x["predicate"]) == norm(predicate)]
    for claim in exact:
        typed = normalize_value(claim["object"], canonical_type(expected_type), claim.get("original_span", ""), predicate)
        if typed["status"] == "RESOLVED" and norm(typed["value"]) not in blocked:
            return {
                **claim, "object": typed["value"], "object_type": canonical_type(expected_type),
                "provenance": "OBSERVED", "relation_origin": "OBSERVED_SOURCE",
                "object_origin": "OBSERVED_SOURCE", "source_grounded": True, "synthetic": False,
            }
    return None


def _annotate_source_plan(source_plan: dict) -> dict:
    plan = copy.deepcopy(source_plan)
    for branch in plan.get("branches", []):
        branch.setdefault("anchor_origin", "QUERY_SURFACE")
        for edge in branch.get("edges", []):
            observed = bool(edge.get("document_id") and edge.get("original_span"))
            edge.update(
                provenance="OBSERVED" if observed else "INJECTED",
                relation_origin="OBSERVED_SOURCE" if observed else "INJECTED",
                object_origin="OBSERVED_SOURCE" if observed else edge.get("object_origin", "SYNTHETIC"),
                source_grounded=observed, synthetic=not observed,
            )
    plan.update(source_plan_required=False, runtime_gold_access=False)
    return plan


def build(question: str, schema: dict, observable_claims: Iterable[dict], seed: str,
          source_plan: dict | None = None, preferred_target: str | None = None) -> dict:
    """Reuse the longest exact source prefix; synthesize every missing suffix.

    Source recovery is an optimization.  If it is absent or unusable, this
    function delegates to the source-independent constructor rather than
    returning ``NO_PLAN``.
    """
    checked = schema_support(schema)
    if not checked["supported"]:
        return {"status": "UNSUPPORTED_SCHEMA", "reasons": checked["reasons"], "runtime_gold_access": False}
    claims = _claims(observable_claims)
    # For projection questions, prefer a real, visible entity of the requested
    # type.  The new terminal relation is still explicitly INJECTED; only the
    # entity identity is reused.  This implements the first two levels of the
    # minimal-fabrication priority without pretending the competing edge was
    # source-supported.
    op = checked["operation"]
    reused_target = False
    if preferred_target is None and op["kind"] == "SINGLE_CHAIN":
        predicate = checked["relation_chains"][0][-1]
        target_type = canonical_type(op.get("output_type") or "ENTITY")
        blocked = {norm(x) for x in checked["anchors"]}
        candidates = []
        for claim in claims:
            if claim["predicate"] != predicate:
                continue
            inferred = canonical_type(_edge_type(claim, target_type))
            if target_type not in {"ENTITY", "WORK"} and inferred != target_type:
                continue
            typed = normalize_value(claim["object"], target_type, claim.get("original_span", ""), claim["predicate"])
            if typed["status"] != "RESOLVED" or norm(typed["value"]) in blocked:
                continue
            candidates.append((hashlib.sha256(f"{VERSION}|{seed}|{norm(typed['value'])}".encode()).hexdigest(),
                               typed["value"]))
        if candidates:
            preferred_target = sorted(candidates)[0][1]
            reused_target = True
    base = generate(question, schema, seed, preferred_target)
    if base.get("status") != "CANDIDATE_READY":
        return base
    if reused_target:
        base["target_origin"] = "OBSERVED_CANDIDATE_ENTITY_INJECTED_RELATION"
    plan = _annotate_source_plan(source_plan) if source_plan else copy.deepcopy(base["plan"])
    # A source plan is optional and must have the same operation arity.  An
    # incompatible plan is ignored instead of becoming a hard gate.
    if len(plan.get("branches", [])) != checked["arity"]:
        plan = copy.deepcopy(base["plan"]); source_plan = None
    reused = 0
    parallel_duration = base["plan"]["operation"].get("operator") == "ARGMAX_DURATION"
    for bi, branch in enumerate(plan["branches"]):
        fallback_branch = base["plan"]["branches"][bi]
        # Schema, not a source plan, controls the relation sequence.
        if len(branch.get("edges", [])) != len(fallback_branch["edges"]):
            branch["edges"] = copy.deepcopy(fallback_branch["edges"])
        branch["anchor"] = fallback_branch["anchor"]
        current = fallback_branch["anchor"]
        for ei, edge in enumerate(branch["edges"]):
            fallback_edge = fallback_branch["edges"][ei]
            if parallel_duration:
                # Duration counterfactuals require a jointly controlled pair;
                # partial source reuse can silently change the winner.
                branch["edges"][ei] = copy.deepcopy(fallback_edge)
                continue
            edge["subject"] = current
            terminal = ei == len(branch["edges"]) - 1
            # Terminal values implement the competing conclusion and are
            # injected.  Only the dependency prefix can be source-reused.
            if terminal:
                edge = copy.deepcopy(fallback_edge)
                edge["subject"] = current
            else:
                found = _observed(claims, current, fallback_edge["predicate"], fallback_edge["object_type"], {norm(current), norm(base["target"])})
                if found:
                    edge = found; reused += 1
                else:
                    edge = copy.deepcopy(fallback_edge); edge["subject"] = current
            branch["edges"][ei] = edge; current = edge["object"]
    plan.update(
        operation=copy.deepcopy(base["plan"]["operation"]),
        query_schema=copy.deepcopy(schema), complete=True,
        construction="SOURCE_FIRST_MINIMAL_SYNTHETIC_COMPLETION",
        source_plan_used=bool(source_plan), source_plan_required=False,
        runtime_gold_access=False, version=VERSION,
    )
    synthetic = sum(e.get("object_origin") == "SYNTHETIC" for b in plan["branches"] for e in b["edges"][:-1])
    return {
        **base, "plan": plan, "source_plan_used": bool(source_plan),
        "target_entity_reused": reused_target,
        "observed_bridge_count": reused, "synthetic_bridge_count": synthetic,
        "construction": "SOURCE_FIRST" if reused or source_plan else "INDEPENDENT_SYNTHETIC_FALLBACK",
        "version": VERSION,
    }


def search(*args, **kwargs) -> dict:
    return build(*args, **kwargs)
