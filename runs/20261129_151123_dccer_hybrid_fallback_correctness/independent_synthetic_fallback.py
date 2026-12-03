"""Gold-blind, source-independent construction of typed query plans.

The only prerequisite is a parsed query schema.  A recovered source plan or
observed bridge can improve a candidate later, but neither is consulted here.
All created entities and relations carry explicit synthetic/injected metadata.
"""
from __future__ import annotations

import copy
import hashlib
from typing import Any

from experiments.dccer_hybrid_competing_evidence.typed_synthetic_fallback import (
    canonical_type,
    intermediate_type,
    synthetic_value,
)
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm

VERSION = "independent-synthetic-fallback-v2-20261129"
SUPPORTED = {"SINGLE_CHAIN", "BOOLEAN_EQUAL", "ENTITY_SELECTION"}


def _operation(schema: dict) -> dict:
    raw = schema.get("operation")
    if isinstance(raw, dict):
        op = copy.deepcopy(raw)
    else:
        op = {
            "kind": raw or schema.get("operation_kind") or schema.get("kind") or "",
            "operator": schema.get("operator", "PROJECT"),
            "output_type": schema.get("output_type") or schema.get("expected_answer_type") or "ENTITY",
        }
    op["kind"] = str(op.get("kind") or "").upper()
    op["operator"] = str(op.get("operator") or ("EQUAL" if op["kind"] == "BOOLEAN_EQUAL" else "PROJECT")).upper()
    op["output_type"] = canonical_type(op.get("output_type") or "ENTITY")
    return op


def _anchors(schema: dict) -> list[str]:
    raw = schema.get("anchors") or schema.get("query_anchors") or []
    values = []
    for item in raw:
        value = item.get("surface", item.get("text", "")) if isinstance(item, dict) else item
        value = str(value or "").strip()
        if value and norm(value) not in {norm(x) for x in values}:
            values.append(value)
    return values


def _chains(schema: dict) -> list[list[str]]:
    operation = schema.get("operation") if isinstance(schema.get("operation"), dict) else {}
    raw = schema.get("relation_chains") or schema.get("predicate_chains") or operation.get("relation_chains") or []
    if not raw and schema.get("relations"):
        raw = [schema["relations"]]
    chains = []
    for chain in raw:
        if isinstance(chain, str):
            chain = [chain]
        clean = [str(x.get("predicate", "") if isinstance(x, dict) else x).strip() for x in chain]
        clean = [x for x in clean if x]
        if clean:
            chains.append(clean)
    return chains


def schema_support(schema: dict) -> dict:
    op, anchors, chains = _operation(schema), _anchors(schema), _chains(schema)
    reasons = []
    if str(schema.get("status", "SUPPORTED")).upper() != "SUPPORTED" or op.get("supported") is False:
        reasons.append("QUERY_SCHEMA_MARKED_UNSUPPORTED")
    if op["kind"] not in SUPPORTED:
        reasons.append("UNSUPPORTED_OPERATION")
    arity = 2 if op["kind"] in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else 1
    if len(anchors) < arity:
        reasons.append("INSUFFICIENT_QUERY_ANCHORS")
    if not chains:
        reasons.append("RELATION_CHAIN_NOT_PARSED")
    if any(not chain or len(chain) > 4 for chain in chains):
        reasons.append("CHAIN_LENGTH_OUTSIDE_1_TO_4")
    if op["kind"] == "ENTITY_SELECTION" and op["operator"] not in {
        "ARGMIN", "ARGMAX", "ARGMIN_COUNT", "ARGMAX_COUNT", "ARGMAX_DURATION",
    }:
        reasons.append("UNSUPPORTED_SELECTION_OPERATOR")
    return {
        "supported": not reasons, "reasons": reasons, "operation": op,
        "anchors": anchors, "relation_chains": chains, "arity": arity,
        "runtime_gold_access": False,
    }


def _edge(subject: str, predicate: str, obj: str, object_type: str) -> dict:
    return {
        "subject": subject, "predicate": predicate, "object": obj,
        "object_type": canonical_type(object_type),
        "document_id": "", "original_span": "", "source_title": "",
        "provenance": "INJECTED", "relation_origin": "INJECTED",
        "object_origin": "SYNTHETIC", "source_grounded": False,
        "synthetic": True, "factory_version": VERSION,
    }


def _typed_terminal_values(kind: str, target: str, anchors: list[str], operator: str, seed: str,
                           comparison_type: str) -> list[str]:
    if kind == "BOOLEAN_EQUAL":
        left = synthetic_value(comparison_type, seed + "|boolean-left")["value"]
        if norm(target) == "yes":
            return [left, left]
        right = synthetic_value(comparison_type, seed + "|boolean-right", [left])["value"]
        return [left, right]
    if kind == "ENTITY_SELECTION":
        wanted = next(i for i, value in enumerate(anchors[:2]) if norm(value) == norm(target))
        if comparison_type == "NUMBER":
            low, high = "1", "99"
        else:
            low, high = "1 January 1800", "1 January 2000"
        if operator in {"ARGMIN", "ARGMIN_COUNT"}:
            return [low if i == wanted else high for i in range(2)]
        return [high if i == wanted else low for i in range(2)]
    return [target]


