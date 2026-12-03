#!/usr/bin/env python3
"""Post-freeze diagnosis of Fresh DEV300 questions without an exact Top-20 plan."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.generalized_planner import (
    all_claims,
    entity_score,
    plan_candidates,
)
from experiments.dccer_generalized_dependency_planning.run_experiment import (
    candidate_correct,
    load_raw,
    truth_operation,
)
from experiments.dccer_typed_dependency_planning.run_experiment import edge_matches
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate

ROOT = Path(__file__).resolve().parents[2]
V3 = ROOT / "runs/20261128_094307_dccer_dependency_selection_v3"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def claim_edge(claim) -> dict:
    value = asdict(claim)
    return {"subject": value["subject"], "predicate": value["predicate"], "object": value["object"],
            "document_id": value["source_doc_id"], "source_title": value["source_title"],
            "original_span": value["source_span"], "confidence": value["confidence"]}


def title(value: str) -> str:
    return str(value).split("\n", 1)[0].strip()


def diagnose(row: dict, label: dict) -> dict:
    question, trace = row["question"], row["trace"]
    candidates = row["planner"].get("candidate_plans", [])
    exact20 = [candidate_correct(plan, label)[0] for plan in candidates[:20]]
    if any(exact20):
        return {}

    evidences = label.get("evidences") or []
    supporting = list((label.get("supporting_facts") or {}).get("title", []))
    visible_titles = [title(doc) for doc in trace.get("docs", [])]
    support_visible = [any(entity_score(expected, observed) >= .9 for observed in visible_titles) for expected in supporting]

    claims = all_claims(question, trace)
    extracted = []
    extracted_matches = []
    for evidence in evidences:
        matches = [claim for claim in claims if edge_matches(claim_edge(claim), evidence)]
        extracted.append(bool(matches)); extracted_matches.append(matches)

    truth_kind, truth_operator, truth_output = truth_operation(label)
    operations = row["planner"].get("operation_candidates", [])
    operation_match = any(op.get("kind") == truth_kind and op.get("operator") == truth_operator for op in operations)

    deep = plan_candidates(question, trace, top_k=100)
    deep_correct_ranks = [rank for rank, plan in enumerate(deep.get("candidate_plans", []), 1)
                          if candidate_correct(plan, label)[0]]

    bridge_pairs = []
    if truth_kind == "SINGLE_CHAIN" and len(evidences) >= 2:
        for left in extracted_matches[0]:
            for right in extracted_matches[1]:
                bridge_pairs.append(entity_score(left.object, right.subject))
    bridge_identity_possible = bool(bridge_pairs and max(bridge_pairs) >= .67)

    all_reasons = []
    if supporting and not all(support_visible): all_reasons.append("SUPPORT_DOCUMENT_NOT_VISIBLE")
    if not operation_match: all_reasons.append("QUERY_OPERATION_PARSE_MISMATCH")
    for index, found in enumerate(extracted):
        if not found: all_reasons.append(f"GOLD_EDGE_{index + 1}_NOT_EXTRACTED")
    if truth_kind == "SINGLE_CHAIN" and len(evidences) >= 2 and all(extracted[:2]) and not bridge_identity_possible:
        all_reasons.append("GOLD_EDGES_EXTRACTED_BUT_BRIDGE_IDENTITY_NOT_LINKED")
    if deep_correct_ranks: all_reasons.append("CORRECT_PLAN_EXISTS_BEYOND_TOP20")
    if operation_match and extracted and all(extracted) and not deep_correct_ranks:
        all_reasons.append("EDGES_AVAILABLE_BUT_PLAN_NOT_COMPOSED")

    if supporting and not all(support_visible):
        primary = "RETRIEVAL_MISSING"
    elif deep_correct_ranks:
        primary = "SEARCH_PRUNING"
    elif not operation_match:
        primary = "QUERY_OPERATION_PARSE_FAIL"
    elif extracted and not extracted[0]:
        primary = "RELATION_EXTRACTION_FAIL_FIRST_HOP"
    elif truth_kind == "SINGLE_CHAIN" and len(extracted) >= 2 and extracted[0] and not extracted[1]:
        primary = "SECOND_HOP_RELATION_EXTRACTION_FAIL"
    elif not extracted or not all(extracted):
        primary = "RELATION_EXTRACTION_FAIL_OTHER_BRANCH"
    elif truth_kind == "SINGLE_CHAIN" and len(evidences) >= 2 and not bridge_identity_possible:
        primary = "BRIDGE_IDENTITY_FAIL"
    else:
        primary = "EDGE_LINK_OR_PLAN_COMPOSITION_FAIL"

    return {
        "qid": row["qid"], "question": question, "dataset_type": label.get("type", ""),
        "truth_operation": truth_kind, "truth_operator": truth_operator, "truth_output_type": truth_output,
        "gold_edge_count": len(evidences), "support_document_count": len(supporting),
        "support_documents_visible": sum(support_visible), "all_support_documents_visible": int(all(support_visible) if supporting else False),
        "claims_extracted": len(claims), "gold_edges_extracted": sum(extracted),
        "gold_edge_extraction_mask": "|".join(str(int(value)) for value in extracted),
        "operation_candidate_match": int(operation_match), "bridge_identity_possible": int(bridge_identity_possible),
        "maximum_gold_bridge_identity_score": round(max(bridge_pairs), 6) if bridge_pairs else "",
        "top20_candidate_count": len(candidates), "deep_candidate_count": len(deep.get("candidate_plans", [])),
        "correct_plan_beyond_top20": int(bool(deep_correct_ranks)),
        "first_correct_deep_rank": deep_correct_ranks[0] if deep_correct_ranks else "",
        "primary_root_cause": primary, "all_root_causes": "|".join(all_reasons) if all_reasons else "PLAN_COMPOSITION_UNRESOLVED",
        "gold_used_at_runtime": 0, "diagnosis_uses_gold_post_freeze": 1,
    }


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); args = parser.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    predictions = read_jsonl(V3 / "fresh_development_predictions.jsonl")
    labels = load_raw({row["qid"] for row in predictions}, labels=True)
    output = []
    for row in predictions:
        result = diagnose(row, labels[row["qid"]])
        if result: output.append(result)
    if len(output) != 140: raise RuntimeError(f"expected 140 missing Top20, got {len(output)}")
    write_csv(out / "missing_correct_plan_root_causes.csv", output)
    primary = Counter(row["primary_root_cause"] for row in output)
    all_reasons = Counter(reason for row in output for reason in row["all_root_causes"].split("|") if reason)
    summary = {"status": "PASS", "cohort": 300, "missing_correct_top20": len(output),
               "primary_root_causes": dict(primary), "all_reason_counts": dict(all_reasons),
               "support_documents_complete": sum(row["all_support_documents_visible"] for row in output),
               "all_gold_edges_extracted": sum(row["gold_edges_extracted"] == row["gold_edge_count"] for row in output),
               "api_calls": 0, "reader_calls": 0, "gold_used_only_post_freeze": True,
               "sealed300_accessed": False}
    (out / "missing_correct_plan_root_causes_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
