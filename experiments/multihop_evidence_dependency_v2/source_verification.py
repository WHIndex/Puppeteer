#!/usr/bin/env python3
"""Relation/source verification stronger than entity co-occurrence."""
from __future__ import annotations
import collections
from .intermediate_entity_discovery import canonical_entity

SINGLE_VALUED = {"mother", "father", "place of birth", "date of birth", "place of death", "date of death", "capital"}


def verify_chain(path: list[dict], all_edges: list[dict]) -> dict:
    statuses = []; conflicts = collections.defaultdict(lambda: collections.defaultdict(set))
    for edge in all_edges:
        if edge["supporting_status"] == "RELATION_SUPPORTED" and edge["predicate"] in SINGLE_VALUED:
            conflicts[(canonical_entity(edge["subject"]), edge["predicate"])][canonical_entity(edge["object"])].add(edge["passage_id"])
    for edge in path:
        objects = conflicts[(canonical_entity(edge["subject"]), edge["predicate"])]
        # Require distinct objects supported in distinct passages.  Multiple
        # candidates produced from one sentence are extractor ambiguity, not
        # independent contradictory sources.
        independent_passages = set().union(*objects.values()) if objects else set()
        conflict = edge["predicate"] in SINGLE_VALUED and len(objects) > 1 and len(independent_passages) > 1
        if conflict: status = "SOURCE_CONFLICT"
        elif edge["supporting_status"] == "RELATION_SUPPORTED" and edge["polarity"] == "POSITIVE": status = "RELATION_SUPPORTED"
        elif edge["supporting_status"] == "LITERAL_MATCH": status = "LITERAL_MATCH"
        else: status = "UNSUPPORTED"
        statuses.append({"passage_id": edge["passage_id"], "document_id": edge["document_id"], "status": status,
                         "supported_relation": [edge["subject"], edge["predicate"], edge["object"]],
                         "evidence_span": edge["evidence_span"], "source_identity": edge["source_title"],
                         "confidence": edge["relation_confidence"]})
    return {"relations": statuses, "complete": bool(statuses) and all(x["status"] == "RELATION_SUPPORTED" for x in statuses),
            "conflicts": sum(x["status"] == "SOURCE_CONFLICT" for x in statuses)}
