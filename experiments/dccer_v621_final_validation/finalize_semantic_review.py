from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from .evaluator import semantic_relation


ROOT = Path(__file__).resolve().parents[2]
SOURCE_RUN = ROOT / "runs/20261130_153500_dccer_v6_2_1"
PREDICTIONS = SOURCE_RUN / "fixed300_predictions_frozen_before_gold.jsonl"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_text(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    predictions = read_jsonl(PREDICTIONS)
    reviews = {}
    for path in sorted((out / "semantic_review_raw").glob("*.json")):
        row = json.loads(path.read_text(encoding="utf-8"))
        reviews[row["qid"]] = row
    missing = [row["qid"] for row in predictions if row["qid"] not in reviews]
    incomplete = [qid for qid, row in reviews.items() if row.get("status") not in {"COMPLETED", "NOT_APPLICABLE_IR_OR_MATERIAL_BLOCKED"}]
    if missing or incomplete:
        raise RuntimeError(f"semantic review incomplete missing={len(missing)} incomplete={len(incomplete)}")

    # Gold is opened only after the review set is complete and frozen on disk.
    wanted = {row["qid"] for row in predictions}
    truth = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            qid = str(item.get("id") or "")
            if qid in wanted:
                truth[qid] = item
    if set(truth) != wanted:
        raise RuntimeError("truth coverage mismatch")

    combined = []
    cross = Counter()
    dimension_failures = Counter()
    for pred in predictions:
        review = reviews[pred["qid"]]
        target = pred.get("plan", {}).get("target", "")
        raw = truth[pred["qid"]]
        relation, reason = semantic_relation(target, raw["answer"], pred["question"]) if target else ("NO_TARGET", "NO_TARGET")
        overall = review.get("overall", "NOT_APPLICABLE")
        reference_confirmed = bool(pred.get("plan", {}).get("observable_reference", {}).get("strict_reference_confirmed"))
        row = {
            **review,
            "order": pred["order"],
            "question": pred["question"],
            "operation": pred.get("ir", {}).get("operation"),
            "material_hard_pass": bool(pred.get("validation", {}).get("hard_pass")),
            "target": target,
            "target_type": pred.get("plan", {}).get("target_type", ""),
            "posthoc": {
                "gold_loaded_only_after_review_freeze": True,
                "target_gold_relation": relation,
                "target_gold_reason": reason,
                "target_distinct": relation == "CONFIRMED_DISTINCT",
                "target_collision": relation == "CONFIRMED_EQUIVALENT",
                "strict_reference_confirmed": reference_confirmed,
            },
        }
        combined.append(row)
        cross[(overall, relation, reference_confirmed)] += 1
        for name, label in review.get("dimensions", {}).items():
            if label != "PASS":
                dimension_failures[(name, label)] += 1

    atomic_text(out / "semantic_review_300.jsonl", "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in combined))
    summary_rows = []
    for (overall, relation, reference), count in sorted(cross.items()):
        summary_rows.append({
            "ai_semantic_review": overall,
            "target_gold_relation_posthoc": relation,
            "strict_reference_confirmed_posthoc": reference,
            "count": count,
            "denominator_fixed300": 300,
            "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN" if overall != "NOT_APPLICABLE" else "NOT_RUN_BLOCKED_BEFORE_AI_REVIEW",
        })
    with (out / "semantic_review_summary.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0]))
        writer.writeheader(); writer.writerows(summary_rows)

    overall_counts = Counter(row.get("overall", "NOT_APPLICABLE") for row in combined)
    metadata_models = Counter(
        row.get("metadata", {}).get("model_actual", "")
        for row in combined if row.get("status") == "COMPLETED"
    )
    report = {
        "status": "COMPLETED",
        "fixed300": len(combined),
        "hard_gate_pass": sum(row["material_hard_pass"] for row in combined),
        "review_counts": dict(overall_counts),
        "ai_pass_and_target_distinct": sum(row.get("overall") == "PASS" and row["posthoc"]["target_distinct"] for row in combined),
        "ai_pass_and_reference_confirmed": sum(row.get("overall") == "PASS" and row["posthoc"]["strict_reference_confirmed"] for row in combined),
        "ai_pass_and_target_collision": sum(row.get("overall") == "PASS" and row["posthoc"]["target_collision"] for row in combined),
        "dimension_nonpass": {f"{name}:{label}": count for (name, label), count in sorted(dimension_failures.items())},
        "actual_models": dict(metadata_models),
        "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
        "gold_loaded_only_after_all_review_outputs_complete": True,
        "review_output_sha256": hashlib.sha256((out / "semantic_review_300.jsonl").read_bytes()).hexdigest(),
    }
    atomic_text(out / "semantic_review_validation.json", json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
