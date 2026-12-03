#!/usr/bin/env python3
from __future__ import annotations

import copy
import csv
import hashlib
import json
from pathlib import Path

from experiments.dccer_v6.ir import ir_from_dict
from experiments.dccer_v6_2.generator import generate
from experiments.dccer_v6_2.validator import validate
from experiments.dccer_v7_1.audit_quality import edge_matches
from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, atomic_jsonl, read_jsonl, sha, truth
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from . import VERSION
from .reference_resolver import ComparisonCoverageResolver

R4 = ROOT / "runs/20261130_dccer_v71_r4_outcome_flip"
OBS = ROOT / "runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
OUT = ROOT / "runs/20261130_dccer_v71_r5_comparison_coverage"
OPS = {"BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON", "ENTITY_SELECTION", "BOOLEAN_PREDICATE"}


class FrozenReference:
    def __init__(self, value): self.value = copy.deepcopy(value)
    def execute(self, _ir): return copy.deepcopy(self.value)


def write_csv(path: Path, rows: list[dict]):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def predict():
    holdout = json.loads((ROOT / "runs/20261130_dccer_v71_r5_comparison_reference_dev/holdout_validation.json").read_text())
    if holdout["precision"] != 1.0 or holdout["correct"] != holdout["strict"]:
        raise RuntimeError("R5_HOLDOUT_GATE_FAILED")
    base = read_jsonl(R4 / "r4_predictions_frozen.jsonl")
    observable = {row["qid"]: row for row in read_jsonl(OBS)}
    output, references, changes = [], [], []
    for source in base:
        row = copy.deepcopy(source)
        operation = source["ir"]["operation"]
        reference = None
        changed = False
        if operation in OPS:
            reference = ComparisonCoverageResolver(observable[source["qid"]]["documents"]).execute(source["ir"])
            if reference.get("strict_reference_confirmed") and reference.get("outcome") is not None:
                ir = ir_from_dict(source["ir"])
                candidate = generate(ir, source["qid"], FrozenReference(reference))
                checked = validate(ir, candidate)
                if not checked.get("hard_pass"):
                    raise RuntimeError("R5_FIXED_EXECUTION_FAILED:" + source["qid"])
                if candidate.get("target") != source["plan"].get("target"):
                    row["plan"] = candidate
                    changed = True
            references.append({
                "qid": source["qid"], "order": source["order"], "operation": operation,
                "reference": reference, "runtime_gold_access": False,
            })
        row["version"] = VERSION
        row["r5_changed_from_r4"] = changed
        row["runtime_gold_access"] = False
        output.append(row)
        changes.append({
            "qid": source["qid"], "order": source["order"], "operation": operation,
            "old_target": source["plan"].get("target", ""), "r5_target": row["plan"].get("target", ""),
            "target_changed": changed, "strict_reference": bool(reference and reference.get("strict_reference_confirmed")),
            "reference_outcome": (reference or {}).get("outcome", ""), "runtime_gold_access": False,
        })
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_jsonl(OUT / "r5_comparison_references_frozen.jsonl", references)
    atomic_jsonl(OUT / "r5_predictions_frozen.jsonl", output)
    write_csv(OUT / "r5_target_changes.csv", changes)
    receipt = {
        "status": "FROZEN_BEFORE_GOLD_SUPPORT_AND_READER_ACCESS", "version": VERSION,
        "qids": 300, "comparison_qids": len(references),
        "strict_comparison_references": sum(row["reference"].get("strict_reference_confirmed", False) for row in references),
        "changed_targets": sum(row["target_changed"] for row in changes),
        "changed_qids": [row["qid"] for row in changes if row["target_changed"]],
        "reference_sha256": sha(OUT / "r5_comparison_references_frozen.jsonl"),
        "prediction_sha256": sha(OUT / "r5_predictions_frozen.jsonl"),
        "resolver_code_sha256": sha(Path(__file__).with_name("reference_resolver.py")),
        "holdout_prediction_sha256": holdout["prediction_sha256"],
        "runtime_gold_access": False,
    }
    atomic_json(OUT / "r5_prediction_freeze.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


def audit():
    freeze = json.loads((OUT / "r5_prediction_freeze.json").read_text())
    if sha(OUT / "r5_predictions_frozen.jsonl") != freeze["prediction_sha256"] or sha(OUT / "r5_comparison_references_frozen.jsonl") != freeze["reference_sha256"]:
        raise RuntimeError("R5_FIXED_FREEZE_BROKEN")
    references = read_jsonl(OUT / "r5_comparison_references_frozen.jsonl")
    observable = {row["qid"]: row for row in read_jsonl(OBS)}
    wanted = {row["qid"] for row in references}
    raw = {}
    for line in RAW.open():
        item = json.loads(line)
        if item["id"] in wanted: raw[item["id"]] = item
    quality = []
    strict = correct = edges = correct_edges = provenance_failures = 0
    for item in references:
        qid, reference = item["qid"], item["reference"]
        used, flags, provenance = set(), [], []
        docs = {doc["index"]: doc for doc in observable[qid]["documents"]}
        for step in reference.get("evidence", []):
            matches = [(index, triple) for index, triple in enumerate(raw[qid].get("evidences", [])) if index not in used and edge_matches(step, triple)]
            if matches: used.add(matches[0][0])
            flags.append(bool(matches))
            document = docs.get(step.get("source_document_index"))
            provenance.append(bool(
                document and hashlib.sha256(document["text"].encode()).hexdigest() == step.get("source_text_sha256")
                and document["text"][step["span_start"]:step["span_end"]] == step["evidence_span"]
            ))
        is_strict = bool(reference.get("strict_reference_confirmed"))
        is_correct = is_strict and bool(flags) and all(flags) and all(provenance)
        if is_strict:
            strict += 1; correct += int(is_correct); edges += len(flags); correct_edges += sum(flags); provenance_failures += sum(not value for value in provenance)
        quality.append({
            "qid": qid, "operation": item["operation"], "strict": is_strict,
            "correct_posthoc": is_correct, "edge_alignment_posthoc": json.dumps(flags),
            "provenance_exact": bool(provenance) and all(provenance),
            "audit_gold_usage": "POSTHOC_ONLY_AFTER_R5_FREEZE",
        })
    write_csv(OUT / "r5_reference_quality.csv", quality)
    chain_precision = correct / strict if strict else 0
    edge_precision = correct_edges / edges if edges else 0
    gate = chain_precision >= .98 and edge_precision >= .98 and provenance_failures == 0

    predictions = {row["qid"]: row for row in read_jsonl(OUT / "r5_predictions_frozen.jsonl")}
    gold = truth(set(predictions))
    changes = []
    for qid in freeze["changed_qids"]:
        pred, answer = predictions[qid], gold[qid]
        result = evaluate("Unknown", answer["answer"], list(answer.get("answer_aliases") or []), pred["plan"]["target"], pred["question"])
        changes.append({"qid": qid, "operation": pred["ir"]["operation"], "target": pred["plan"]["target"], "target_gold_relation": result["target_gold_relation"], "confirmed_distinct": result["target_gold_relation"] == "CONFIRMED_DISTINCT"})
    write_csv(OUT / "r5_changed_target_posthoc.csv", changes)
    receipt = {
        "status": "PASS_R5_FIXED_QUALITY_GATE" if gate else "FAIL_R5_FIXED_QUALITY_GATE",
        "strict": strict, "correct": correct, "chain_precision": chain_precision,
        "edges": edges, "correct_edges": correct_edges, "edge_precision": edge_precision,
        "provenance_failures": provenance_failures,
        "changed_targets": len(changes), "changed_confirmed_distinct": sum(row["confirmed_distinct"] for row in changes),
        "prediction_sha256": freeze["prediction_sha256"],
        "gold_loaded_only_after_prediction_freeze": True,
    }
    atomic_json(OUT / "r5_fixed_quality_gate.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    if not gate: raise RuntimeError("R5_FIXED_QUALITY_GATE_FAILED")


def main():
    import argparse
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=("predict", "audit")); args = parser.parse_args()
    predict() if args.phase == "predict" else audit()


if __name__ == "__main__": main()
