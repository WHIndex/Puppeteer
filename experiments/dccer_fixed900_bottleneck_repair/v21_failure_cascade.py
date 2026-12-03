#!/usr/bin/env python3
"""Recompute the V2.1 failure cascade on the immutable fixed-900 benchmark.

Runtime checks consume only Question and the predicted IR/material.  Native
taxonomy/Gold-derived checks are copied from the already frozen evaluation and
are named ``posthoc_*`` throughout.  The mutually-exclusive first failure is
therefore reproducible without using a reference label to select or modify an
IR.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

from experiments.dccer_cross_dataset_generalization.run_offline_generalization import predicted_branches
from experiments.dccer_cross_dataset_generalization.unified_query_parser import parse_question as parse_v1
from experiments.dccer_fixed900_target_generalization.semantic_evaluator_v2 import (
    query_contract_without_gold,
    runtime_material_validity,
)
from experiments.dccer_fixed900_target_generalization.target_generator_v2 import generate
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v2 import parse_question_v2
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v21 import parse_question_v21


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261129_170350_dccer_fixed900_target_generalization"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
DEFAULT_OUTPUT = ROOT / "runs/20261129_173000_dccer_fixed900_bottleneck_repair"
EXPECTED_MANIFEST_SHA = "86f450182bf81c26b3f2d42713fab7ffbf0c4b7534f7f328822a182f34eb3fcb"
BENCHMARK = "FIXED_900_REPEATED_DEVELOPMENT_BENCHMARK"


def truth(value: Any) -> bool:
    return value is True or str(value) == "True"


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value).casefold().replace("’", "'")).strip()


def exact_span(text: str, phrase: str) -> tuple[int, int]:
    start = norm(text).find(norm(phrase)) if phrase else -1
    return (start, start + len(norm(phrase))) if start >= 0 else (-1, -1)


def anchor_audit(question: str, ir) -> list[dict[str, Any]]:
    rows = []
    for anchor in ir.anchors:
        start, end = exact_span(question, anchor.surface)
        rows.append({
            "id": anchor.id,
            "surface": anchor.surface,
            "entity_type": anchor.entity_type,
            "source": anchor.source,
            "span_start_normalized": start,
            "span_end_normalized": end,
            "exact_question_span": start >= 0,
        })
    return rows


def relation_audit(question: str, ir) -> list[dict[str, Any]]:
    rows = []
    for atom in ir.relation_atoms:
        start, end = exact_span(question, atom.lexical_trigger)
        rows.append({
            "id": atom.id,
            "subject": atom.subject,
            "predicate": atom.predicate,
            "object": atom.object,
            "direction": atom.direction,
            "lexical_trigger": atom.lexical_trigger,
            "trigger_span_start_normalized": start,
            "trigger_span_end_normalized": end,
            "trigger_exact_question_span": start >= 0,
            "resolved": atom.resolved,
        })
    return rows


def runtime_first_failure(question: str, ir, package: dict[str, Any], runtime: dict[str, Any]) -> str:
    anchors = anchor_audit(question, ir)
    ordered = (
        (ir.status.value != "COMPLETE", "IR_NOT_COMPLETE"),
        (not anchors, "ANCHOR_MISSING"),
        (bool(anchors) and not all(row["exact_question_span"] for row in anchors), "ANCHOR_BOUNDARY_OR_SPAN_ERROR"),
        (not runtime["relation_semantics_question_grounded"], "RELATION_SEMANTICS_OR_TRIGGER_ERROR"),
        (not runtime["variable_binding_internal_valid"], "VARIABLE_BINDING_ERROR"),
        (not runtime["branch_contract_internal_valid"], "BRANCH_DAG_ERROR"),
        (not runtime["answer_projection_internal_valid"], "ANSWER_PROJECTION_ERROR"),
        (not package.get("target"), "TARGET_GENERATION_ERROR"),
        (not package.get("target_surface_valid", False), "TARGET_SURFACE_ERROR"),
        (not runtime["material_self_logic_valid"], "MATERIAL_LOGIC_ERROR"),
    )
    return next((label for failed, label in ordered if failed), "NONE_RUNTIME_VALID")


def actual_first_failure(row: dict[str, str], runtime_failure: str) -> str:
    # These two labels use frozen benchmark taxonomy and are explicitly
    # post-hoc.  They never feed back into parsing or material construction.
    if not truth(row["operation_correct"]):
        return "POSTHOC_OPERATION_PARSE_ERROR"
    if not truth(row["answer_slot_correct"]):
        return "POSTHOC_ANSWER_SLOT_TYPE_ERROR"
    return runtime_failure


def version_change(v1: bool, other: bool) -> str:
    if other and not v1:
        return "IMPROVED"
    if v1 and not other:
        return "REGRESSED"
    return "UNCHANGED_VALID" if v1 else "UNCHANGED_INVALID"


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=True)
    manifest_sha = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    if manifest_sha != EXPECTED_MANIFEST_SHA:
        raise RuntimeError("frozen manifest hash mismatch")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    result_rows = list(csv.DictReader((SOURCE / "synthetic_target_results.csv").open(encoding="utf-8")))
    result = {(r["dataset"], r["qid"], r["version"]): r for r in result_rows}
    output: list[dict[str, Any]] = []

    for dataset, block in manifest["datasets"].items():
        for order, ref in enumerate(block["items"]):
            qid = str(ref["qid"]); question = str(ref["question"])
            v1_row = result[(dataset, qid, "V1")]
            v2_row = result[(dataset, qid, "V2_EXPANSIVE")]
            v21_row = result[(dataset, qid, "V2.1_CONSERVATIVE")]
            v1_ir, v2_ir, v21_ir = parse_v1(question), parse_question_v2(question), parse_question_v21(question)
            package = generate(v21_ir, "V21_FAILURE_CASCADE").to_dict()
            runtime = runtime_material_validity(question, v21_ir.to_dict(), package)
            runtime_failure = runtime_first_failure(question, v21_ir, package, runtime)
            first = actual_first_failure(v21_row, runtime_failure)
            anchors = anchor_audit(question, v21_ir)
            relations = relation_audit(question, v21_ir)
            synth_possible = bool(
                v21_ir.status.value == "COMPLETE"
                and anchors and all(row["exact_question_span"] for row in anchors)
                and runtime["runtime_query_contract_valid"]
                and package.get("target_surface_valid", False)
            )
            output.append({
                "dataset": dataset,
                "qid": qid,
                "manifest_order": order,
                "question": question,
                "native_type_posthoc": v21_row["native_type"],
                "actual_hops_posthoc": v21_row["actual_hops"],
                "v21_ir_json": json.dumps(v21_ir.to_dict(), ensure_ascii=False),
                "anchor_and_span_json": json.dumps(anchors, ensure_ascii=False),
                "operation": v21_ir.operation.value,
                "operation_correct_posthoc": v21_row["operation_correct"],
                "answer_slot_variable": v21_ir.projection.variable if v21_ir.projection else "",
                "answer_type": v21_ir.projection.answer_type if v21_ir.projection else "",
                "answer_slot_correct_posthoc": v21_row["answer_slot_correct"],
                "relation_atoms_and_trigger_spans_json": json.dumps(relations, ensure_ascii=False),
                "dependency_dag_json": json.dumps([asdict(edge) for edge in v21_ir.dependency_edges], ensure_ascii=False),
                "predicted_hop_count": v21_ir.hop_count,
                "predicted_atom_count": v21_ir.atom_count,
                "predicted_branch_count": predicted_branches(v21_ir),
                "gold_hop_match_posthoc": v21_row["gold_hop_match"],
                "gold_branch_match_posthoc": v21_row["gold_branch_match"],
                "gold_relation_match_posthoc": v21_row["gold_relation_match"],
                "target": package.get("target", ""),
                "target_type": package.get("target_type", ""),
                "material_status": package.get("status", ""),
                "material_text": package.get("material_text", ""),
                "material_failure_reasons": "|".join(runtime["material_failure_reasons"]),
                "first_runtime_failure": runtime_failure,
                "first_actual_failure": first,
                "can_independently_synthesize": synth_possible,
                "v1_material_valid_posthoc": v1_row["material_semantic_valid"],
                "v2_material_valid_posthoc": v2_row["material_semantic_valid"],
                "v21_material_valid_posthoc": v21_row["material_semantic_valid"],
                "v21_vs_v1_change_posthoc": version_change(truth(v1_row["material_semantic_valid"]), truth(v21_row["material_semantic_valid"])),
                "v2_vs_v1_change_posthoc": version_change(truth(v1_row["material_semantic_valid"]), truth(v2_row["material_semantic_valid"])),
                "v21_gold_relation_posthoc": v21_row["gold_relation"],
                "v21_gold_distinct_valid_posthoc": v21_row["gold_distinct_valid"],
                "runtime_gold_access": False,
            })

    if len(output) != 900 or len({(r["dataset"], r["qid"]) for r in output}) != 900:
        raise RuntimeError("fixed-900 coverage invariant failed")
    write_csv(args.output / "v21_failure_cascade.csv", output)

    summary: dict[str, Any] = {
        "status": "PASS",
        "benchmark": BENCHMARK,
        "manifest_sha256": manifest_sha,
        "rows": len(output),
        "datasets": {},
        "theoretical_recovery_definition": "mutually exclusive first_actual_failure count; not an achieved repair",
        "prediction_runtime_gold_access": False,
        "api_calls": 0,
        "gpu_calls": 0,
        "reader_calls": 0,
    }
    for dataset in manifest["datasets"]:
        group = [r for r in output if r["dataset"] == dataset]
        first_counts = Counter(r["first_actual_failure"] for r in group)
        runtime_counts = Counter(r["first_runtime_failure"] for r in group)
        summary["datasets"][dataset] = {
            "n": len(group),
            "first_actual_failure_counts": dict(first_counts),
            "first_runtime_failure_counts": dict(runtime_counts),
            "theoretical_unique_recoverable_by_first_module": {
                key: value for key, value in first_counts.items() if key != "NONE_RUNTIME_VALID"
            },
            "runtime_valid": first_counts.get("NONE_RUNTIME_VALID", 0),
            "can_independently_synthesize": sum(r["can_independently_synthesize"] for r in group),
            "v21_posthoc_material_valid": sum(truth(r["v21_material_valid_posthoc"]) for r in group),
        }
    (args.output / "v21_failure_cascade_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
