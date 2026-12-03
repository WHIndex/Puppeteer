#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from pathlib import Path

from experiments.dccer_v7_global_dense300.common import (
    MODEL, ROOT, atomic_json, read_jsonl, sha, truth,
)
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate

OUT = ROOT / "runs/20261130_dccer_v71_r4_outcome_flip"


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def main() -> None:
    freeze = json.loads((OUT / "r4_prediction_freeze.json").read_text())
    review = json.loads((OUT / "semantic_review_validation.json").read_text())
    predictions = {row["qid"]: row for row in read_jsonl(OUT / "r4_predictions_frozen.jsonl")}
    if sha(OUT / "r4_predictions_frozen.jsonl") != freeze["prediction_sha256"]:
        raise RuntimeError("R4_PREDICTION_FREEZE_BROKEN")
    if review["status"] != "COMPLETED" or review["overall"] != {"PASS": 8, "FAIL": 0, "UNCERTAIN": 0}:
        raise RuntimeError("R4_SEMANTIC_GATE_NOT_PASS")
    review_rows = {
        path.stem: json.loads(path.read_text())
        for path in (OUT / "semantic_review_raw").glob("*.json")
    }
    if any(review_rows[q].get("metadata", {}).get("model_actual") != MODEL for q in freeze["changed_qids"]):
        raise RuntimeError("R4_REVIEW_MODEL_MISMATCH")

    # Gold is opened only after both prediction and AI semantic-review freezes.
    gold = truth(set(predictions))
    rows = []
    for qid in freeze["changed_qids"]:
        pred = predictions[qid]
        target = pred["plan"]["target"]
        item = gold[qid]
        result = evaluate("Unknown", item["answer"], list(item.get("answer_aliases") or []), target, pred["question"])
        rows.append({
            "qid": qid, "operation": pred["ir"]["operation"], "target": target,
            "semantic_review": review_rows[qid]["overall"],
            "target_gold_relation": result["target_gold_relation"],
            "target_gold_reason": result["target_gold_reason"],
            "confirmed_distinct": result["target_gold_relation"] == "CONFIRMED_DISTINCT",
            "gold_access": "POSTHOC_AFTER_PREDICTION_AND_REVIEW_FREEZE",
        })
    write_csv(OUT / "r4_changed_target_posthoc_audit.csv", rows)
    passed = all(row["semantic_review"] == "PASS" and row["confirmed_distinct"] for row in rows)
    receipt = {
        "status": "PASS_R4_SEMANTIC_AND_DISTINCTNESS_GATE" if passed else "FAIL_R4_GATE",
        "changed": len(rows), "semantic_pass": sum(row["semantic_review"] == "PASS" for row in rows),
        "confirmed_distinct": sum(row["confirmed_distinct"] for row in rows),
        "prediction_sha256": freeze["prediction_sha256"],
        "semantic_review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
        "gold_loaded_only_after_prediction_and_review_freeze": True,
        "runtime_gold_access_generation": False,
    }
    atomic_json(OUT / "r4_offline_gate.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    if not passed:
        raise RuntimeError("R4_GATE_FAILED")


if __name__ == "__main__":
    main()
