#!/usr/bin/env python3
"""Authorize one bounded retry window for three definitive Native Reader 504s."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


QIDS = {
    "499622360bde11eba7f7acde48001122",
    "7d098c560bda11eba7f7acde48001122",
    "b4254d4c0bda11eba7f7acde48001122",
}


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: object) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    archive = run / "repairs/native_graph_504_recovery" / (stamp + "_authorized_retry")

    with (run / "gpu_launch.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag_path = run / "gpu_task_dag.json"
        dag = json.loads(dag_path.read_text())
        by_id = {task["task_id"]: task for task in dag["tasks"]}
        shard_ids = ["G7-native-graph-0", "G7-native-graph-2"]
        if any(by_id[task_id]["status"] != "FAILED" for task_id in shard_ids):
            raise RuntimeError("Recovery shards are not both in the expected FAILED state")

        db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
        db.row_factory = sqlite3.Row
        marks = ",".join("?" for _ in QIDS)
        rows = db.execute(
            f"select task_id,qid,status,attempts,retry_class,last_error from tasks "
            f"where kind='LLM_UPDATED_READER' and status='READY' and qid in ({marks})",
            tuple(sorted(QIDS)),
        ).fetchall()
        if {row["qid"] for row in rows} != QIDS or len(rows) != 3:
            raise RuntimeError(f"Expected exactly three READY Reader rows, found {len(rows)}")
        if any(row["attempts"] != 3 or "504 Gateway Time-out" not in row["last_error"] for row in rows):
            raise RuntimeError("Reader rows are not the preserved three-attempt definitive 504 records")

        archive.mkdir(parents=True, exist_ok=False)
        shutil.copy2(dag_path, archive / "gpu_task_dag.before.json")
        archived: list[str] = []
        for path in sorted((run / "native_update_failures/native/2wiki/Graph").glob("*.json")):
            target = archive / path.relative_to(run)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target)); archived.append(str(target))
        for shard in (0, 2):
            for path in (
                run / f"results/native/Graph/shard{shard}_status.json",
                run / f"native_qa_status_native_2wiki_Graph_shard{shard}-of-3.json",
            ):
                if path.exists():
                    target = archive / path.relative_to(run)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(path), str(target)); archived.append(str(target))

        changed_at = now()
        db.execute("begin immediate")
        for row in rows:
            db.execute(
                "update tasks set status='PENDING',retry_class=?,next_attempt_at='',updated_at=? "
                "where task_id=? and status='READY' and attempts=3",
                ("AUTHORIZED_DEFINITIVE_HTTP_504_RETRY", changed_at, row["task_id"]),
            )
        db.commit(); db.close()

        for task_id in shard_ids:
            by_id[task_id].update(
                status="READY", retry_count=0, assigned_gpu=None, pid=None,
                started_at=None, finished_at=None, claimed_at=None, lease_id=None,
                owner_scheduler_pid=None, adopted_at=None,
                last_error="AUTHORIZED_RETRY: exact Reader request had definitive HTTP 504",
                recovery_at=changed_at,
            )
        dag["updated_at"] = changed_at
        atomic_json(dag_path, dag)
        receipt = {
            "status": "AUTHORIZED_AND_REQUEUED", "at": changed_at,
            "qids": sorted(QIDS), "ledger_task_ids": sorted(row["task_id"] for row in rows),
            "prior_attempts_preserved": 3, "retry_window": 3,
            "unknown_requests_retried": 0, "shards": shard_ids,
            "archived_paths": archived, "archive_root": str(archive),
        }
        atomic_json(archive / "authorization_receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
