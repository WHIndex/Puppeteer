#!/usr/bin/env python3
"""Conservative whole-graph admission."""
from __future__ import annotations


def decide(candidate: dict | None, second_score: float | None, constraints: list[dict], bind: dict, sources: dict, cue_count: int) -> dict:
    reasons = []
    if not candidate: reasons.append("NO_MULTI_HOP_CHAIN")
    if candidate and len(candidate["edges"]) < 2: reasons.append("CHAIN_TOO_SHORT")
    if candidate and (cue_count < len(candidate["edges"]) or candidate["cue_coverage"] < len(candidate["edges"])):
        reasons.append("RELATION_CUES_INCOMPLETE")
    if candidate and second_score is not None and candidate["score"] - second_score < .35: reasons.append("CHAIN_IDENTITY_AMBIGUOUS")
    if not bind.get("complete"): reasons.append("BIND_INCOMPLETE")
    if not sources.get("complete"): reasons.append("SOURCE_NOT_RELATION_SUPPORTED")
    if sources.get("conflicts"): reasons.append("SOURCE_CONFLICT")
    if constraints: reasons.append("CONSTRAINT_EXECUTION_UNSUPPORTED")
    return {"status": "ADMITTED" if not reasons else "ABSTAINED", "reasons": reasons,
            "requirements": {"min_hops": 2, "unique_margin": .35, "all_hops_question_grounded": True,
                             "all_sources_relation_supported": True,
                             "binding_complete": True, "constraints_must_be_executable": True}}
