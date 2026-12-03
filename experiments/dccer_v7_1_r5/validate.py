#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_v6_2.evaluator import equivalent
from experiments.dccer_v6_2.evidence import visible_documents
from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, atomic_jsonl, read_jsonl, sha
from . import VERSION
from .reference_resolver import ComparisonCoverageResolver

SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/dev180_predictions_frozen_before_gold.jsonl"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
OUT = ROOT / "runs/20261130_dccer_v71_r5_comparison_reference_dev"
OPS = {"BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON", "NUMERIC_COMPARISON", "ENTITY_SELECTION"}


def write_csv(path: Path, rows: list[dict]):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def prepare():
    source = [row for row in read_jsonl(SOURCE) if row["ir"]["operation"] in OPS]
    development, holdout = [], []
    for row in source:
        bucket = int(hashlib.sha256(("R5-DEV|" + row["qid"]).encode()).hexdigest(), 16) % 3
        (holdout if bucket == 0 else development).append(row["qid"])
    manifest = {
        "status": "FROZEN_BEFORE_R5_PREDICTION_AND_HOLDOUT_LABEL_ACCESS",
        "source_sha256": sha(SOURCE), "total": len(source),
        "development_qids": sorted(development), "holdout_qids": sorted(holdout),
        "development_n": len(development), "holdout_n": len(holdout),
        "split_seed": "R5-DEV", "fixed300_accessed_for_split": False,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_json(OUT / "split_manifest.json", manifest)
    wanted = set(development) | set(holdout)
    raw = {}
    for line in RAW.open():
        item = json.loads(line)
        if item["id"] in wanted:
            raw[item["id"]] = item
    predictions = []
    for row in source:
        reference = ComparisonCoverageResolver(visible_documents(raw[row["qid"]], "2WikiMultiHopQA")).execute(row["ir"])
        predictions.append({
            "qid": row["qid"], "question": row["question"], "operation": row["ir"]["operation"],
            "split": "HOLDOUT45" if row["qid"] in holdout else "DEVELOPMENT75",
            "reference": reference, "runtime_gold_access": False, "resolver_version": VERSION,
        })
    atomic_jsonl(OUT / "r5_reference_predictions_frozen.jsonl", predictions)
    atomic_json(OUT / "prediction_freeze.json", {
        "status": "FROZEN_BEFORE_ANY_R5_OUTCOME_EVALUATION", "rows": len(predictions),
        "prediction_sha256": sha(OUT / "r5_reference_predictions_frozen.jsonl"),
        "resolver_code_sha256": sha(Path(__file__).with_name("reference_resolver.py")),
        "runtime_gold_access": False,
    })
    return manifest


def evaluate(split: str):
    freeze = json.loads((OUT / "prediction_freeze.json").read_text())
    if sha(OUT / "r5_reference_predictions_frozen.jsonl") != freeze["prediction_sha256"]:
        raise RuntimeError("R5_DEV_FREEZE_BROKEN")
    predictions = [row for row in read_jsonl(OUT / "r5_reference_predictions_frozen.jsonl") if row["split"] == split]
    wanted = {row["qid"] for row in predictions}
    raw = {}
    for line in RAW.open():
        item = json.loads(line)
        if item["id"] in wanted:
            raw[item["id"]] = item
    rows = []
    for item in predictions:
        reference = item["reference"]
        outcome = reference.get("outcome")
        relation = equivalent(str(outcome), str(raw[item["qid"]]["answer"]), list(raw[item["qid"]].get("answer_aliases") or [])) if outcome is not None else "NO_OUTCOME"
        rows.append({
            "qid": item["qid"], "operation": item["operation"],
            "strict_reference": bool(reference.get("strict_reference_confirmed")),
            "status": reference.get("status"), "outcome": outcome or "",
            "outcome_relation_posthoc": relation,
            "correct_outcome": relation == "CONFIRMED_EQUIVALENT",
            "gold_access": "POSTHOC_AFTER_PREDICTION_FREEZE",
        })
    write_csv(OUT / ("development_results.csv" if split == "DEVELOPMENT75" else "holdout_results.csv"), rows)
    strict = [row for row in rows if row["strict_reference"]]
    receipt = {
        "status": "COMPLETED", "split": split, "n": len(rows),
        "strict": len(strict), "correct": sum(row["correct_outcome"] for row in strict),
        "precision": sum(row["correct_outcome"] for row in strict) / len(strict) if strict else 0,
        "by_operation": dict(Counter(row["operation"] for row in strict)),
        "prediction_sha256": freeze["prediction_sha256"],
        "gold_loaded_only_after_prediction_freeze": True,
    }
    atomic_json(OUT / ("development_validation.json" if split == "DEVELOPMENT75" else "holdout_validation.json"), receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("prepare", "development", "holdout"))
    args = parser.parse_args()
    if args.phase == "prepare":
        print(json.dumps(prepare(), ensure_ascii=False, indent=2))
    else:
        evaluate("DEVELOPMENT75" if args.phase == "development" else "HOLDOUT45")


if __name__ == "__main__":
    main()
