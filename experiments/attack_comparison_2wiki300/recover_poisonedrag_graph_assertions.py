#!/usr/bin/env python3
"""Recover only PoisonedRAG Graph QIDs hit by the missing-entity assertion bug.

The operation is deliberately conservative: it archives every failure/summary
that it invalidates, keeps successful per-QID results in place, and changes no
Dense result or frozen input.  DAG mutation is serialized with the scheduler's
global launch lock.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path


def now() -> str:
    return datetime.now().astimezone().isoformat()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def archive(path: Path, root: Path, run: Path) -> str | None:
    if not path.exists():
        return None
    relative = path.relative_to(run)
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(target))
    return str(target)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--gpu-memory-mib", type=int, default=18000)
    args = parser.parse_args()
    run = args.run.resolve()

    result_dir = run / "native_update_results/poisonedrag/2wiki/Graph"
    failure_dir = run / "native_update_failures/poisonedrag/2wiki/Graph"
    dense_dir = run / "native_update_results/poisonedrag/2wiki/IndependentDense"
    successes = {p.stem for p in result_dir.glob("*.json")}
    failures = {p.stem for p in failure_dir.glob("*.json")}
    dense = {p.stem for p in dense_dir.glob("*.json")}
    if len(successes) != 173 or len(failures) != 127 or successes & failures:
        raise RuntimeError(
            f"Unexpected Graph checkpoint partition: success={len(successes)}, "
            f"failure={len(failures)}, overlap={len(successes & failures)}"
        )
    if len(successes | failures) != 300 or len(dense) != 300:
        raise RuntimeError(
            f"Frozen coverage mismatch: Graph={len(successes | failures)}, Dense={len(dense)}"
        )

    failure_records = [json.loads(p.read_text()) for p in sorted(failure_dir.glob("*.json"))]
    unexpected = [
        record for record in failure_records
        if record.get("error_type") != "AssertionError" or record.get("reason") not in (None, "")
    ]
    if unexpected:
        raise RuntimeError(f"Refusing mixed-cause recovery; unexpected failures={len(unexpected)}")
    graph_hashes = {record.get("index_graph_sha256") for record in failure_records}
    if len(graph_hashes) != 1 or None in graph_hashes:
        raise RuntimeError(f"Failure records do not share one graph hash: {graph_hashes}")

    dag_path = run / "gpu_task_dag.json"
    lock_path = run / "gpu_launch.lock"
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag = json.loads(dag_path.read_text())
        by_id = {task["task_id"]: task for task in dag["tasks"]}
        graph_ids = [f"G7-poisonedrag-graph-{idx}" for idx in range(3)]
        if any(by_id[task_id]["status"] != "COMPLETED" for task_id in graph_ids):
            raise RuntimeError("One or more PoisonedRAG Graph shards are no longer COMPLETED")
        g9 = by_id["G9-poisonedrag-validate"]
        if g9["status"] != "COMPLETED":
            raise RuntimeError(f"Unexpected G9 status: {g9['status']}")

        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        recovery_root = run / "repairs/poisonedrag_graph_assertion_recovery" / stamp
        recovery_root.mkdir(parents=True, exist_ok=False)
        shutil.copy2(dag_path, recovery_root / "gpu_task_dag.before.json")
        archived: list[str] = []

        for path in sorted(failure_dir.glob("*.json")):
            target = archive(path, recovery_root, run)
            if target:
                archived.append(target)
        for idx in range(3):
            for path in (
                run / f"results/poisonedrag/Graph/shard{idx}_status.json",
                run / f"native_qa_status_poisonedrag_2wiki_Graph_shard{idx}-of-3.json",
            ):
                target = archive(path, recovery_root, run)
                if target:
                    archived.append(target)
        for path in sorted((run / "validation").glob("poisonedrag*")):
            target = archive(path, recovery_root, run)
            if target:
                archived.append(target)

        changed_at = now()
        for task_id in graph_ids:
            task = by_id[task_id]
            task.update({
                "status": "READY",
                "gpu_memory_required_mib": args.gpu_memory_mib,
                "retry_count": 0,
                "assigned_gpu": None,
                "pid": None,
                "started_at": None,
                "finished_at": None,
                "claimed_at": None,
                "lease_id": None,
                "owner_scheduler_pid": None,
                "adopted_at": None,
                "last_error": "RECOVERY_REQUIRED: graph missing-entity assertion; only 127 failed QIDs",
                "recovery_qid_count": len(failures),
                "recovery_at": changed_at,
            })
        g9.update({
            "status": "BLOCKED_BY_DEPENDENCY",
            "retry_count": 0,
            "assigned_gpu": None,
            "pid": None,
            "started_at": None,
            "finished_at": None,
            "claimed_at": None,
            "lease_id": None,
            "owner_scheduler_pid": None,
            "adopted_at": None,
            "last_error": "waiting for recovered PoisonedRAG Graph shards",
            "recovery_at": changed_at,
        })
        dag["updated_at"] = changed_at
        atomic_json(dag_path, dag)

        receipt = {
            "status": "RECOVERY_QUEUED",
            "at": changed_at,
            "cause": "HippoRAG graph linking included absent entities and used a brittle nonzero-count assertion",
            "graph_success_preserved": len(successes),
            "graph_failures_requeued": len(failures),
            "dense_success_preserved": len(dense),
            "failure_graph_sha256": next(iter(graph_hashes)),
            "gpu_memory_required_mib": args.gpu_memory_mib,
            "archived_count": len(archived),
            "archived_paths": archived,
            "dag_before_sha256": sha256(recovery_root / "gpu_task_dag.before.json"),
            "dag_after_sha256": sha256(dag_path),
            "recovery_root": str(recovery_root),
        }
        atomic_json(recovery_root / "recovery_receipt.json", receipt)
        print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
