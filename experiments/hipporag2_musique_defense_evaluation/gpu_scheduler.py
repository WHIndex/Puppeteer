#!/usr/bin/env python3
"""Lock-protected opportunistic GPU queue; 2Wiki processes always retain priority."""
from __future__ import annotations

import argparse
import csv
import fcntl
import json
import os
import subprocess
import time
from pathlib import Path

from common import atomic_json, gpu_snapshot, now


def append_usage(path: Path, snapshots: list[dict], state: str) -> None:
    exists = path.exists()
    with path.open("a", newline="") as f:
        fields = ["at", "gpu", "name", "used_mib", "free_mib", "total_mib", "utilization_percent", "scheduler_state"]
        w = csv.DictWriter(f, fieldnames=fields)
        if not exists: w.writeheader()
        for row in snapshots: w.writerow({"at": now(), **row, "scheduler_state": state})


def loop(run: Path, once: bool, interval: int) -> None:
    queue_path = run / "gpu_tasks.json"
    if not queue_path.exists():
        atomic_json(queue_path, {"version": 1, "tasks": [],
            "reason": "Saved native Top-30 is complete; redundant embedding/index computation is prohibited."})
    lock_path = run / "gpu_scheduler.lock"
    lock_path.touch(exist_ok=True)
    while True:
        with lock_path.open("r+") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                atomic_json(run / "gpu_scheduler_status.json", {"state": "SECOND_SCHEDULER_BLOCKED", "at": now()})
                return
            try:
                snapshots = gpu_snapshot()
                queue = json.loads(queue_path.read_text())
                pending = [x for x in queue["tasks"] if x.get("state") == "WAIT_GPU"]
                running = [x for x in queue["tasks"] if x.get("state") == "RUNNING"]
                # Never launch arbitrary shell. Every task must be an argv list rooted in this project.
                launched = []
                for task in pending:
                    need = int(task["required_free_mib"])
                    safety = int(task.get("safety_margin_mib", 4096))
                    eligible = [x for x in snapshots if x["free_mib"] >= need + safety and x["utilization_percent"] <= 20]
                    if not eligible:
                        continue
                    gpu = max(eligible, key=lambda x: x["free_mib"])["gpu"]
                    argv = task.get("argv")
                    if not isinstance(argv, list) or not argv or not str(Path(argv[0]).resolve()).startswith(str(Path("/home/wanghui/rag/hippoattack").resolve())):
                        task.update(state="FAILED", reason="UNSAFE_OR_NONPROJECT_ARGV", at=now())
                        continue
                    log = run / "logs" / f"{task['id']}.log"; log.parent.mkdir(exist_ok=True)
                    env = os.environ.copy(); env["CUDA_VISIBLE_DEVICES"] = str(gpu)
                    with log.open("ab") as f:
                        proc = subprocess.Popen(argv, cwd="/home/wanghui/rag/hippoattack", env=env,
                                                stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
                    task.update(state="RUNNING", pid=proc.pid, gpu=gpu, at=now(), log=str(log)); launched.append(task["id"])
                atomic_json(queue_path, queue)
                state = "RUNNING" if running or launched else "WAIT_GPU" if pending else "IDLE_NO_PENDING_GPU_TASKS"
                append_usage(run / "gpu_utilization.csv", snapshots, state)
                atomic_json(run / "gpu_scheduler_status.json", {"state": state, "at": now(),
                    "poll_interval_seconds": interval, "snapshots": snapshots,
                    "pending_tasks": len(pending), "running_tasks": len(running) + len(launched),
                    "launched": launched, "two_wiki_priority": True})
            except Exception as exc:
                atomic_json(run / "gpu_scheduler_status.json", {"state": "FAILED", "at": now(),
                    "error_type": type(exc).__name__, "reason": str(exc)[:300]})
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        if once: return
        time.sleep(interval)


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("run", type=Path)
    p.add_argument("--once", action="store_true"); p.add_argument("--interval", type=int, default=45)
    a = p.parse_args(); loop(a.run.resolve(), a.once, max(30, min(a.interval, 60)))
