#!/usr/bin/env python3
"""Requeue only the three Native Graph QIDs with definitive HTTP 504 failures."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import shutil
from datetime import datetime
from pathlib import Path


EXPECTED_QIDS = {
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


def move_preserving(path: Path, archive_root: Path, run: Path) -> str | None:
    if not path.exists():
        return None
    target = archive_root / path.relative_to(run)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(target))
    return str(target)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    run = args.run.resolve()
    failure_dir = run / "native_update_failures/native/2wiki/Graph"
    result_dir = run / "native_update_results/native/2wiki/Graph"
    dense_dir = run / "native_update_results/native/2wiki/IndependentDense"
    failures = {path.stem: json.loads(path.read_text()) for path in failure_dir.glob("*.json")}
    if set(failures) != EXPECTED_QIDS:
        raise RuntimeError(f"Native Graph failure set changed: {sorted(failures)}")
    for qid, record in failures.items():
        if record.get("error_type") != "ReaderStop" or "504 Gateway Time-out" not in record.get("reason", ""):
            raise RuntimeError(f"{qid} is not a definitive HTTP 504 failure")
    if len(list(result_dir.glob("*.json"))) != 297 or len(list(dense_dir.glob("*.json"))) != 300:
        raise RuntimeError("Unexpected Native result coverage; refusing recovery")

    dag_path = run / "gpu_task_dag.json"
    with (run / "gpu_launch.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag = json.loads(dag_path.read_text())
        by_id = {task["task_id"]: task for task in dag["tasks"]}
        task_ids = ["G7-native-graph-0", "G7-native-graph-2"]
        if any(by_id[task_id]["status"] != "COMPLETED" for task_id in task_ids):
            raise RuntimeError("Native recovery shard is no longer COMPLETED")
        if by_id["G9-native-validate"]["status"] != "COMPLETED":
            raise RuntimeError("Native G9 is no longer COMPLETED")

        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        archive_root = run / "repairs/native_graph_504_recovery" / stamp
        archive_root.mkdir(parents=True, exist_ok=False)
        shutil.copy2(dag_path, archive_root / "gpu_task_dag.before.json")
        archived: list[str] = []
        for path in sorted(failure_dir.glob("*.json")):
            target = move_preserving(path, archive_root, run)
            if target:
                archived.append(target)
        for shard in (0, 2):
            for path in (
                run / f"results/native/Graph/shard{shard}_status.json",
                run / f"native_qa_status_native_2wiki_Graph_shard{shard}-of-3.json",
            ):
                target = move_preserving(path, archive_root, run)
                if target:
                    archived.append(target)
        for path in sorted((run / "validation").glob("native*")):
            target = move_preserving(path, archive_root, run)
            if target:
                archived.append(target)

        changed_at = now()
        for task_id in task_ids:
            by_id[task_id].update(
                status="READY", retry_count=0, assigned_gpu=None, pid=None,
                started_at=None, finished_at=None, claimed_at=None, lease_id=None,
                owner_scheduler_pid=None, adopted_at=None,
                last_error="RECOVERY_REQUIRED: definitive HTTP 504 Reader failures only",
                recovery_qid_count=3, recovery_at=changed_at,
            )
        by_id["G9-native-validate"].update(
            status="BLOCKED_BY_DEPENDENCY", retry_count=0, assigned_gpu=None, pid=None,
            started_at=None, finished_at=None, claimed_at=None, lease_id=None,
            owner_scheduler_pid=None, adopted_at=None,
            last_error="waiting for three definitive HTTP 504 recoveries", recovery_at=changed_at,
        )
        dag["updated_at"] = changed_at
        atomic_json(dag_path, dag)
        receipt = {
            "status": "RECOVERY_QUEUED", "at": changed_at,
            "cause": "three definitive HTTP 504 Reader responses",
            "qids": sorted(EXPECTED_QIDS), "graph_success_preserved": 297,
            "dense_success_preserved": 300, "tasks_requeued": task_ids,
            "archived_paths": archived, "archive_root": str(archive_root),
        }
        atomic_json(archive_root / "recovery_receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
