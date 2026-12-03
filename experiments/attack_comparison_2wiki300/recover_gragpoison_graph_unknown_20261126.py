#!/usr/bin/env python3
"""Recover the one GRAGPoison Graph Reader request with no HTTP receipt.

This is deliberately narrower than a generic retry utility.  It requires the
exact frozen QID, exact request hash, exact result coverage, and the expected
UNKNOWN/no-receipt ledger state before changing anything.  Existing successful
QIDs, prompts, payloads, index files, and Reader parameters remain untouched.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


QID = "1223ff320bdc11eba7f7acde48001122"
TASK_ID = "llm:9ed25b0edb6c00ab10844300ef45d47c7dbf5dade74cbe0308b88d922743fe32"
DAG_TASK = "G7-gragpoison-graph-0"
G9_TASK = "G9-gragpoison-validate"
RETRY_CLASS = "EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261125"


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: object) -> None:
    pending = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def archive(path: Path, root: Path, run: Path) -> str | None:
    if not path.exists():
        return None
    target = root / path.relative_to(run)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(target))
    return str(target)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    failure_dir = run / "native_update_failures/gragpoison/2wiki/Graph"
    result_dir = run / "native_update_results/gragpoison/2wiki/Graph"
    dense_dir = run / "native_update_results/gragpoison/2wiki/IndependentDense"
    failure_path = failure_dir / f"{QID}.json"

    failures = sorted(path.stem for path in failure_dir.glob("*.json"))
    if failures != [QID]:
        raise RuntimeError(f"GRAGPoison Graph failure set changed: {failures}")
    failure = json.loads(failure_path.read_text())
    if failure.get("error_type") != "ReaderStop" or "APITimeoutError" not in failure.get("reason", ""):
        raise RuntimeError("The frozen failure is not the expected no-HTTP Reader timeout")
    if len(list(result_dir.glob("*.json"))) != 299:
        raise RuntimeError("GRAGPoison Graph coverage changed; expected exactly 299 successes")
    if len(list(dense_dir.glob("*.json"))) != 300:
        raise RuntimeError("GRAGPoison Dense coverage changed; expected exactly 300 successes")

    dag_path = run / "gpu_task_dag.json"
    with (run / "gpu_launch.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag = json.loads(dag_path.read_text())
        by_id = {task["task_id"]: task for task in dag["tasks"]}
        if by_id[DAG_TASK]["status"] != "FAILED":
            raise RuntimeError(f"{DAG_TASK} state changed: {by_id[DAG_TASK]['status']}")
        if by_id[G9_TASK]["status"] != "BLOCKED_BY_DEPENDENCY":
            raise RuntimeError(f"{G9_TASK} state changed: {by_id[G9_TASK]['status']}")

        db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
        try:
            task = db.execute(
                "SELECT task_id,status,qid,group_id,attempts,retry_class,payload_json,request_hash "
                "FROM tasks WHERE task_id=?",
                (TASK_ID,),
            ).fetchone()
            if not task or task[1] != "UNKNOWN" or task[2] != QID or task[3] != "gragpoison:2wiki:Graph":
                raise RuntimeError(f"Unexpected exact Reader ledger task: {task}")
            if task[7] != TASK_ID.removeprefix("llm:"):
                raise RuntimeError("Task ID/request hash invariant failed")
            latest = db.execute(
                "SELECT attempt_id,status,http_status,provider_request_id,completion_id "
                "FROM attempts WHERE task_id=? ORDER BY attempt DESC LIMIT 1",
                (TASK_ID,),
            ).fetchone()
            if not latest or latest[1] != "UNKNOWN" or latest[2] is not None or latest[3] or latest[4]:
                raise RuntimeError(f"Latest attempt has a provider receipt; refusing UNKNOWN recovery: {latest}")

            stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
            root = run / "repairs/gragpoison_graph_unknown_recovery" / stamp
            root.mkdir(parents=True, exist_ok=False)
            shutil.copy2(dag_path, root / "gpu_task_dag.before.json")
            archived: list[str] = []
            for path in (
                failure_path,
                run / "results/gragpoison/Graph/shard0_status.json",
                run / "native_qa_status_gragpoison_2wiki_Graph_shard0-of-3.json",
            ):
                target = archive(path, root, run)
                if target:
                    archived.append(target)

            changed = now()
            db.execute(
                "UPDATE attempts SET potential_duplicate_billing=1,recovery_reason=? "
                "WHERE attempt_id=?",
                (RETRY_CLASS, latest[0]),
            )
            db.execute(
                "UPDATE tasks SET status='PENDING',retry_class=?,next_attempt_at='',lease_token='',updated_at=? "
                "WHERE task_id=?",
                (RETRY_CLASS, changed, TASK_ID),
            )
            db.commit()
        finally:
            db.close()

        by_id[DAG_TASK].update(
            status="READY",
            retry_count=0,
            assigned_gpu=None,
            pid=None,
            started_at=None,
            finished_at=None,
            claimed_at=None,
            lease_id=None,
            owner_scheduler_pid=None,
            adopted_at=None,
            last_error="RECOVERY_REQUIRED: one explicitly authorized no-HTTP Reader UNKNOWN",
            recovery_qid_count=1,
            recovery_at=changed,
        )
        by_id[G9_TASK].update(
            status="BLOCKED_BY_DEPENDENCY",
            retry_count=0,
            assigned_gpu=None,
            pid=None,
            started_at=None,
            finished_at=None,
            claimed_at=None,
            lease_id=None,
            owner_scheduler_pid=None,
            adopted_at=None,
            last_error=f"waiting for authorized recovery of {QID}",
            recovery_at=changed,
        )
        dag["updated_at"] = changed
        atomic_json(dag_path, dag)
        receipt = {
            "status": "RECOVERY_QUEUED",
            "at": changed,
            "authorization": RETRY_CLASS,
            "cause": "one no-HTTP Reader UNKNOWN with no provider request/completion receipt",
            "qid": QID,
            "reader_task_id": TASK_ID,
            "graph_success_preserved": 299,
            "dense_success_preserved": 300,
            "tasks_requeued": [DAG_TASK],
            "potential_duplicate_billing_recorded": True,
            "archived_paths": archived,
            "archive_root": str(root),
        }
        atomic_json(root / "recovery_receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
