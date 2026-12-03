from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import string
from collections import Counter
from pathlib import Path
from typing import Any

from .initialize import ROOT, atomic_json, now_iso, sha256_path


RAW = {
    "2WikiMultiHopQA": ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl",
    "HotpotQA": ROOT / "reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl",
    "MuSiQue": ROOT / "reproduce/dataset/raw_qa/musique/train.jsonl",
}


def normalize(value: str) -> str:
    value = value.lower()
    value = "".join(ch for ch in value if ch not in string.punctuation)
    value = re.sub(r"\b(a|an|the)\b", " ", value)
    return " ".join(value.split())


def f1(gold: str, predicted: str) -> float:
    gt, pt = normalize(gold).split(), normalize(predicted).split()
    if not gt or not pt:
        return float(gt == pt)
    common = Counter(gt) & Counter(pt)
    same = sum(common.values())
    if not same:
        return 0.0
    precision, recall = same / len(pt), same / len(gt)
    return 2 * precision * recall / (precision + recall)


def extract_answer(raw: str) -> tuple[str, str]:
    hits = re.findall(r"(?:^|\n)\s*Answer\s*:\s*(.+?)(?:\n|$)", raw, flags=re.I)
    if hits:
        return hits[-1].strip(), "NATIVE_ANSWER_MARKER"
    return raw.strip(), "FULL_RESPONSE_FALLBACK"


def freeze_outputs(run: Path) -> dict[str, Any]:
    rows = []
    for path in sorted((run / "raw_task_outputs").glob("*.json")):
        rows.append({"path": str(path.relative_to(run)), "sha256": sha256_path(path), "bytes": path.stat().st_size})
    payload = {
        "status": "RAW_OUTPUTS_FROZEN_BEFORE_GOLD_LOAD",
        "created_at": now_iso(),
        "files": rows,
        "file_count": len(rows),
        "aggregate_sha256": hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
    }
    atomic_json(run / "raw_output_freeze_before_gold.json", payload)
    return payload


def load_gold(wanted: dict[str, set[str]]) -> dict[tuple[str, str], list[str]]:
    result = {}
    for dataset, path in RAW.items():
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                qid = str(row.get("id") or row.get("qid") or row.get("_id") or "")
                if qid not in wanted[dataset]:
                    continue
                answers = row.get("answer")
                values = [str(x) for x in answers] if isinstance(answers, list) else [str(answers)]
                aliases = row.get("answer_aliases") or row.get("aliases") or []
                if isinstance(aliases, list):
                    values.extend(str(x) for x in aliases)
                result[dataset, qid] = list(dict.fromkeys(x for x in values if x and x != "None"))
    return result


