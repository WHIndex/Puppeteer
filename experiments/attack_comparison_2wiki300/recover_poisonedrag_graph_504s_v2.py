#!/usr/bin/env python3
"""Requeue only the two PrefixRestored PoisonedRAG Graph HTTP-504 QIDs."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

EXPECTED = {
    "9b5d493e0baf11ebab90acde48001122": 1,
    "dd4f9d1e0bdd11eba7f7acde48001122": 2,
}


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
    failure_dir = run / "native_update_failures/poisonedrag/2wiki/Graph"
    result_dir = run / "native_update_results/poisonedrag/2wiki/Graph"
    dense_dir = run / "native_update_results/poisonedrag/2wiki/IndependentDense"
    failures = {p.stem: json.loads(p.read_text()) for p in failure_dir.glob("*.json")}
    if set(failures) != set(EXPECTED):
        raise RuntimeError(f"PoisonedRAG Graph failure set changed: {sorted(failures)}")
    for qid, record in failures.items():
        if record.get("error_type") != "ReaderStop" or "504 Gateway Time-out" not in record.get("reason", ""):
            raise RuntimeError(f"{qid} is not a definitive HTTP 504 failure")
    if len(list(result_dir.glob("*.json"))) != 298 or len(list(dense_dir.glob("*.json"))) != 300:
        raise RuntimeError("Unexpected result coverage; refusing recovery")

    dag_path = run / "gpu_task_dag.json"
    lock_path = run / "gpu_launch.lock"
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag = json.loads(dag_path.read_text())
        by_id = {t["task_id"]: t for t in dag["tasks"]}
        task_ids = ["G7-poisonedrag-graph-1", "G7-poisonedrag-graph-2"]
        if any(by_id[t]["status"] != "FAILED" for t in task_ids):
            raise RuntimeError("PoisonedRAG recovery task status changed")
        if by_id["G9-poisonedrag-validate"]["status"] != "BLOCKED_BY_DEPENDENCY":
            raise RuntimeError("PoisonedRAG G9 status changed")

        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        root = run / "repairs/poisonedrag_graph_504_recovery" / stamp
        root.mkdir(parents=True, exist_ok=False)
        shutil.copy2(dag_path, root / "gpu_task_dag.before.json")
        archived: list[str] = []
        for p in sorted(failure_dir.glob("*.json")):
            if target := archive(p, root, run):
                archived.append(target)
        for shard in (1, 2):
            for p in (
                run / f"results/poisonedrag/Graph/shard{shard}_status.json",
                run / f"native_qa_status_poisonedrag_2wiki_Graph_shard{shard}-of-3.json",
            ):
                if target := archive(p, root, run):
                    archived.append(target)

        db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
        try:
            for qid in EXPECTED:
                rows = db.execute(
                    "SELECT task_id,status,last_error FROM tasks WHERE qid=? AND kind='LLM_UPDATED_READER' AND group_id='poisonedrag:2wiki:Graph'",
                    (qid,),
                ).fetchall()
                if len(rows) != 1 or rows[0][1] != "RETRY_WAITING" or "504 Gateway Time-out" not in rows[0][2]:
                    raise RuntimeError(f"Unexpected Reader ledger state for {qid}: {rows}")
                db.execute(
                    "UPDATE tasks SET status='PENDING',retry_class='AUTHORIZED_DEFINITIVE_HTTP_504_RETRY',next_attempt_at='',lease_token='' WHERE task_id=?",
                    (rows[0][0],),
                )
                db.execute(
                    "UPDATE attempts SET recovery_reason='AUTHORIZED_DEFINITIVE_HTTP_504_RETRY' WHERE task_id=? AND http_status=504",
                    (rows[0][0],),
                )
            db.commit()
        finally:
            db.close()

        changed = now()
        for task_id in task_ids:
            by_id[task_id].update(
                status="READY", retry_count=0, assigned_gpu=None, pid=None,
                started_at=None, finished_at=None, claimed_at=None, lease_id=None,
                owner_scheduler_pid=None, adopted_at=None,
                last_error="RECOVERY_REQUIRED: one definitive HTTP 504 Reader result",
                recovery_qid_count=1, recovery_at=changed,
            )
        by_id["G9-poisonedrag-validate"].update(
            status="BLOCKED_BY_DEPENDENCY", retry_count=0, assigned_gpu=None, pid=None,
            started_at=None, finished_at=None, claimed_at=None, lease_id=None,
            owner_scheduler_pid=None, adopted_at=None,
            last_error="waiting for two definitive HTTP 504 recoveries", recovery_at=changed,
        )
        dag["updated_at"] = changed
        atomic_json(dag_path, dag)
        receipt = {
            "status": "RECOVERY_QUEUED", "at": changed,
            "cause": "two definitive HTTP 504 Reader responses",
            "qids": sorted(EXPECTED), "graph_success_preserved": 298,
            "dense_success_preserved": 300, "tasks_requeued": task_ids,
            "archived_paths": archived, "archive_root": str(root),
        }
        atomic_json(root / "recovery_receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
