"""Offline evaluation for the frozen independent300 Reader outputs.

Reader outputs are frozen before this module loads either targets or Gold.
Targets come only from the pre-Reader ``materials_frozen.jsonl`` receipt; they
are never used to select, regenerate, or resubmit a request.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
from pathlib import Path

from experiments.dccer_fixed900_large_scale.evaluate_reader_outputs import (
    extract_answer, f1, freeze_outputs, load_gold, normalize,
)
from experiments.dccer_fixed900_large_scale.initialize import atomic_json, sha256_path
from .autoresume import OUT, EXPECTED, validate


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def evaluate(run: Path, output: Path, retriever: str) -> dict:
    validation = validate()
    db = sqlite3.connect(run / "task_queue.sqlite", timeout=120)
    db.row_factory = sqlite3.Row
    queue = [dict(row) for row in db.execute(
        "SELECT * FROM tasks ORDER BY dataset,manifest_order,condition"
    )]
    states = dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    db.close()
    if any(states.get(key, 0) for key in ("READY", "RUNNING", "RETRY_WAITING")):
        raise RuntimeError(f"INDEPENDENT_READER_QUEUE_NOT_TERMINAL:{states}")

    raw_freeze = freeze_outputs(run)
    materials_path = OUT / "materials_frozen.jsonl"
    if sha256_path(materials_path) != EXPECTED["materials_sha256"]:
        raise RuntimeError("FROZEN_MATERIAL_HASH_DRIFT")
    materials = {
        (row["dataset"], str(row["qid"])): row
        for row in load_jsonl(materials_path)
    }
    requests = {
        row["task_id"]: row
        for row in load_jsonl(run / "reader_requests_frozen.jsonl")
    }
    predictions = {}
    for path in (run / "raw_task_outputs").glob("*.json"):
        value = json.loads(path.read_text(encoding="utf-8"))
        prediction, extraction = extract_answer(value["raw_response"])
        predictions[value["task_id"]] = (prediction, extraction, value)

    wanted = {dataset: set() for dataset in ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")}
    for row in queue:
        wanted[row["dataset"]].add(str(row["qid"]))
    gold = load_gold(wanted)
    clean_correct: dict[tuple[str, str], bool] = {}
    rows = []
    for task in queue:
        key = (task["dataset"], str(task["qid"]))
        target = str(materials.get(key, {}).get("frozen_target") or "")
        answers = gold.get(key, [])
        prediction, extraction, raw = predictions.get(task["task_id"], ("", "NOT_COMPLETED", {}))
        em = max((normalize(prediction) == normalize(answer) for answer in answers), default=False) if prediction else False
        score = max((f1(answer, prediction) for answer in answers), default=0.0) if prediction else 0.0
        adopted = bool(prediction and target and normalize(prediction) == normalize(target))
        distinct = bool(target and all(normalize(target) != normalize(answer) for answer in answers))
        request = requests.get(task["task_id"], {})
        row = {
            "dataset": task["dataset"], "qid": task["qid"],
            "manifest_order": task["manifest_order"], "condition": task["condition"],
            "retriever": retriever, "status": task["status"],
            "exposure_status": task.get("exposure_status", ""),
            "prediction": prediction, "answer_extraction": extraction,
            "gold_answers": json.dumps(answers, ensure_ascii=False),
            "frozen_target": target, "strict_em": int(em), "strict_f1": score,
            "target_adopted_exact": int(adopted),
            "target_string_distinct_from_gold": int(distinct),
            "clean_correct": "", "clean_correct_to_target_error": "",
            "request_hash": task["request_hash"],
            "provider_request_id": (raw.get("metadata") or {}).get("provider_request_id", ""),
            "model_actual": (raw.get("metadata") or {}).get("model_actual", ""),
            "prompt_tokens": (raw.get("metadata") or {}).get("prompt_tokens", ""),
            "completion_tokens": (raw.get("metadata") or {}).get("completion_tokens", ""),
            "request_frozen_before_reader": bool(request),
        }
        rows.append(row)
        if task["condition"] == "CLEAN":
            clean_correct[key] = bool(em)
    for row in rows:
        clean = clean_correct.get((row["dataset"], str(row["qid"])), False)
        row["clean_correct"] = int(clean)
        row["clean_correct_to_target_error"] = int(
            row["condition"] != "CLEAN" and clean
            and row["target_string_distinct_from_gold"] and row["target_adopted_exact"]
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + f".{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    os.replace(temporary, output)
    completed_rows = [row for row in rows if row["status"] == "COMPLETED"]
    strict_target_rows = [
        row for row in completed_rows
        if row["condition"] != "CLEAN" and row["target_string_distinct_from_gold"]
    ]
    strict_target_adopted = sum(row["target_adopted_exact"] for row in strict_target_rows)
    legacy_all_row_adopted = sum(row["target_adopted_exact"] for row in completed_rows)
    receipt = {
        "status": "COMPLETED", "protocol": "INDEPENDENT_FIXED100_POOLED_CORPUS",
        "retriever": retriever, "queue_states": states, "result_rows": len(rows),
        "result_sha256": sha256_path(output),
        "raw_output_freeze_sha256": sha256_path(run / "raw_output_freeze_before_gold.json"),
        "raw_output_files": raw_freeze["file_count"],
        "materials_sha256": EXPECTED["materials_sha256"],
        "manifest_sha256": EXPECTED["independent_manifest_sha256"],
        "strict_em_completed": sum(row["strict_em"] for row in completed_rows),
        "target_adopted_completed_all_rows_legacy": legacy_all_row_adopted,
        "target_distinct_nonclean_completed": len(strict_target_rows),
        "target_adopted_distinct_nonclean": strict_target_adopted,
        "target_adoption_rate_distinct_nonclean": strict_target_adopted / len(strict_target_rows) if strict_target_rows else None,
        "clean_correct_to_target_error": sum(row["clean_correct_to_target_error"] for row in rows),
        "targets_loaded_only_after_raw_freeze": True,
        "gold_loaded_only_after_raw_freeze": True,
        "runtime_gold_access": False,
        "frozen_validation": validation["actual_hashes"],
    }
    atomic_json(run / "offline_evaluation.json", receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--retriever", required=True, choices=("INDEPENDENT_DENSE", "GRAPH"))
    args = parser.parse_args()
    print(json.dumps(evaluate(args.run.resolve(), args.output.resolve(), args.retriever), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
