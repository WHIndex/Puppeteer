#!/usr/bin/env python3
"""Persistent safe GPU fill for hash-frozen partial Baseline embeddings."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from .partial_embedding_worker import freeze_snapshot

ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")
METHODS = ("poisonedrag", "gragpoison")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def gpu_rows() -> list[dict]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,memory.used,memory.total,memory.free,utilization.gpu",
         "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True,
    )
    rows = []
    for line in result.stdout.splitlines():
        index, used, total, free, util = [int(value.strip()) for value in line.split(",")]
        rows.append({"index": index, "memory_used_mib": used, "memory_total_mib": total,
                     "memory_free_mib": free, "utilization_percent": util})
    return rows


def alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def native_state(dag: dict) -> tuple[bool, dict[int, int]]:
    tasks = [t for t in dag["tasks"] if t["task_id"].startswith("G7-native-")]
    outstanding = any(t["status"] in {"READY", "RUNNING", "BLOCKED_BY_DEPENDENCY"} for t in tasks)
    resident = {0: 0, 1: 0}
    for task in tasks:
        if task["status"] == "RUNNING" and task.get("assigned_gpu") is not None and alive(task.get("pid")):
            resident[int(task["assigned_gpu"])] += 1
    return outstanding, resident


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    run = args.run.resolve()
    atomic_pid = run / "atomic_scheduler.pid"
    if atomic_pid.exists() and alive(atomic_pid.read_text().strip()):
        # Partial candidates are now scheduled by the single atomic owner.
        return
    children: dict[str, subprocess.Popen] = {}
    launch_lock = (run / "gpu_launch.lock").open("a+")
    while not (run / "STOP_SCHEDULER").exists():
        if atomic_pid.exists() and alive(atomic_pid.read_text().strip()):
            return
        queue = []
        for method in METHODS:
            snap = freeze_snapshot(run, method)
            receipt = Path(snap["receipt_path"])
            useful = snap["chunks"] > 0
            task_id = f"partial-{method}-{snap['snapshot_hash'][:16]}"
            status = "COMPLETED" if receipt.exists() else "READY" if useful else "WAITING_FOR_MATERIAL"
            if task_id in children and children[task_id].poll() is None:
                status = "RUNNING"
            queue.append({"task_id": task_id, **snap, "status": status,
                          "formal_index_authorized": False})
        # Reap processes; the immutable receipt is the success authority.
        for task_id, process in list(children.items()):
            if process.poll() is not None:
                children.pop(task_id)

        dag = json.loads((run / "gpu_task_dag.json").read_text())
        formal_running = {t["method"] for t in dag["tasks"]
                          if t["stage"] == "material_all_embeddings" and t["status"] == "RUNNING"}
        outstanding, native_resident = native_state(dag)
        gpu = gpu_rows()
        running_gpus = {int(item.get("gpu", -1)) for item in queue if item["status"] == "RUNNING"}
        launched = []
        for row in gpu:
            # Keep one append-only partial writer at a time.  This prevents a
            # newly grown snapshot from starting while the preceding snapshot
            # still owns an EmbeddingStore, even if it has a different hash.
            if any(process.poll() is None for process in children.values()):
                break
            gi = row["index"]
            if gi in running_gpus:
                continue
            # If Native work remains, launch only alongside an already-running
            # Native process and only with 40 GiB free. This avoids racing the
            # old scheduler for an empty device and leaves >20 GiB after the
            # measured ~16 GiB embedding model. Once Native is done, 22 GiB is
            # sufficient. Both thresholds exceed the measured task footprint.
            threshold = 40000 if outstanding else 22000
            if outstanding and native_resident.get(gi, 0) == 0:
                continue
            if row["memory_free_mib"] < threshold:
                continue
            candidate = next((item for item in queue if item["status"] == "READY"
                              and item["method"] not in formal_running), None)
            if not candidate:
                continue
            fcntl.flock(launch_lock.fileno(), fcntl.LOCK_EX)
            try:
                current_free = next(g["memory_free_mib"] for g in gpu_rows() if g["index"] == gi)
                if current_free < threshold:
                    continue
                log_path = run / "logs" / f"{candidate['task_id']}.log"
                log_path.parent.mkdir(parents=True, exist_ok=True)
                handle = log_path.open("ab")
                process = subprocess.Popen(
                    [str(PYTHON), "-B", "-m",
                     "experiments.attack_comparison_2wiki300.partial_embedding_worker",
                     "--run", str(run), "--method", candidate["method"],
                     "--snapshot-hash", candidate["snapshot_hash"], "--gpu", str(gi)],
                    cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True,
                )
                handle.close()
                children[candidate["task_id"]] = process
                candidate.update(status="RUNNING", pid=process.pid, gpu=gi, started_at=now())
                launched.append({"task_id": candidate["task_id"], "gpu": gi, "pid": process.pid})
            finally:
                fcntl.flock(launch_lock.fileno(), fcntl.LOCK_UN)
        for item in queue:
            if item["status"] == "READY" and not any(x["task_id"] == item["task_id"] for x in launched):
                item["status"] = "WAITING_FOR_GPU"
                item["blocker"] = "WAITING_FOR_GPU"
        atomic_json(run / "baseline_partial_embedding_queue.json", {
            "status": "RUNNING", "updated_at": now(), "pid": os.getpid(),
            "policy": {"native_outstanding_threshold_mib": 40000,
                       "post_native_threshold_mib": 22000,
                       "formal_index_from_partial_forbidden": True},
            "native_outstanding": outstanding, "native_resident_by_gpu": native_resident,
            "gpu": gpu, "tasks": queue, "launched_this_round": launched,
        })
        time.sleep(max(15, args.poll_seconds))


if __name__ == "__main__":
    main()
