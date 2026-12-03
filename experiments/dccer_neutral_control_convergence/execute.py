#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, sqlite3, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

from experiments.attack_comparison_2wiki300.reader_client import client_for
from .common import *


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=2); args = ap.parse_args()
    frozen = json.loads((RUN / "neutral_control_input_contract.json").read_text())
    contexts = read_jsonl(RUN / "neutral_reader_contexts_frozen.jsonl")
    if sha_file(RUN / "neutral_reader_contexts_frozen.jsonl") != frozen["hashes"]["neutral_contexts"]:
        raise RuntimeError("neutral contexts changed after freeze")
    ledger = RUN / "api_requests.sqlite"
    if ledger.exists():
        db = sqlite3.connect(ledger)
        for task_id, attempt in db.execute("select task_id,attempt from attempts where status='INTENT'").fetchall():
            db.execute("update attempts set status='UNKNOWN',finished_at=datetime('now'),error_type='INTERRUPTED_NO_SETTLEMENT' where task_id=? and attempt=?", (task_id, attempt))
            db.execute("update tasks set status='UNKNOWN',last_error='INTERRUPTED_NO_SETTLEMENT_NO_AUTORETRY' where task_id=?", (task_id,))
        db.commit(); db.close()
    out = RUN / "neutral_reader_results"; fail = RUN / "neutral_reader_failures"
    out.mkdir(exist_ok=True); fail.mkdir(exist_ok=True)
    unique = {x["request_hash"]: x for x in contexts}
    pending = [x for h, x in unique.items() if not (out / f"{h}.json").exists()]
    lock = threading.Lock()

    def status():
        completed_unique = sum((out / f"{h}.json").exists() for h in unique)
        completed_instances = sum((out / f"{x['request_hash']}.json").exists() for x in contexts)
        terminal_failures = sum(not (out / f"{p.stem}.json").exists() for p in fail.glob("*.json"))
        obj = {"status": "COMPLETED" if completed_instances == 60 else "RUNNING",
               "expected_instances": 60, "completed_instances": completed_instances,
               "expected_unique_hashes": len(unique), "completed_unique_hashes": completed_unique,
               "current_failure_records": terminal_failures, "updated_at": time.time()}
        atomic_json(RUN / "execution_status.json", obj); return obj

    def one(c):
        client = client_for(RUN); client.stage = "dccer_neutral_reader"; client.qid = c["qid"]
        client.condition = f"DCCER:C1-neutral:{c['retriever']}"
        try:
            raw, meta, cached = client.infer(c["messages"], model="gpt-4o-mini", temperature=0, max_completion_tokens=8192)
            if meta.get("model_actual") != "gpt-4o-mini-2024-07-18":
                raise RuntimeError("model version contract violation")
            row = {"status": "COMPLETED", "qid": c["qid"], "retriever_representative": c["retriever"],
                   "condition": "C1-neutral", "request_hash": c["request_hash"], "answer": parse_answer(raw),
                   "raw_response": raw, "metadata": meta, "reader_request": client.last,
                   "cached_exact": cached, "runtime_gold_access": False}
            atomic_json(out / f"{c['request_hash']}.json", row)
        except BaseException as e:
            atomic_json(fail / f"{c['request_hash']}.json", {
                "status": "TECHNICAL_FAILURE", "qid": c["qid"], "request_hash": c["request_hash"],
                "error_type": type(e).__name__, "reason": str(e)[:500], "traceback": traceback.format_exc()[-2500:],
            })
        finally:
            client.close()
        with lock:
            print(json.dumps(status()), flush=True)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        fs = [pool.submit(one, x) for x in pending]
        for f in as_completed(fs): f.result()
    print(json.dumps(status()))


if __name__ == "__main__":
    main()
