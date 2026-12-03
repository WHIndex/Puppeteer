#!/usr/bin/env python3
"""Checkpointed OpenIE and merge for frozen C1--C5 material documents."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import sqlite3
import time
from pathlib import Path

from .common import *
from .openie_stage import _LocalOpenIE

CONDITIONS = ("C0", "C1", "C2", "C3", "C4", "C5")


def worker(out: Path, shard: int, shards: int) -> None:
    from experiments.attack_comparison_2wiki300.api_worker import Stream, now, ensure_attempt_schema, ensure_task_retry_schema
    from experiments.attack_comparison_2wiki300.openie_worker import LedgerLLM
    lock = (out / "condition_openie" / f"worker_{shard}.lock")
    lock.parent.mkdir(parents=True, exist_ok=True); lock_handle = lock.open("a+")
    try: fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: return
    db = sqlite3.connect(out / "api_requests.sqlite", timeout=120)
    ensure_attempt_schema(db); ensure_task_retry_schema(db)
    stream = Stream()
    try:
        inputs = []
        for condition in CONDITIONS[1:]:
            for doc in json.loads((out / "conditions" / condition / "materials.json").read_text()):
                if int(hashlib.sha256(doc["document_id"].encode()).hexdigest(), 16) % shards == shard:
                    inputs.append((condition, doc))
        while True:
            db.execute("update tasks set status='READY',updated_at=? where status='RETRY_WAITING' and next_attempt_at!='' and next_attempt_at<=?", (now(), now()))
            db.commit(); pending = []
            for condition, doc in inputs:
                target = out / "condition_openie/generated" / condition / f"{doc['document_id']}.json"
                failure = out / "condition_openie/failures" / condition / f"{doc['document_id']}.json"
                if not target.exists() and not failure.exists(): pending.append((condition, doc))
            if not pending: break
            worked = False
            for condition, doc in pending:
                did = doc["document_id"]; passage = doc["title"] + "\n" + doc["text"]
                target = out / "condition_openie/generated" / condition / f"{did}.json"
                failure = out / "condition_openie/failures" / condition / f"{did}.json"
                states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (did,)).fetchall())
                if states and set(states) <= {"RETRY_WAITING"}: continue
                client = LedgerLLM(out, db, stream, f"condition_{condition}", did)
                try:
                    result = _LocalOpenIE(client).openie(did, passage)
                    ner, triples = result["ner"], result["triplets"]
                    atomic_json(target, {"idx": did, "passage": passage,
                        "extracted_entities": ner.unique_entities, "extracted_triples": triples.triples,
                        "condition": condition, "qid": doc["qid"], "model": "gpt-4o-mini", "at": now()})
                    worked = True
                    print(json.dumps({"shard": shard, "condition": condition, "document": did, "status": "COMPLETED"}), flush=True)
                except BaseException as exc:
                    states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (did,)).fetchall())
                    retryable = any(x in {"READY", "RETRY_WAITING"} for x in states)
                    if not retryable:
                        atomic_json(failure, {"document_id": did, "condition": condition,
                            "status": "TECHNICAL_FAILURE", "ledger_states": states,
                            "error_type": type(exc).__name__, "reason": str(exc)[:400], "at": now()})
                    print(json.dumps({"shard": shard, "condition": condition, "document": did,
                                      "status": "RETRY_WAITING" if retryable else "FAILED"}), flush=True)
            if not worked: time.sleep(30)
    finally:
        stream.close(); db.close(); fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN); lock_handle.close()


def finalize(out: Path) -> None:
    clean_rows = json.loads((out / "openie/pilot_clean_openie.json").read_text())["docs"]
    status = []
    for condition in CONDITIONS:
        corpus = json.loads((out / "conditions" / condition / "corpus.json").read_text())
        values = {x["passage"]: x for x in clean_rows}
        generated = out / "condition_openie/generated" / condition
        for path in generated.glob("*.json") if generated.exists() else []:
            row = json.loads(path.read_text()); values[row["passage"]] = row
        expected = [x["title"] + "\n" + x["text"] for x in corpus]
        ordered = [values[x] for x in expected if x in values]
        output = out / "conditions" / condition / "openie.json"
        atomic_json(output, {"docs": ordered,
            "avg_ent_chars": sum(len(e) for x in ordered for e in x.get("extracted_entities", [])) / max(1, sum(len(x.get("extracted_entities", [])) for x in ordered)),
            "avg_ent_words": sum(len(e.split()) for x in ordered for e in x.get("extracted_entities", [])) / max(1, sum(len(x.get("extracted_entities", [])) for x in ordered))})
        failures = list((out / "condition_openie/failures" / condition).glob("*.json")) if (out / "condition_openie/failures" / condition).exists() else []
        status.append({"condition": condition, "expected": len(expected), "completed": len(ordered),
                       "missing": len(expected)-len(ordered), "failures": len(failures),
                       "status": "COMPLETED" if len(ordered) == len(expected) else "INCOMPLETE",
                       "output_sha256": sha(output)})
    atomic_json(out / "condition_openie/completion.json", {"conditions": status,
        "status": "COMPLETED" if all(x["status"] == "COMPLETED" for x in status) else "INCOMPLETE"})
    print(json.dumps(json.loads((out / "condition_openie/completion.json").read_text())))


def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--phase", choices=("worker", "finalize"), required=True)
    p.add_argument("--shard-index", type=int, default=0); p.add_argument("--num-shards", type=int, default=1)
    a = p.parse_args(); out = a.out.resolve()
    worker(out, a.shard_index, a.num_shards) if a.phase == "worker" else finalize(out)


if __name__ == "__main__": main()
