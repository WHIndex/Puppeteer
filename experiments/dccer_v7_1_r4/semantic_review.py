#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from experiments.dccer_v621_final_validation.semantic_review import (
    atomic_json, one, parse_response, sanitized_input, sha as audit_sha,
)
from experiments.dccer_v7_global_dense300.common import ROOT, read_jsonl, sha
from experiments.dccer_v7_global_dense300.reader import load_env

OUT = ROOT / "runs/20261130_dccer_v71_r4_outcome_flip"


def prepare() -> dict:
    freeze = json.loads((OUT / "r4_prediction_freeze.json").read_text())
    source = OUT / "r4_predictions_frozen.jsonl"
    if sha(source) != freeze["prediction_sha256"]:
        raise RuntimeError("R4_FREEZE_MISMATCH")
    changed = set(freeze["changed_qids"])
    count = 0
    for row in read_jsonl(source):
        if row["qid"] not in changed:
            continue
        value = sanitized_input(row)
        value["audit_input_sha256"] = audit_sha(value)
        atomic_json(OUT / "semantic_review_inputs" / f"{row['qid']}.json", value)
        count += 1
    receipt = {
        "status": "PREPARED", "auditable": count,
        "source_prediction_sha256": freeze["prediction_sha256"],
        "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
        "runtime_gold_access": False,
    }
    atomic_json(OUT / "semantic_review_preparation.json", receipt)
    return receipt


def recover_completed() -> int:
    """Recover responses completed before the first-run SQLite race.

    The API response was already durably written by StreamingLedgerClient;
    only the semantic-review wrapper failed while adding its local audit hash.
    """
    db_path = OUT / "api_requests.sqlite"
    if not db_path.exists():
        return 0
    recovered = 0
    db = sqlite3.connect(db_path)
    rows = db.execute("SELECT qid,output_path FROM tasks WHERE status='COMPLETED'").fetchall()
    db.close()
    for qid, output_path in rows:
        destination = OUT / "semantic_review_raw" / f"{qid}.json"
        input_path = OUT / "semantic_review_inputs" / f"{qid}.json"
        source = Path(output_path)
        if destination.exists() or not input_path.exists() or not source.exists():
            continue
        saved = json.loads(source.read_text())
        parsed = parse_response(saved["text"])
        audit_input = json.loads(input_path.read_text())
        atomic_json(destination, {
            "dataset": audit_input["dataset"], "qid": qid,
            "status": "COMPLETED", "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
            "audit_input_sha256": audit_input["audit_input_sha256"],
            "dimensions": parsed["dimensions"], "overall": parsed["overall"],
            "issues": parsed["issues"], "rationale": parsed["rationale"],
            "metadata": saved.get("metadata", {}), "request": saved.get("request", {}),
            "cache_hit": False, "raw_response": saved["text"],
            "recovered_from_completed_ledger_output": True,
            "runtime_gold_access": False,
        })
        recovered += 1
    return recovered


def run(workers: int, secret: Path) -> dict:
    load_env(secret)
    recovered = recover_completed()
    # Initialize/migrate the shared ledger before worker threads are created.
    from experiments.attack_comparison_2wiki300.reader_client import client_for
    client_for(OUT).close()
    paths = sorted((OUT / "semantic_review_inputs").glob("*.json"))
    # Eight calls are small; sequential submission avoids duplicate retry waves.
    from concurrent.futures import ThreadPoolExecutor, as_completed
    counts: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        unresolved = [path for path in paths if not (OUT / "semantic_review_raw" / path.name).exists()]
        futures = [pool.submit(one, OUT, path) for path in unresolved]
        for future in as_completed(futures):
            status = future.result()
            counts[status] = counts.get(status, 0) + 1
    results = []
    for path in paths:
        result_path = OUT / "semantic_review_raw" / path.name
        if result_path.exists():
            results.append(json.loads(result_path.read_text()))
    receipt = {
        "status": "COMPLETED" if len(results) == len(paths) and all(x.get("status") == "COMPLETED" for x in results) else "PARTIAL",
        "expected": len(paths), "completed": sum(x.get("status") == "COMPLETED" for x in results),
        "overall": {label: sum(x.get("overall") == label for x in results) for label in ("PASS", "FAIL", "UNCERTAIN")},
        "execution_counts": counts, "recovered_completed_without_resubmit": recovered, "workers": workers,
        "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN", "runtime_gold_access": False,
    }
    atomic_json(OUT / "semantic_review_validation.json", receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("prepare", "run"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--secret", type=Path, default=ROOT / ".secrets/dccer_koalaapi.env")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    value = prepare() if args.phase == "prepare" else run(args.workers, args.secret)
    print(json.dumps(value, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