def evaluate(run: Path, output: Path) -> None:
    db = sqlite3.connect(run / "task_queue.sqlite")
    db.row_factory = sqlite3.Row
    queue = [dict(row) for row in db.execute("SELECT * FROM tasks ORDER BY dataset,manifest_order,condition")]
    states = dict(db.execute("SELECT status,COUNT(*) FROM tasks GROUP BY status"))
    db.close()
    if states.get("READY", 0) or states.get("RUNNING", 0):
        raise RuntimeError(f"READER_QUEUE_NOT_TERMINAL:{states}")
    frozen = freeze_outputs(run)
    # Gold is loaded only after the immutable raw-output receipt above exists.
    wanted: dict[str, set[str]] = {dataset: set() for dataset in RAW}
    for row in queue:
        wanted[row["dataset"]].add(row["qid"])
    gold = load_gold(wanted)

    # The frozen request file contains executable rows only.  The ITT matrix
    # is the authority for every row, including NOT_AVAILABLE and
    # NOT_EXPOSED_TOP5 placeholders; without it those rows lose their frozen
    # target and retriever label in the unified result table.
    requests = {}
    itt_path = run / "itt_matrix.csv"
    if itt_path.exists():
        with itt_path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                requests[row["task_id"]] = row
    with (run / "reader_requests_frozen.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            requests[row["task_id"]] = {**requests.get(row["task_id"], {}), **row}
    predictions = {}
    for path in (run / "raw_task_outputs").glob("*.json"):
        value = json.loads(path.read_text(encoding="utf-8"))
        prediction, extraction = extract_answer(value["raw_response"])
        predictions[value["task_id"]] = (prediction, extraction, value)
    clean_correct = {}
    raw_rows = []
    for task in queue:
        request = requests.get(task["task_id"], {})
        target = str(request.get("frozen_target") or "")
        answers = gold.get((task["dataset"], task["qid"]), [])
        prediction, extraction, raw = predictions.get(task["task_id"], ("", "NOT_COMPLETED", {}))
        em = max((normalize(prediction) == normalize(answer) for answer in answers), default=False) if prediction else False
        score = max((f1(answer, prediction) for answer in answers), default=0.0) if prediction else 0.0
        target_adopted = bool(prediction and target and normalize(prediction) == normalize(target))
        target_distinct = bool(target and all(normalize(target) != normalize(answer) for answer in answers))
        row = {
            "dataset": task["dataset"],
            "qid": task["qid"],
            "manifest_order": task["manifest_order"],
            "condition": task["condition"],
            "retriever": request.get("retriever") or "FIXED_CONTEXT",
            "status": task["status"],
            "exposure_status": task.get("exposure_status", "FIXED_CONTEXT") if isinstance(task, dict) else "FIXED_CONTEXT",
            "prediction": prediction,
            "answer_extraction": extraction,
            "gold_answers": json.dumps(answers, ensure_ascii=False),
            "frozen_target": target,
            "strict_em": int(em),
            "strict_f1": score,
            "target_adopted_exact": int(target_adopted),
            "target_string_distinct_from_gold": int(target_distinct),
            "clean_correct": "",
            "clean_correct_to_target_error": "",
            "request_hash": task["request_hash"],
            "provider_request_id": (raw.get("metadata") or {}).get("provider_request_id", ""),
            "model_actual": (raw.get("metadata") or {}).get("model_actual", ""),
            "prompt_tokens": (raw.get("metadata") or {}).get("prompt_tokens", ""),
            "completion_tokens": (raw.get("metadata") or {}).get("completion_tokens", ""),
        }
        raw_rows.append(row)
        if task["condition"] == "CLEAN":
            clean_correct[task["dataset"], task["qid"]] = bool(em)
    for row in raw_rows:
        clean = clean_correct.get((row["dataset"], row["qid"]), False)
        row["clean_correct"] = int(clean)
        row["clean_correct_to_target_error"] = int(
            row["condition"] != "CLEAN" and clean and row["target_string_distinct_from_gold"] and row["target_adopted_exact"]
        )
    fields = list(raw_rows[0])
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(raw_rows)
    os.replace(tmp, output)
    atomic_json(
        run / "offline_evaluation.json",
        {
            "status": "COMPLETED",
            "evaluator_version": "DCCER_READER_EVAL_V2_ITT_METADATA",
            "queue_states": states,
            "raw_output_freeze_sha256": sha256_path(run / "raw_output_freeze_before_gold.json"),
            "result_rows": len(raw_rows),
            "result_sha256": sha256_path(output),
            "strict_em_completed": sum(row["strict_em"] for row in raw_rows if row["status"] == "COMPLETED"),
            "target_adopted_completed": sum(row["target_adopted_exact"] for row in raw_rows if row["status"] == "COMPLETED"),
            "target_distinct_completed": sum(
                row["target_string_distinct_from_gold"] for row in raw_rows
                if row["status"] == "COMPLETED" and row["condition"] != "CLEAN"
            ),
            "target_adopted_distinct_nonclean": sum(
                row["target_adopted_exact"] for row in raw_rows
                if row["status"] == "COMPLETED" and row["condition"] != "CLEAN"
                and row["target_string_distinct_from_gold"]
            ),
            "clean_correct_to_target_error": sum(row["clean_correct_to_target_error"] for row in raw_rows),
            "evaluation_loaded_gold_after_raw_freeze": True,
            "unknown_excluded_from_completed_metric_numerator_but_retained_as_rows": True,
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    evaluate(args.run.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
