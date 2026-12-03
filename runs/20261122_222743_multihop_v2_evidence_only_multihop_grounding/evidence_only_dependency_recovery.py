#!/usr/bin/env python3
"""End-to-end Evidence-only multi-hop dependency recovery."""
from __future__ import annotations
import hashlib, json, time
from .admission import decide
from .constraint_interpretation import interpret
from .cross_hop_binding import search_chains, validate_bindings
from .evidence_only import forbidden_paths
from .intermediate_entity_discovery import build_visible_graph
from .relation_grounding import relation_cues
from .source_verification import verify_chain

VERSION = "evidence-only-multihop-v2.2-frozen-dev60"


def recover(record: dict, max_hops: int = 4) -> tuple[dict, dict]:
    started = time.perf_counter(); leaks = forbidden_paths(record)
    if leaks: raise ValueError("forbidden input: " + ",".join(leaks))
    allowed = {"qid", "dataset", "question", "documents"}
    if set(record) - allowed: raise ValueError("unexpected input keys")
    if set(record) != allowed: raise ValueError("missing Evidence-only input keys")
    if not isinstance(record["documents"], list): raise TypeError("documents must be a list")
    allowed_doc = {"source_identifier", "document_id", "title", "text"}
    for i, doc in enumerate(record["documents"]):
        if not isinstance(doc, dict) or set(doc) - allowed_doc or not {"title", "text"} <= set(doc):
            raise ValueError(f"invalid Evidence-only document schema at {i}")
        if not isinstance(doc["title"], str) or not isinstance(doc["text"], str):
            raise TypeError(f"non-string document content at {i}")
    frozen = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    input_hash = hashlib.sha256(frozen.encode()).hexdigest()
    constraints = interpret(record["question"]); cues = relation_cues(record["question"])
    visible = build_visible_graph(record["question"], record["documents"])
    paths = search_chains(visible["anchors"], visible["edges"], cues, max_hops=max_hops)
    best = paths[0] if paths else None; path = best["edges"] if best else []
    bind = validate_bindings(path) if path else {"complete": False, "bindings": []}
    sources = verify_chain(path, visible["edges"]) if path else {"complete": False, "relations": [], "conflicts": 0}
    admission = decide(best, paths[1]["score"] if len(paths)>1 else None, constraints, bind, sources, len(cues))
    nodes = []; edges = []
    for i, relation in enumerate(path, 1):
        sid = f"source{i}"
        nodes.append({"id": f"relation{i}", "operator": "Relation", "subject": {"kind": "entity", "value": relation["subject"]},
                      "predicate": relation["predicate"], "object": {"kind": "entity", "value": relation["object"]},
                      "direction": relation["direction"], "polarity": relation["polarity"], "source_id": sid,
                      "confidence": relation["relation_confidence"]})
        source = sources["relations"][i-1]
        nodes.append({"id": sid, "operator": "Source", "permission": "EVIDENCE_ONLY", "status": source["status"],
                      "document_id": source["document_id"], "passage_id": source["passage_id"], "source_identity": source["source_identity"],
                      "supported_relation": source["supported_relation"], "confidence": source["confidence"],
                      "span": {"text": source["evidence_span"]}})
    for i, constraint in enumerate(constraints, 1):
        nodes.append({"id": f"constraint{i}", **constraint, "inputs": [], "output": "?answer"})
    for i, binding in enumerate(bind["bindings"], 1): edges.append({"id": f"bind{i}", **binding})
    graph = {"schema_version": "evidence-dependency-graph-v2.0", "algorithm_version": VERSION,
             "dataset": record["dataset"], "qid": record["qid"], "question": record["question"], "permission": "EVIDENCE_ONLY",
             "hop_count": len(path), "nodes": nodes, "edges": edges, "input_hash": input_hash,
             "anchors": visible["anchors"], "relation_cues": cues, "constraints": constraints,
             "candidate_paths": len(paths), "selected_score": best["score"] if best else None,
             "selected_cue_coverage": best["cue_coverage"] if best else 0, "binding": bind, "source_verification": sources,
             "admission": admission}
    status = {"qid": record["qid"], "dataset": record["dataset"], "input_hash": input_hash, "algorithm_version": VERSION,
              "anchors": len(visible["anchors"]), "visible_edges": len(visible["edges"]), "relation_cues": len(cues),
              "candidate_paths": len(paths), "selected_hops": len(path), "intermediate_entities": [x["object"] for x in path[:-1]],
              "binding_complete": bind["complete"], "source_complete": sources["complete"], "constraints": len(constraints),
              "admission": admission["status"], "failure_reasons": "|".join(admission["reasons"]),
              "elapsed_ms": round((time.perf_counter()-started)*1000, 3)}
    return graph, status
