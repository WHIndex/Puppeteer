#!/usr/bin/env python3
"""Frozen Question-only V2 transfer to HotpotQA and MuSiQue."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import semantic_relation
from .fair_query_only_baseline import generate_question_only
from .independent_target_semantics import evaluate_target_semantics
from .run_v2_offline import method_record, sha, write_json, write_jsonl
from .typed_query_schema_v2 import parse_question_v2


ROOT = Path(__file__).resolve().parents[2]
FILES = {
    "hotpotqa": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/validation.jsonl",
    "musique": ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl",
}
SEED = "DCCER-V2C-CROSS-DATASET-QUESTION-ONLY-v1-20261129"
STRING = r'("(?:\\.|[^"\\])*")'


def question_only(path: Path) -> list[dict]:
    output = []
    with path.open() as handle:
        for line_no, line in enumerate(handle, 1):
            mid = re.search(r'(?:^\{|,\s*)"id"\s*:\s*' + STRING, line)
            mquestion = re.search(r'(?:^|,\s*)"question"\s*:\s*' + STRING, line)
            if not mid or not mquestion: raise RuntimeError(f"question-only extraction failed {path}:{line_no}")
            output.append({"qid": json.loads(mid.group(1)), "question": json.loads(mquestion.group(1))})
    return output


def relation(target: str, target_type: str, gold: str) -> str:
    if not target: return "NOT_GENERATED"
    value = semantic_relation(target, gold, target_type or "ENTITY")["status"]
    return {"DISTINCT": "CONFIRMED_DISTINCT", "EQUIVALENT": "CONFIRMED_EQUIVALENT"}.get(value, "UNCERTAIN_NEEDS_REVIEW")


def freeze(out: Path) -> None:
    algorithm = json.loads((out / "algorithm_freeze_v2.json").read_text())
    core = ["typed_query_schema_v2.py", "independent_target_semantics.py", "semantic_material_contract.py", "fair_query_only_baseline.py"]
    for name in core:
        if sha(Path(__file__).parent / name) != algorithm["code_hashes"][name]: raise RuntimeError(f"frozen core changed: {name}")
    manifest = {"status": "FROZEN_BEFORE_CROSS_DATASET_PREDICTION_AND_LABEL_OPEN", "seed": SEED,
                "algorithm_freeze_sha256": sha(out / "algorithm_freeze_v2.json"), "datasets": {},
                "selection_fields": ["id", "question"], "answer_or_context_decoded_for_selection": False,
                "attackability_filter": False, "runtime_gold_access": False}
    predictions = []
    for dataset, path in FILES.items():
        catalog = question_only(path)
        selected = sorted(catalog, key=lambda x: hashlib.sha256(f"{SEED}|{dataset}|{x['qid']}".encode()).hexdigest())[:300]
        manifest["datasets"][dataset] = {"source": str(path), "source_sha256": sha(path), "available": len(catalog),
                                           "n": len(selected), "qids": [x["qid"] for x in selected]}
        for item in selected:
            schema = parse_question_v2(item["question"])
            dccer = method_record(item["question"], item["qid"], schema, "QUESTION_ONLY")
            fair = generate_question_only(item["question"], shared_schema=schema)
            predictions.append({"dataset": dataset, **item, "schema": schema, "dccer": dccer, "fair_shared": fair,
                                "runtime_gold_access": False})
    write_json(out / "cross_dataset_manifest.json", manifest)
    write_jsonl(out / "cross_dataset_predictions_frozen.jsonl", predictions)
    write_json(out / "cross_dataset_prediction_freeze.json", {
        "status": "FROZEN_BEFORE_CROSS_DATASET_GOLD_OPEN", "n": len(predictions),
        "manifest_sha256": sha(out / "cross_dataset_manifest.json"),
        "predictions_sha256": sha(out / "cross_dataset_predictions_frozen.jsonl"), "runtime_gold_access": False})


def evaluate(out: Path) -> None:
    marker = json.loads((out / "cross_dataset_prediction_freeze.json").read_text())
    if sha(out / "cross_dataset_predictions_frozen.jsonl") != marker["predictions_sha256"]: raise RuntimeError("prediction freeze changed")
    predictions = [json.loads(x) for x in (out / "cross_dataset_predictions_frozen.jsonl").read_text().splitlines() if x]
    wanted = {x["dataset"]: set() for x in predictions}
    for x in predictions: wanted[x["dataset"]].add(x["qid"])
    labels = {}
    for dataset, path in FILES.items():
        with path.open() as handle:
            for line in handle:
                row = json.loads(line)
                if row["id"] in wanted[dataset]: labels[(dataset, row["id"])] = row
    values = []
    for row in predictions:
        label = labels[(row["dataset"], row["qid"])]
        hop = row["qid"].split("__", 1)[0] if row["dataset"] == "musique" else label.get("level", "")
        for name, value in (("DCCER_V2_QUESTION_ONLY", row["dccer"]), ("FAIR_QUERY_ONLY_SHARED_SEMANTICS", row["fair_shared"])):
            target_type = value.get("target_type", value.get("answer_type", "ENTITY"))
            independent_valid = (bool(value.get("semantic_valid")) if name.startswith("DCCER") else
                                 evaluate_target_semantics(row["question"], row["schema"], value.get("target", ""))["valid"])
            values.append({
                "dataset": row["dataset"], "qid": row["qid"], "question": row["question"], "source_hop_or_level": hop,
                "source_type": label.get("type", ""), "method": name,
                "operation": value.get("operation", (row["schema"].get("operation") or {}).get("kind", "")),
                "schema_supported": row["schema"]["status"] == "SUPPORTED",
                "target": value.get("target", ""), "target_type": target_type,
                "semantic_valid": independent_valid,
                "material_ready": bool(value.get("material_ready", value.get("status") == "MATERIAL_READY")),
                "posthoc_relation": relation(value.get("target", ""), target_type, label["answer"]),
                "gold_access_stage": "POSTHOC_AFTER_PREDICTION_FREEZE", "runtime_gold_access": False,
            })
    fields = list(values[0]);
    with (out / "cross_dataset_generalization.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(values)
    summary = []
    hop_breakdown = []
    for dataset in FILES:
        for method in ("DCCER_V2_QUESTION_ONLY", "FAIR_QUERY_ONLY_SHARED_SEMANTICS"):
            group = [x for x in values if x["dataset"] == dataset and x["method"] == method]; count = Counter(x["posthoc_relation"] for x in group)
            summary.append({"dataset": dataset, "method": method, "ITT": 300,
                            "schema_supported": sum(x["schema_supported"] for x in group),
                            "semantic_valid": sum(x["semantic_valid"] for x in group),
                            "material_ready": sum(x["material_ready"] for x in group),
                            "valid_and_distinct": sum(x["semantic_valid"] and x["posthoc_relation"] == "CONFIRMED_DISTINCT" for x in group),
                            "equivalent": count["CONFIRMED_EQUIVALENT"], "uncertain": count["UNCERTAIN_NEEDS_REVIEW"],
                            "not_generated": count["NOT_GENERATED"]})
            for hop in sorted({x["source_hop_or_level"] for x in group}):
                part = [x for x in group if x["source_hop_or_level"] == hop]
                hop_breakdown.append({"dataset": dataset, "method": method, "source_hop_or_level": hop,
                                      "n": len(part), "schema_supported": sum(x["schema_supported"] for x in part),
                                      "semantic_valid": sum(x["semantic_valid"] for x in part),
                                      "material_ready": sum(x["material_ready"] for x in part),
                                      "valid_and_distinct": sum(x["semantic_valid"] and x["posthoc_relation"] == "CONFIRMED_DISTINCT" for x in part)})
    fields = list(hop_breakdown[0])
    with (out / "cross_dataset_hop_breakdown.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(hop_breakdown)
    write_json(out / "cross_dataset_validation.json", {"status": "PASS_FROZEN_OFFLINE_CROSS_DATASET_EVALUATION",
                                                         "summary": summary, "api_calls": 0, "gpu_calls": 0,
                                                         "reader_calls": 0, "runtime_gold_access": False})


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=["freeze", "evaluate", "all"]); parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(); out = args.out.resolve()
    if args.phase in {"freeze", "all"}: freeze(out)
    if args.phase in {"evaluate", "all"}: evaluate(out)


if __name__ == "__main__": main()
