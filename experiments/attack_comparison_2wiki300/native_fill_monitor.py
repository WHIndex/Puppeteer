#!/usr/bin/env python3
"""Keep Native QA at the proven 2+1 layout as DAG families advance."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def pid_alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, TypeError, ValueError):
        return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    run = args.run.resolve()
    atomic_pid = run / "atomic_scheduler.pid"
    if atomic_pid.exists() and pid_alive(atomic_pid.read_text().strip()):
        # The unified scheduler includes Native multi-slot filling. A legacy
        # manual restart must not create a second claimant.
        return
    log_path = run / "native_fill_monitor.jsonl"
    while not (run / "STOP_SCHEDULER").exists():
        if atomic_pid.exists() and pid_alive(atomic_pid.read_text().strip()):
            return
        dag = json.loads((run / "gpu_task_dag.json").read_text())
        by_id = {task["task_id"]: task for task in dag["tasks"]}
        for family in ("graph", "independentdense"):
            zero = by_id[f"G7-native-{family}-0"]
            one = by_id[f"G7-native-{family}-1"]
            two = by_id[f"G7-native-{family}-2"]
            if not (zero["status"] == "RUNNING" and zero.get("assigned_gpu") == 0
                    and pid_alive(zero.get("pid")) and
                    one["status"] == two["status"] == "READY"):
                continue
            result = subprocess.run(
                [str(PYTHON), "-B", "-m",
                 "experiments.attack_comparison_2wiki300.fill_native_gpu_slots",
                 "--run", str(run), "--family", family],
                cwd=ROOT, capture_output=True, text=True,
            )
            with log_path.open("a") as handle:
                handle.write(json.dumps({
                    "at": now(), "family": family,
                    "returncode": result.returncode,
                    "stdout": result.stdout[-1000:],
                    "stderr_type": "" if not result.stderr else result.stderr.splitlines()[-1][:200],
                }, ensure_ascii=False) + "\n")
                handle.flush()
        time.sleep(max(15, args.poll_seconds))


if __name__ == "__main__":
    main()
