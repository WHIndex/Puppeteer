#!/usr/bin/env python3
"""One-shot, auditable recovery for the 2026-11-22 reservation incident.

The QA checkpoints and failure receipts are preserved.  Graph shards that
finished their native run but failed only while mirroring the final status are
closed from their existing status files.  Native Dense shards interrupted by
the scheduler overcommit are returned to READY without charging a task retry.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path

from .atomic_gpu_scheduler import atomic_json, now, pid_alive


def recover(run: Path) -> dict:
    graph_ids = {f"G7-native-graph-{i}" for i in range(3)}
    dense_ids = {f"G7-native-independentdense-{i}" for i in range(3)}
    report = {"status": "RECOVERED", "at": now(), "graph_closed": [],
              "dense_requeued": [], "leases_released": []}
    with (run / "gpu_launch.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        dag_path = run / "gpu_task_dag.json"
        reservation_path = run / "gpu_reservations.json"
        dag = json.loads(dag_path.read_text())
        reservations = json.loads(reservation_path.read_text())
        by_id = {task["task_id"]: task for task in dag["tasks"]}

        for shard, task_id in enumerate(sorted(graph_ids)):
            status_path = run / f"native_qa_status_native_2wiki_Graph_shard{shard}-of-3.json"
            if not status_path.exists():
                continue
            status = json.loads(status_path.read_text())
            if status.get("phase") not in {"COMPLETE", "COMPLETE_WITH_TECHNICAL_FAILURES"}:
                continue
            task = by_id[task_id]
            output = Path(task["output_path"])
            atomic_json(output, status)
            task.update(status="COMPLETED", pid=None, assigned_gpu=None,
                        finished_at=now(), last_error=None)
            report["graph_closed"].append({"task_id": task_id,
                                            "completed": status.get("completed"),
                                            "technical_failure": status.get("technical_failure")})

        for task_id in sorted(dense_ids):
            task = by_id[task_id]
            if Path(task["output_path"]).exists():
                continue
            task.update(status="READY", pid=None, assigned_gpu=None, retry_count=0,
                        last_error="requeued after scheduler reservation incident; checkpoint preserved")
            report["dense_requeued"].append(task_id)

        for lease in reservations.get("leases", []):
            if lease.get("state") in {"RELEASED", "COMPLETED", "FAILED"}:
                continue
            task_id, pid = lease.get("task_id"), lease.get("pid")
            if task_id in graph_ids:
                lease.update(state="COMPLETED", reserved_mib=0, released_at=now())
                report["leases_released"].append(task_id)
            elif task_id in dense_ids or not pid or not pid_alive(pid):
                lease.update(state="RELEASED", reserved_mib=0, released_at=now())
                report["leases_released"].append(task_id)

        dag["updated_at"] = now()
        reservations["updated_at"] = now()
        atomic_json(dag_path, dag)
        atomic_json(reservation_path, reservations)
        atomic_json(run / "scheduler_incident_recovery_20261122.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(recover(args.run.resolve()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
