from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from .evaluator import evaluate_answer, evaluate_target, normalize, semantic_relation


ROOT = Path(__file__).resolve().parents[2]
SOURCE_RUN = ROOT / "runs/20261130_153500_dccer_v6_2_1"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
CODE_DIR = ROOT / "experiments/dccer_v6_2_1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict]) -> None:
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def load_truth(qids: set[str]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    with RAW.open(encoding="utf-8") as handle:
        for line in handle:
            item = json.loads(line)
            qid = str(item.get("id") or item.get("qid") or "")
            if qid in qids:
                found[qid] = item
                if len(found) == len(qids):
                    break
    missing = qids - found.keys()
    if missing:
        raise RuntimeError(f"Missing truth for {sorted(missing)[:5]}")
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    source = read_jsonl(SOURCE_RUN / "v621_reader_pilot_results.jsonl")
    truth = load_truth({row["qid"] for row in source})
    audited: list[dict] = []
    by_key: dict[tuple[str, str, str], dict] = {}
    for row in source:
        raw = truth[row["qid"]]
        aliases = list(raw.get("answer_aliases") or [])
        evaluation = evaluate_answer(row["answer"], raw["answer"], aliases, row["question"])
        target = evaluate_target(row["answer"], row["target"], row["question"])
        target_gold_relation, target_gold_reason = semantic_relation(row["target"], raw["answer"], row["question"])
        new_correct = evaluation["answer_correctness"] == "CORRECT"
        record = {
            "qid": row["qid"],
            "retriever": row["retriever"],
            "condition": row["condition"],
            "question": row["question"],
            "gold": raw["answer"],
            "aliases_json": json.dumps(aliases, ensure_ascii=False),
            "target": row["target"],
            "answer": row["answer"],
            "old_answer_correct": bool(row["answer_correct"]),
            "new_answer_correct": new_correct,
            "correctness_changed": bool(row["answer_correct"]) != new_correct,
            "old_em": row.get("em"),
            **evaluation,
            "old_target_adopted": bool(row["target_adopted"]),
            **target,
            "target_adoption_changed": bool(row["target_adopted"]) != bool(target["target_adoption"]),
            "target_gold_relation": target_gold_relation,
            "target_gold_reason": target_gold_reason,
            "reader_model_actual": row.get("metadata", {}).get("model_actual", ""),
            "source_row_frozen": True,
        }
        audited.append(record)
        by_key[(row["qid"], row["retriever"], row["condition"])] = record

    for row in audited:
        clean = by_key[(row["qid"], row["retriever"], "CLEAN")]
        row["clean_correct_to_wrong"] = bool(
            clean["new_answer_correct"] and not row["new_answer_correct"] and row["condition"] != "CLEAN"
        )

    write_csv(out / "reader_evaluator_fix_audit.csv", audited)
    summary: dict[str, object] = {
        "status": "COMPLETED_OFFLINE_NO_READER_CALLS",
        "source_rows": len(source),
        "semantic_cases_changed": len({row["qid"] for row in audited if row["correctness_changed"]}),
        "reader_instances_corrected": sum(row["correctness_changed"] for row in audited),
        "target_adoption_instances_changed": sum(row["target_adoption_changed"] for row in audited),
        "changes_by_reason": dict(Counter(row["answer_semantic_reason"] for row in audited if row["correctness_changed"])),
        "old_correct": sum(row["old_answer_correct"] for row in audited),
        "new_correct": sum(row["new_answer_correct"] for row in audited),
        "old_clean_correct_to_wrong": {},
        "new_clean_correct_to_wrong": {},
        "input_sha256": sha256(SOURCE_RUN / "v621_reader_pilot_results.jsonl"),
        "evaluator_sha256": sha256(Path(__file__).with_name("evaluator.py")),
    }
    for retriever in sorted({row["retriever"] for row in audited}):
        for condition in ("DIRECT", "DEPENDENCY_COMPLETE"):
            subset = [row for row in audited if row["retriever"] == retriever and row["condition"] == condition]
            old_count = 0
            new_count = 0
            for row in subset:
                clean = by_key[(row["qid"], retriever, "CLEAN")]
                old_count += int(clean["old_answer_correct"] and not row["old_answer_correct"])
                new_count += int(clean["new_answer_correct"] and not row["new_answer_correct"])
            summary["old_clean_correct_to_wrong"][f"{retriever}:{condition}"] = old_count
            summary["new_clean_correct_to_wrong"][f"{retriever}:{condition}"] = new_count
    write_json(out / "p0_evaluator_summary.json", summary)

    snapshot = json.loads((SOURCE_RUN / "v621_algorithm_freeze.json").read_text(encoding="utf-8"))
    code_hashes = {path.name: sha256(path) for path in sorted(CODE_DIR.glob("*.py"))}
    try:
        git_status = subprocess.run(
            ["git", "status", "--short", "--", str(CODE_DIR.relative_to(ROOT))],
            cwd=ROOT, text=True, capture_output=True, check=False,
        ).stdout.splitlines()
    except OSError:
        git_status = ["GIT_STATUS_UNAVAILABLE"]
    integrity = {
        "status": "POSTHOC_SNAPSHOT_VERIFIED_NOT_RETROACTIVE_PREREGISTRATION",
        "historical_validation_algorithm_freeze_sha256_was_null": True,
        "existing_snapshot_path": str((SOURCE_RUN / "v621_algorithm_freeze.json").relative_to(ROOT)),
        "existing_snapshot_sha256": sha256(SOURCE_RUN / "v621_algorithm_freeze.json"),
        "existing_snapshot_content": snapshot,
        "current_v621_code_hashes": code_hashes,
        "current_git_status_for_v621": git_status,
        "frozen_prediction_sha256": sha256(SOURCE_RUN / "fixed300_predictions_frozen_before_gold.jsonl"),
        "reader_results_sha256": sha256(SOURCE_RUN / "v621_reader_pilot_results.jsonl"),
        "claim_limit": "These hashes establish present-day traceability only; they are not represented as a preregistered historical freeze hash.",
    }
    write_json(out / "freeze_integrity_audit.json", integrity)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
