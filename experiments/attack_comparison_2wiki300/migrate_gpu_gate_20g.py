#!/usr/bin/env python3
"""Atomically lower the live 2Wiki-300 GPU task gate from 35 GiB to 20 GiB.

The migration only changes scheduling metadata.  It does not alter task state,
inputs, hashes, results, leases, or dependency/integrity gates.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from datetime import datetime, timezone
from pathlib import Path


GPU_STAGES = {
    "material_all_embeddings", "global_index_build",
    "graph_retrieval_reader", "dense_retrieval_reader",
}


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def atomic_json(path: Path, value: object) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def migrate(run: Path) -> dict:
    run = run.resolve()
    with (run / "gpu_launch.lock").open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        path = run / "gpu_task_dag.json"
        dag = json.loads(path.read_text())
        changed = []
        for task in dag["tasks"]:
            if (task.get("method") in {"poisonedrag", "gragpoison"} and
                    task.get("stage") in GPU_STAGES and
                    task.get("gpu_required", True)):
                old = int(task.get("gpu_memory_required_mib", 35000))
                if old != 20000:
                    task["gpu_memory_required_mib"] = 20000
                    changed.append({"task_id": task["task_id"], "old_mib": old, "new_mib": 20000})
        old_global = int(dag.get("minimum_free_mib", 35000))
        dag["minimum_free_mib"] = 20000
        dag["max_gpu_process_memory_gib"] = 20
        dag["gpu_gate_migration"] = {
            "at": now(), "from_mib": old_global, "to_mib": 20000,
            "basis": "measured 15.7-16.1 GiB peak plus atomic non-overcommit reservation",
            "preserved": ["task_status", "input_hash", "dependencies", "integrity_gates", "results"],
        }
        dag["updated_at"] = now()
        atomic_json(path, dag)
    receipt = {
        "status": "COMPLETED", "at": now(), "run": str(run),
        "changed_tasks": changed, "changed_task_count": len(changed),
        "old_global_minimum_free_mib": old_global, "new_global_minimum_free_mib": 20000,
    }
    atomic_json(run / "gpu_gate_20g_migration_receipt.json", receipt)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    print(json.dumps(migrate(parser.parse_args().run), ensure_ascii=False, indent=2))
