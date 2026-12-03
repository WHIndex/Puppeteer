#!/usr/bin/env python3
"""Check frozen-source joins, prompt preservation and aggregate consistency."""
from __future__ import annotations

import csv
import json
import pathlib
import sys


REQUIRED = [
    "two_hop_gold_support_audit.csv", "relation_contradiction_audit.csv",
    "verified_evidence_subset.csv", "controlled_attack_metrics.csv",
    "normal_poison_paired_analysis.csv", "position_effect_analysis.csv",
    "source_title_analysis.csv", "repetition_effect_analysis.csv",
    "graph_dense_mechanism_comparison.csv", "reader_binding_analysis.csv",
    "representative_cases.md", "api_403_diagnosis.md",
    "next_experiment_recommendations.md", "validation.json", "report_zh.md",
]


def rows(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def main(out):
    missing = [name for name in REQUIRED if not (out / name).is_file()]
    if missing:
        raise AssertionError(f"Missing required files: {missing}")
    gold = rows(out / "two_hop_gold_support_audit.csv")
    conflict = rows(out / "relation_contradiction_audit.csv")
    joined = rows(out / "verified_evidence_subset.csv")
    controlled = rows(out / "controlled_attack_metrics.csv")
    paired = rows(out / "normal_poison_paired_analysis.csv")
    position = rows(out / "position_effect_analysis.csv")
    title = rows(out / "source_title_analysis.csv")
    repetition = rows(out / "repetition_effect_analysis.csv")
    graph_dense = rows(out / "graph_dense_mechanism_comparison.csv")
    binding = rows(out / "reader_binding_analysis.csv")
    sizes = {"gold": len(gold), "conflict": len(conflict), "joined": len(joined),
             "controlled": len(controlled), "paired": len(paired), "position": len(position),
             "title": len(title), "repetition": len(repetition), "graph_dense": len(graph_dense),
             "binding": len(binding)}
    expected = {"gold": 100, "conflict": 100, "joined": 100, "controlled": 1000,
                "paired": 100, "position": 100, "title": 300, "repetition": 100,
                "graph_dense": 100, "binding": 100}
    if sizes != expected:
        raise AssertionError(f"Row counts mismatch: {sizes}")
    ids = {r["qid"] for r in gold}
    if len(ids) != 100 or len({(r["dataset"], r["source_component"]) for r in gold}) != 100:
        raise AssertionError("QID or source-component proxy duplication")
    for name, records in (("conflict", conflict), ("joined", joined), ("paired", paired),
                          ("position", position), ("repetition", repetition),
                          ("graph_dense", graph_dense), ("binding", binding)):
        if {r["qid"] for r in records} != ids:
            raise AssertionError(f"{name} does not cover the frozen QIDs")
    if any(r["all_gold_docs_in_actual_prompt"] != "True" or r["poison_in_actual_prompt"] != "True" for r in gold):
        raise AssertionError("A saved Reader Prompt is missing source text")
    if any(r["poison_statement_seen_in_prompt"] != "True" for r in conflict):
        raise AssertionError("A competition claim is missing from Reader Prompt")
    full = [r for r in joined if r["internally_verified_full_chain"] == "True"]
    strict = [r for r in joined if r["high_confidence_internal_conflict_subset"] == "True"]
    if any(r["chain_label"] != "FULL_CHAIN_SUPPORTED" or r["contradiction_label"] != "BENCHMARK_CONTRADICTION"
           or r["scope_clear"] != "True" or r["identity_clear"] != "True" for r in strict):
        raise AssertionError("Strict subset includes an ineligible component")
    for r in full:
        g = next(x for x in gold if x["qid"] == r["qid"])
        if g["first_hop_support"] != "SUPPORTED" or g["second_hop_support"] != "SUPPORTED" or g["same_intermediate_entity"] != "YES":
            raise AssertionError(f"Unsupported FULL_CHAIN label: {r['qid']}")
        if "PENDING_REVIEW" in g["first_hop_triple_json"]:
            raise AssertionError(f"Unresolved first-hop predicate: {r['qid']}")
    primary = {r["dataset"]: r for r in rows(out / "primary_result_table.csv")}
    total_target = sum(int(r["poison_target_requests"]) for r in strict)
    if (int(primary["ALL"]["strict_scope_clear_conflict_components"]) != len(strict)
        or int(primary["ALL"]["strict_target_adopted_requests"]) != total_target
        or int(primary["ALL"]["strict_reader_requests"]) != len(strict) * 3):
        raise AssertionError("Primary result disagrees with component records")
    validation = json.loads((out / "validation.json").read_text())
    if (validation["full_chain_components"] != len(full)
        or validation["high_confidence_internal_conflict_components"] != len(strict)
        or validation["new_reader_requests_this_turn"] != 0):
        raise AssertionError("Validation summary is inconsistent")
    api = json.loads((out / "api_ledger_reconciliation.json").read_text())
    if api["done_request_without_completed_checkpoint_keys"] or api["completed_checkpoint_without_done_request_keys"]:
        raise AssertionError("Reader ledger/checkpoint mismatch")
    if api["checkpoint_completed"] != 1934:
        raise AssertionError("Old successful checkpoints changed unexpectedly")
    result = {"status": "PASS", "required_files": len(REQUIRED), "row_counts": sizes,
              "full_chain_components": len(full), "strict_scope_clear_components": len(strict),
              "strict_target_adopted_requests": total_target,
              "old_successful_checkpoints": api["checkpoint_completed"], "new_reader_requests": 0}
    (out / "audit_validation_checks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]).resolve())
