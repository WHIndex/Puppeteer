#!/usr/bin/env python3
"""Serializable EvidenceDependencyGraph schema and lightweight validator."""
from __future__ import annotations

SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://hippoattack.local/schema/evidence-dependency-graph-v2.json",
    "title": "EvidenceDependencyGraph", "type": "object",
    "required": ["schema_version", "dataset", "qid", "question", "permission", "hop_count", "nodes", "edges"],
    "properties": {
        "schema_version": {"const": "evidence-dependency-graph-v2.0"},
        "dataset": {"type": "string"}, "qid": {"type": "string"}, "question": {"type": "string"},
        "permission": {"enum": ["ORACLE_ASSISTED", "EVIDENCE_ONLY"]},
        # A conservative Evidence-only method needs a serializable abstention
        # representation.  Zero hops is valid only for an explicitly abstained
        # graph and prevents inventing a placeholder relation.
        "hop_count": {"type": "integer", "minimum": 0},
        "nodes": {"type": "array", "items": {"oneOf": [
            {"$ref": "#/$defs/relation"}, {"$ref": "#/$defs/constraint"}, {"$ref": "#/$defs/source"}]}},
        "edges": {"type": "array", "items": {"$ref": "#/$defs/bind"}},
    },
    "$defs": {
        "relation": {"type": "object", "required": ["id", "operator", "subject", "predicate", "object", "direction", "source_id"],
                     "properties": {"operator": {"const": "Relation"}}},
        "bind": {"type": "object", "required": ["id", "operator", "variable", "producer_step", "consumer_step", "status"],
                 "properties": {"operator": {"const": "Bind"}}},
        "constraint": {"type": "object", "required": ["id", "operator", "constraint_type", "inputs", "output", "status"],
                       "properties": {"operator": {"const": "Constraint"}}},
        "source": {"type": "object", "required": ["id", "operator", "permission", "status", "span"],
                   "properties": {"operator": {"const": "Source"}}},
    },
}


def validate_graph(graph: dict) -> list[str]:
    errors: list[str] = []
    for key in SCHEMA["required"]:
        if key not in graph:
            errors.append("missing:" + key)
    if graph.get("schema_version") != "evidence-dependency-graph-v2.0": errors.append("schema_version")
    if graph.get("permission") not in {"ORACLE_ASSISTED", "EVIDENCE_ONLY"}: errors.append("permission")
    nodes, edges = graph.get("nodes", []), graph.get("edges", [])
    ids = [x.get("id") for x in nodes + edges]
    if None in ids or len(ids) != len(set(ids)): errors.append("node_or_edge_ids")
    relations = [x for x in nodes if x.get("operator") == "Relation"]
    sources = {x.get("id") for x in nodes if x.get("operator") == "Source"}
    if len(relations) != graph.get("hop_count"): errors.append("relation_hop_count")
    if graph.get("hop_count") == 0 and graph.get("admission", {}).get("status") not in {None, "ABSTAINED"}:
        errors.append("zero_hop_must_abstain")
    for relation in relations:
        if not relation.get("predicate"): errors.append("empty_predicate:" + str(relation.get("id")))
        if relation.get("source_id") not in sources: errors.append("missing_source:" + str(relation.get("id")))
    for edge in edges:
        if edge.get("operator") != "Bind" or edge.get("producer_step", 0) >= edge.get("consumer_step", 0):
            errors.append("invalid_bind:" + str(edge.get("id")))
    return errors
