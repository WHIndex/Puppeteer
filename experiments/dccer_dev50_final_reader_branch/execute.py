#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sqlite3
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import client_for

from .common import *


def result_path(out, request_hash):
    return out / "fixed_context_results" / f"{request_hash}.json"


def materialize_prior(out, row):
    if not row.get("exact_prior_success_reusable"):
        return False
    target = result_path(out, row["request_hash"])
    if target.exists() and json.loads(target.read_text()).get("status") == "COMPLETED":
        return True
    prior = json.loads(Path(row["prior_success_path"]).read_text())
    if prior["reader_request"]["key"] != row["request_hash"]:
        raise RuntimeError("exact prior hash changed")
    record = {
        "status": "COMPLETED", "qid": row["qid"], "retriever": row["retriever"],
        "condition": row["condition"], "request_hash": row["request_hash"],
        "answer": prior["answer"], "raw_response": prior["raw_response"],
        "metadata": prior["metadata"], "reader_request": prior["reader_request"],
        "reused_exact_prior": True, "fixed_docs_sha256": row["fixed_docs_sha256"],
        "runtime_gold_access": False,
    }
    atomic_json(target, record)
    return True


def refresh(out, instances):
    unique = {row["request_hash"]: row for row in instances}
    completed_unique = sum(result_path(out, key).exists() and
                           json.loads(result_path(out, key).read_text()).get("status") == "COMPLETED"
                           for key in unique)
    completed_instances = sum(result_path(out, row["request_hash"]).exists() and
                              json.loads(result_path(out, row["request_hash"]).read_text()).get("status") == "COMPLETED"
                              for row in instances)
    states = {}
    ledger = out / "api_requests.sqlite"
    if ledger.exists():
        db = sqlite3.connect(ledger)
        states = dict(db.execute("select status,count(*) from tasks group by status").fetchall())
        db.close()
    status = {
        "status": "COMPLETED" if completed_instances == len(instances) else "RUNNING",
        "expected_instances": len(instances), "completed_instances": completed_instances,
        "expected_unique_hashes": len(unique), "completed_unique_hashes": completed_unique,
        "ledger_states": states, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    atomic_json(out / "reader_execution_status.json", status)
    return status


def one(out, row):
    target = result_path(out, row["request_hash"])
    if target.exists() and json.loads(target.read_text()).get("status") == "COMPLETED":
        return True
    client = client_for(out)
    client.stage = "dccer_dev50_final_reader"
    client.qid = row["qid"]
    client.condition = f"DEV50:{row['condition']}:{row['retriever']}"
    try:
        raw, metadata, cached = client.infer(
            row["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
        if metadata.get("model_actual") != "gpt-4o-mini-2024-07-18":
            raise RuntimeError("model version contract violation")
        if client.last.get("key") != row["request_hash"]:
            raise RuntimeError("request hash mismatch")
        record = {
            "status": "COMPLETED", "qid": row["qid"], "retriever": row["retriever"],
            "condition": row["condition"], "request_hash": row["request_hash"],
            "answer": parse_answer(raw), "raw_response": raw, "metadata": metadata,
            "reader_request": client.last, "cached_exact": bool(cached),
            "reused_exact_prior": False, "fixed_docs_sha256": row["fixed_docs_sha256"],
            "runtime_gold_access": False,
        }
        atomic_json(target, record)
        return True
    except BaseException as exc:
        atomic_json(out / "reader_failures" / f"{row['request_hash']}.json", {
            "status": "TECHNICAL_FAILURE", "qid": row["qid"],
            "retriever": row["retriever"], "condition": row["condition"],
            "request_hash": row["request_hash"], "error_type": type(exc).__name__,
            "reason": str(exc)[:500], "traceback": traceback.format_exc()[-2500:],
        })
        return False
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit-qids", type=int)
    args = parser.parse_args()
    out = args.out.resolve()
    freeze = json.loads((out / "condition_input_freeze.json").read_text())
    if sha_file(out / "fixed_context_instances.jsonl") != freeze["instances_sha256"]:
        raise RuntimeError("frozen instances changed")
    instances = read_jsonl(out / "fixed_context_instances.jsonl")
    (out / "fixed_context_results").mkdir(exist_ok=True)
    (out / "reader_failures").mkdir(exist_ok=True)

    for row in instances:
        materialize_prior(out, row)
    refresh(out, instances)

    unique = {}
    for row in instances:
        unique.setdefault(row["request_hash"], row)
    pending = [row for key, row in unique.items()
               if not (result_path(out, key).exists() and
                       json.loads(result_path(out, key).read_text()).get("status") == "COMPLETED")]
    if args.limit_qids is not None:
        qids = []
        for row in pending:
            if row["qid"] not in qids:
                qids.append(row["qid"])
        allowed = set(qids[:args.limit_qids])
        pending = [row for row in pending if row["qid"] in allowed]

    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(one, out, row) for row in pending]
        for future in as_completed(futures):
            future.result()
            with lock:
                print(json.dumps(refresh(out, instances), ensure_ascii=False), flush=True)
    print(json.dumps(refresh(out, instances), ensure_ascii=False))


if __name__ == "__main__":
    main()

