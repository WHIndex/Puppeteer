#!/usr/bin/env python3
"""Search 2-4 hop chains and validate entity-variable propagation."""
from __future__ import annotations
from .intermediate_entity_discovery import canonical_entity, same_entity
from .relation_grounding import cue_similarity


def path_score(path: list[dict], cues: list[str], anchor_confidence: float) -> tuple[float, int]:
    used = set(); cue_score = 0.0
    for edge in path:
        choices = [(cue_similarity(edge, cue), i) for i, cue in enumerate(cues) if i not in used]
        if choices:
            score, i = max(choices)
            if score > .2: used.add(i); cue_score += score
    support = sum(1.0 if x["supporting_status"] == "RELATION_SUPPORTED" else .05 for x in path)
    return anchor_confidence + support + cue_score - .1 * max(0, len(path)-2), len(used)


def search_chains(anchors: list[dict], edges: list[dict], cues: list[str], max_hops: int = 4) -> list[dict]:
    adjacency = {}
    for edge in edges: adjacency.setdefault(canonical_entity(edge["subject"]), []).append(edge)
    paths = []
    for anchor in anchors:
        def walk(entity, path, seen):
            if 2 <= len(path) <= max_hops:
                score, covered = path_score(path, cues, anchor["confidence"])
                paths.append({"anchor": anchor, "edges": list(path), "score": score, "cue_coverage": covered})
            if len(path) == max_hops: return
            for edge in adjacency.get(canonical_entity(entity), []):
                obj = canonical_entity(edge["object"])
                if not obj or obj in seen: continue
                walk(edge["object"], path+[edge], seen|{obj})
        walk(anchor["entity"], [], {canonical_entity(anchor["entity"])})
    paths.sort(key=lambda x: (-x["score"], -x["cue_coverage"], len(x["edges"]),
                              "|".join(e["object"] for e in x["edges"])))
    return paths


def validate_bindings(path: list[dict]) -> dict:
    bindings = []; valid = True
    for i in range(len(path)-1):
        left, right = path[i]["object"], path[i+1]["subject"]
        same = same_entity(left, right); valid &= same
        bindings.append({"operator": "Bind", "variable": f"?intermediate{i+1}", "producer_step": i+1,
                         "consumer_step": i+2, "producer_object": left, "consumer_subject": right,
                         "status": "BOUND" if same else "AMBIGUOUS",
                         "identity_status": "EXACT_OR_CONSERVATIVE_ALIAS" if same else "IDENTITY_CONFLICT",
                         "source_consistency": path[i]["document_id"] != path[i+1]["document_id"] or same})
    return {"complete": valid and bool(bindings), "bindings": bindings}