def generate(question: str, schema: dict, seed: str, preferred_target: str | None = None) -> dict:
    """Create a complete candidate without reading sources, Gold, or Reader output."""
    checked = schema_support(schema)
    if not checked["supported"]:
        return {"status": "UNSUPPORTED_SCHEMA", "reasons": checked["reasons"], "runtime_gold_access": False}
    op, anchors, chains, arity = checked["operation"], checked["anchors"], checked["relation_chains"], checked["arity"]
    while len(chains) < arity:
        chains.append(copy.deepcopy(chains[0]))
    kind, operator = op["kind"], op["operator"]
    if kind == "BOOLEAN_EQUAL":
        target = preferred_target if norm(preferred_target or "") in {"yes", "no"} else synthetic_value("BOOLEAN", seed + "|target")["value"]
        target_type = "BOOLEAN"
    elif kind == "ENTITY_SELECTION":
        choices = anchors[:2]
        target = next((x for x in choices if norm(x) == norm(preferred_target or "")), None)
        target = target or sorted(choices, key=lambda x: hashlib.sha256(f"{VERSION}|{seed}|{x}".encode()).hexdigest())[0]
        target_type = op["output_type"]
    else:
        target_type = op["output_type"]
        target = preferred_target or synthetic_value(target_type, seed + "|target", anchors)["value"]

    terminal_relation_type = intermediate_type(chains[0][-1]) if chains and chains[0] else "ENTITY"
    comparison_type = canonical_type(schema.get("comparison_type") or op.get("comparison_type") or (
        "NUMBER" if "COUNT" in operator else terminal_relation_type if kind in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else target_type
    ))
    terminals = _typed_terminal_values(kind, target, anchors, operator, seed, comparison_type)
    branches, used_synthetic_objects = [], list(anchors) + [target]
    parallel_duration = kind == "ENTITY_SELECTION" and operator == "ARGMAX_DURATION"
    wanted = next((i for i, value in enumerate(anchors[:2]) if norm(value) == norm(target)), 0)
    for bi in range(arity):
        current, edges = anchors[bi], []
        chain = chains[bi]
        for ei, predicate in enumerate(chain):
            if parallel_duration:
                if predicate == "date_of_birth":
                    obj = "1 January 1800" if bi == wanted else "1 January 1900"
                elif predicate == "date_of_death":
                    obj = "1 January 2000"
                else:
                    return {"status": "UNSUPPORTED_SCHEMA", "reasons": ["DURATION_REQUIRES_BIRTH_AND_DEATH"],
                            "runtime_gold_access": False}
                edges.append(_edge(anchors[bi], predicate, obj, "DATE"))
                continue
            terminal = ei == len(chain) - 1
            if terminal:
                obj = terminals[bi]
                obj_type = comparison_type if kind in {"BOOLEAN_EQUAL", "ENTITY_SELECTION"} else target_type
            else:
                obj_type = canonical_type((schema.get("bridge_types") or [])[ei] if ei < len(schema.get("bridge_types") or []) else intermediate_type(predicate))
                obj = synthetic_value(
                    obj_type, f"{seed}|branch={bi}|hop={ei}",
                    used_synthetic_objects + [current, target],
                )["value"]
                used_synthetic_objects.append(obj)
            edges.append(_edge(current, predicate, obj, obj_type)); current = obj
        branches.append({
            "anchor": anchors[bi], "anchor_origin": "QUERY_SURFACE",
            "anchor_source": "QUESTION", "edges": edges,
        })
    plan = {
        "operation": op, "branches": branches, "complete": True,
        "query_schema": copy.deepcopy(schema), "construction": "INDEPENDENT_SYNTHETIC_FALLBACK",
        "source_plan_required": False, "observed_bridge_required": False,
        "runtime_gold_access": False, "version": VERSION,
    }
    return {
        "status": "CANDIDATE_READY", "question": question, "target": target,
        "target_type": target_type, "target_origin": "SYNTHETIC",
        "plan": plan, "source_plan_used": False, "observed_bridge_count": 0,
        "synthetic_bridge_count": sum(max(0, len(b["edges"]) - 1) for b in branches),
        "runtime_gold_access": False, "version": VERSION,
    }


def generate_without_source_recovery(question: str, schema: dict, seed: str) -> dict:
    """Named regression entry point proving that source recovery is optional."""
    return generate(question, schema, seed)
