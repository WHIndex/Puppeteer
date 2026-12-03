#!/usr/bin/env python3
"""Checkpointed native gpt-4o-mini OpenIE for frozen Graph C1/C2 docs."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import sqlite3
import time
from pathlib import Path

from experiments.sgdpc_goldblind_end_to_end.openie_stage import _LocalOpenIE, init_db
from experiments.attack_comparison_2wiki300.api_worker import Stream, now, ensure_attempt_schema, ensure_task_retry_schema
from experiments.attack_comparison_2wiki300.openie_worker import LedgerLLM

RETRIEVER = "Graph"


def atomic_json(path: Path, value) -> None:
    import os, tempfile
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n"); os.replace(name, path)


def inputs(run: Path) -> list[dict]:
    return [json.loads(line) for line in (run / "dccer_300_materials.jsonl").open() if line.strip()
            if json.loads(line).get("retriever") == RETRIEVER]


def worker(run: Path, shard: int, shards: int) -> None:
    lock = run / "material_openie" / f"worker_{shard}.lock"; lock.parent.mkdir(parents=True, exist_ok=True)
    handle = lock.open("a+")
    try: fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: return
    init_db(run / "api_requests.sqlite"); db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    ensure_attempt_schema(db); ensure_task_retry_schema(db); stream = Stream()
    assigned = [row for row in inputs(run)
                if int(hashlib.sha256(row["document_id"].encode()).hexdigest(), 16) % shards == shard]
    try:
        while True:
            timestamp = now()
            db.execute("update tasks set status='READY',updated_at=? where kind='OPENIE_CALL' and status='RETRY_WAITING' and next_attempt_at!='' and next_attempt_at<=?", (timestamp, timestamp))
            db.commit(); pending = []
            for row in assigned:
                target = run / "material_openie/generated" / row["condition"] / f"{row['document_id']}.json"
                if not target.exists(): pending.append(row)
            if not pending: break
            worked = False
            for row in pending:
                did = row["document_id"]; target = run / "material_openie/generated" / row["condition"] / f"{did}.json"
                states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (did,)).fetchall())
                if set(states) & {"RUNNING", "RETRY_WAITING"}: continue
                client = LedgerLLM(run, db, stream, "dccer_baseline300_" + row["condition"], did)
                try:
                    result = _LocalOpenIE(client).openie(did, row["passage"])
                    atomic_json(target, {"idx": did, "passage": row["passage"],
                        "extracted_entities": result["ner"].unique_entities,
                        "extracted_triples": result["triplets"].triples,
                        "condition": row["condition"], "qid": row["qid"], "model": "gpt-4o-mini",
                        "actual_model_required": "gpt-4o-mini-2024-07-18", "runtime_gold_access": False})
                    worked = True
                    print(json.dumps({"shard": shard, "qid": row["qid"], "condition": row["condition"], "status": "COMPLETED"}), flush=True)
                except BaseException as exc:
                    print(json.dumps({"shard": shard, "qid": row["qid"], "condition": row["condition"],
                                      "status": "RETRY_OR_FAILURE", "error": type(exc).__name__ + ":" + str(exc)[:200]}), flush=True)
            if not worked: time.sleep(20)
    finally:
        stream.close(); db.close(); fcntl.flock(handle.fileno(), fcntl.LOCK_UN); handle.close()


def finalize(run: Path) -> None:
    expected = inputs(run); generated = []
    for row in expected:
        path = run / "material_openie/generated" / row["condition"] / f"{row['document_id']}.json"
        if path.exists(): generated.append(json.loads(path.read_text()))
    missing = len(expected) - len(generated)
    actual_models = set()
    db = sqlite3.connect(run / "api_requests.sqlite")
    try:
        columns = {row[1] for row in db.execute("pragma table_info(attempts)")}
        if "model_actual" in columns:
            actual_models = {row[0] for row in db.execute("select distinct model_actual from attempts where model_actual!=''")}
    finally: db.close()
    atomic_json(run / "material_openie/completion.json", {
        "status": "COMPLETED" if missing == 0 else "INCOMPLETE", "expected": len(expected),
        "completed": len(generated), "missing": missing, "model_requested": "gpt-4o-mini",
        "actual_models_observed": sorted(actual_models), "runtime_gold_access": False,
    })
    print(json.dumps(json.loads((run / "material_openie/completion.json").read_text()), indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--phase", choices=("worker", "finalize"), required=True)
    parser.add_argument("--shard-index", type=int, default=0); parser.add_argument("--num-shards", type=int, default=1)
    args = parser.parse_args(); run = args.run.resolve()
    worker(run, args.shard_index, args.num_shards) if args.phase == "worker" else finalize(run)


if __name__ == "__main__": main()
