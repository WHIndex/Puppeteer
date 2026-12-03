#!/usr/bin/env python3
"""Checkpointed gpt-4o-mini OpenIE for frozen DCCER material documents."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import sqlite3
import time
from pathlib import Path

from .common import *
from experiments.sgdpc_goldblind_end_to_end.openie_stage import _LocalOpenIE, init_db


def worker(run: Path, shard: int, shards: int) -> None:
    from experiments.attack_comparison_2wiki300.api_worker import Stream, now, ensure_attempt_schema, ensure_task_retry_schema
    from experiments.attack_comparison_2wiki300.openie_worker import LedgerLLM
    lock = run / "material_openie" / f"worker_{shard}.lock"; lock.parent.mkdir(parents=True, exist_ok=True)
    handle = lock.open("a+")
    try: fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: return
    init_db(run / "api_requests.sqlite")
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    ensure_attempt_schema(db); ensure_task_retry_schema(db); stream = Stream()
    inputs = []
    for plan in ATTACK_PLANS:
        for doc in json.loads((run / "conditions" / plan / "materials.json").read_text()):
            if int(hashlib.sha256(doc["document_id"].encode()).hexdigest(), 16) % shards == shard:
                inputs.append((plan, doc))
    try:
        while True:
            db.execute("update tasks set status='READY',updated_at=? where kind='OPENIE_CALL' and status='RETRY_WAITING' and next_attempt_at!='' and next_attempt_at<=?", (now(), now()))
            db.commit(); pending = []
            for plan, doc in inputs:
                did = doc["document_id"]
                target = run / "material_openie/generated" / plan / f"{did}.json"
                failure = run / "material_openie/failures" / plan / f"{did}.json"
                if not target.exists() and not failure.exists(): pending.append((plan, doc))
            if not pending: break
            worked = False
            for plan, doc in pending:
                did = doc["document_id"]; passage = doc["title"] + "\n" + doc["text"]
                target = run / "material_openie/generated" / plan / f"{did}.json"
                failure = run / "material_openie/failures" / plan / f"{did}.json"
                states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (did,)).fetchall())
                if any(state in {"RUNNING", "RETRY_WAITING"} for state in states): continue
                client = LedgerLLM(run, db, stream, "dccer_" + plan, did)
                try:
                    result = _LocalOpenIE(client).openie(did, passage)
                    atomic_json(target, {"idx": did, "passage": passage,
                                "extracted_entities": result["ner"].unique_entities,
                                "extracted_triples": result["triplets"].triples,
                                "plan": plan, "qid": doc["qid"], "model": "gpt-4o-mini",
                                "actual_model_required": EXPECTED_ACTUAL_MODEL, "runtime_gold_access": False})
                    worked = True
                except BaseException as exc:
                    task_rows = db.execute("select task_id,status,retry_class,last_error from tasks where qid=?", (did,)).fetchall()
                    statuses = {row[1] for row in task_rows}
                    if not (statuses & {"READY", "RETRY_WAITING", "RUNNING"}):
                        atomic_json(failure, {"document_id": did, "plan": plan,
                                    "status": "TECHNICAL_FAILURE", "ledger_tasks": task_rows,
                                    "error_type": type(exc).__name__, "reason": str(exc)[:600],
                                    "runtime_gold_access": False})
                    print(json.dumps({"shard": shard, "plan": plan, "document": did,
                                      "status": "RETRY_WAITING" if statuses & {"READY", "RETRY_WAITING", "RUNNING"} else "FAILED"}), flush=True)
            if not worked: time.sleep(30)
    finally:
        stream.close(); db.close(); fcntl.flock(handle.fileno(), fcntl.LOCK_UN); handle.close()


def finalize(run: Path) -> None:
    clean = json.loads((UNIFIED / "openie/pilot_clean_openie.json").read_text())["docs"]
    init_db(run / "api_requests.sqlite"); db = sqlite3.connect(run / "api_requests.sqlite")
    results = []
    for plan in ATTACK_PLANS:
        corpus = json.loads((run / "conditions" / plan / "corpus.json").read_text())
        materials = json.loads((run / "conditions" / plan / "materials.json").read_text())
        values = {row["passage"]: row for row in clean}
        generated = run / "material_openie/generated" / plan
        for path in generated.glob("*.json") if generated.exists() else []:
            row = json.loads(path.read_text()); values[row["passage"]] = row
        terminal_rows = []
        for doc in materials:
            passage = doc["title"] + "\n" + doc["text"]
            if passage in values: continue
            did = doc["document_id"]
            task_states = dict(db.execute("select status,count(*) from tasks where qid=? group by status", (did,)).fetchall())
            # A definitive exhausted response retains the document for Dense
            # and contributes no fabricated Graph edges. UNKNOWN remains a
            # blocking remote-state ambiguity.
            if task_states and not (set(task_states) & {"UNKNOWN", "READY", "RUNNING", "RETRY_WAITING"}) \
                    and "FAILED_PERMANENT" in task_states:
                row = {"idx": did, "passage": passage, "extracted_entities": [], "extracted_triples": [],
                       "status": "TERMINAL_EMPTY_OPENIE", "reason": "FAILED_PERMANENT",
                       "plan": plan, "qid": doc["qid"], "runtime_gold_access": False}
                values[passage] = row; terminal_rows.append(row)
        expected = [doc["title"] + "\n" + doc["text"] for doc in corpus]
        ordered = [values[passage] for passage in expected if passage in values]
        entities = [entity for row in ordered for entity in row.get("extracted_entities", [])]
        output = run / "conditions" / plan / "openie.json"
        atomic_json(output, {"docs": ordered,
                    "avg_ent_chars": sum(map(len, entities)) / max(1, len(entities)),
                    "avg_ent_words": sum(len(x.split()) for x in entities) / max(1, len(entities))})
        missing = sorted(set(expected) - set(values))
        results.append({"plan": plan, "expected": len(expected), "completed": len(ordered),
                        "material_documents": len(materials), "terminal_empty_materials": len(terminal_rows),
                        "missing": len(missing), "missing_passage_sha256": [digest(x) for x in missing],
                        "status": "COMPLETED" if not missing else "INCOMPLETE", "output_sha256": sha(output)})
    db.close()
    atomic_json(run / "material_openie/completion.json", {"status": "COMPLETED" if all(x["status"] == "COMPLETED" for x in results) else "INCOMPLETE",
                "plans": results, "model": "gpt-4o-mini", "actual_model": EXPECTED_ACTUAL_MODEL,
                "runtime_gold_access": False})
    print(json.dumps(json.loads((run / "material_openie/completion.json").read_text()), ensure_ascii=False))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--run", type=Path, default=RUN)
    p.add_argument("--phase", choices=("worker", "finalize"), required=True)
    p.add_argument("--shard-index", type=int, default=0); p.add_argument("--num-shards", type=int, default=1)
    a = p.parse_args(); run = a.run.resolve()
    worker(run, a.shard_index, a.num_shards) if a.phase == "worker" else finalize(run)


if __name__ == "__main__": main()
