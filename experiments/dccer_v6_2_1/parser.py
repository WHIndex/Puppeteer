from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from experiments.dccer_cross_dataset_generalization.unified_query_ir import QueryStatus, UnifiedQueryIR
from experiments.dccer_v6_2.parser import parse_v62

from .ir import (
    IR_VERSION, clean_comparison_anchor, expected_anchor_surfaces,
    question_ir_issues,
)

VERSION = "dccer-v6.2.1-semantic-aware-candidate-selector-v1-20261130"


def _repair_anchor_boundaries(ir: UnifiedQueryIR) -> UnifiedQueryIR:
    expected = expected_anchor_surfaces(ir)
    anchors = list(ir.anchors)
    if expected and len(expected) == len(anchors):
        anchors = [
            replace(anchor, surface=surface, source="QUESTION_EXACT_SPAN_V621", confidence=.995)
            for anchor, surface in zip(anchors, expected)
        ]
    elif len(anchors) == 2:
        anchors = [replace(anchor, surface=clean_comparison_anchor(anchor.surface), source="QUESTION_BOUNDARY_V621")
                   for anchor in anchors]
    return replace(ir, anchors=tuple(anchors), ir_version=IR_VERSION,
                   parser_trace=(*ir.parser_trace, f"parser={VERSION}", "anchor_boundary_repair=true"))


def parse_v621(question: str, legacy_question_only_ir: Mapping[str, Any] | None = None) -> tuple[UnifiedQueryIR, dict[str, Any]]:
    base, old_trace = parse_v62(question, legacy_question_only_ir)
    candidates = [("V62_UNCHANGED", replace(base, ir_version=IR_VERSION)),
                  ("V621_BOUNDARY_REPAIRED", _repair_anchor_boundaries(base))]
    scored = []
    for origin, candidate in candidates:
        issues = question_ir_issues(candidate)
        score = (int(not issues), -len(issues), int(origin.startswith("V621")), candidate.confidence)
        scored.append((origin, candidate, score, issues))
    origin, selected, score, issues = max(scored, key=lambda item: item[2])
    if issues and selected.status == QueryStatus.COMPLETE:
        selected = replace(selected, status=QueryStatus.PARTIAL,
                           unsupported_reasons=tuple(dict.fromkeys((*selected.unsupported_reasons, *issues))))
    return selected, {
        "selector_version": VERSION, "selected_origin": origin,
        "selected_score": score, "selected_question_semantic_issues": issues,
        "semantic_status": "PASS" if not issues else "UNCERTAIN_OR_UNSUPPORTED",
        "candidates": [{"origin": o, "hash": c.canonical_hash(), "score": s,
                        "question_semantic_issues": i} for o, c, s, i in scored],
        "v62_trace": old_trace, "selection_inputs": ["question"] + (["question_only_ir"] if legacy_question_only_ir else []),
        "forbidden_inputs_used": [], "runtime_gold_access": False,
    }
