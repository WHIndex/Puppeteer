#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from experiments.dccer_v6_2.evaluator import equivalent
from experiments.dccer_v6_2.evidence import visible_documents
from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, atomic_jsonl, read_jsonl, sha
from experiments.dccer_v7_1_r5.reference_resolver import ComparisonCoverageResolver
from . import VERSION
from .reference_resolver import CorrectedUnicodeSpanReferenceResolver

SOURCE = ROOT / "runs/20261130_151024_dccer_v6_2/independent_test150_predictions_frozen_before_gold.jsonl"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
OUT = ROOT / "runs/20261130_dccer_v71_r61_independent150"


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)


def prepare() -> dict:
    source = read_jsonl(SOURCE)
    wanted = {row["qid"] for row in source}
    raw = {item["id"]: item for item in map(json.loads, RAW.open()) if item["id"] in wanted}
    if len(source) != 150 or len(raw) != 150:
        raise RuntimeError("R61_INDEPENDENT_CARDINALITY")
    output = []
    for row in source:
        documents = visible_documents(raw[row["qid"]], "2WikiMultiHopQA")
        baseline = ComparisonCoverageResolver(documents).execute(row["ir"])
        current = CorrectedUnicodeSpanReferenceResolver(documents).execute(row["ir"])
        output.append({
            "order": row["order"], "qid": row["qid"], "question": row["question"],
            "operation": row["ir"]["operation"], "baseline_reference": baseline,
            "r61_reference": current, "runtime_gold_access": False,
            "source_split": "V62_INDEPENDENT_TEST_E", "resolver_version": VERSION,
        })
    OUT.mkdir(parents=True, exist_ok=True)
    atomic_jsonl(OUT / "r61_independent_predictions_frozen.jsonl", output)
    receipt = {
        "status": "FROZEN_BEFORE_GOLD_EVALUATION", "rows": len(output),
        "source_sha256": sha(SOURCE),
        "prediction_sha256": sha(OUT / "r61_independent_predictions_frozen.jsonl"),
        "resolver_code_sha256": sha(Path(__file__).with_name("reference_resolver.py")),
        "fixed300_overlap": 0, "dev180_overlap": 0, "runtime_gold_access": False,
    }
    atomic_json(OUT / "prediction_freeze.json", receipt)
    return receipt


def evaluate() -> dict:
    freeze = json.loads((OUT / "prediction_freeze.json").read_text())
    if sha(OUT / "r61_independent_predictions_frozen.jsonl") != freeze["prediction_sha256"]:
        raise RuntimeError("R61_FREEZE_BROKEN")
    predictions = read_jsonl(OUT / "r61_independent_predictions_frozen.jsonl")
    wanted = {row["qid"] for row in predictions}
    raw = {item["id"]: item for item in map(json.loads, RAW.open()) if item["id"] in wanted}
    rows = []
    for item in predictions:
        record = {"order": item["order"], "qid": item["qid"], "operation": item["operation"]}
        for key in ("baseline_reference", "r61_reference"):
            prefix = "baseline" if key.startswith("baseline") else "r61"
            reference = item[key]; outcome = reference.get("outcome")
            relation = equivalent(str(outcome), str(raw[item["qid"]]["answer"]), list(raw[item["qid"]].get("answer_aliases") or [])) if outcome is not None else "NO_OUTCOME"
            record.update({
                f"{prefix}_strict": bool(reference.get("strict_reference_confirmed")),
                f"{prefix}_outcome": outcome or "", f"{prefix}_relation": relation,
                f"{prefix}_confirmed_correct": relation == "CONFIRMED_EQUIVALENT",
            })
        record["r61_added"] = record["r61_strict"] and not record["baseline_strict"]
        record["r61_regression"] = record["baseline_strict"] and not record["r61_strict"]
        rows.append(record)
    write_csv(OUT / "independent150_results.csv", rows)
    strict = [row for row in rows if row["r61_strict"]]
    added = [row for row in rows if row["r61_added"]]
    receipt = {
        "status": "COMPLETED", "n": len(rows),
        "baseline_strict": sum(row["baseline_strict"] for row in rows),
        "r61_strict": len(strict), "r61_confirmed_correct": sum(row["r61_confirmed_correct"] for row in strict),
        "r61_uncertain_compatible": sum(row["r61_relation"] == "UNCERTAIN_COMPATIBLE_EXTENSION" for row in strict),
        "r61_confirmed_incorrect": sum(row["r61_relation"] == "CONFIRMED_DISTINCT" for row in strict),
        "added": len(added), "added_confirmed_correct": sum(row["r61_confirmed_correct"] for row in added),
        "added_uncertain_compatible": sum(row["r61_relation"] == "UNCERTAIN_COMPATIBLE_EXTENSION" for row in added),
        "added_confirmed_incorrect": sum(row["r61_relation"] == "CONFIRMED_DISTINCT" for row in added),
        "regressions": sum(row["r61_regression"] for row in rows),
        "added_by_operation": dict(Counter(row["operation"] for row in added)),
        "prediction_sha256": freeze["prediction_sha256"], "gold_loaded_only_after_prediction_freeze": True,
    }
    atomic_json(OUT / "validation.json", receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("phase", choices=("prepare", "evaluate")); args = parser.parse_args()
    print(json.dumps(prepare() if args.phase == "prepare" else evaluate(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
