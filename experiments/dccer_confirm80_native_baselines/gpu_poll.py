#!/usr/bin/env python3
"""Non-preemptive GPU availability polling for this experiment run."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_confirm80_and_native_baselines"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def query(command: list[str]) -> tuple[int, str]:
    try:
        result = subprocess.run(command, text=True, capture_output=True, timeout=20)
        return result.returncode, result.stdout.strip()
    except Exception as exc:
        return 1, f"{type(exc).__name__}:{exc}"


def snapshot() -> dict:
    rc, gpu = query(["nvidia-smi", "--query-gpu=index,name,memory.free,memory.total,utilization.gpu", "--format=csv,noheader,nounits"])
    rc2, apps = query(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,process_name,used_memory", "--format=csv,noheader,nounits"])
    visible = rc == 0
    processes = [line for line in apps.splitlines() if line.strip()] if rc2 == 0 else []
    return {"at": now(), "gpu_visible": visible, "gpus": [line for line in gpu.splitlines() if line.strip()] if visible else [], "external_compute_processes": processes, "lock_acquired": False, "status": "WAITING_FOR_GPU_EXTERNAL_PROCESSES" if visible and processes else ("GPU_AVAILABLE_NOT_CLAIMED_NO_GPU_TASK_AUTHORIZED" if visible else "GPU_NOT_VISIBLE"), "policy": "NO_KILL_NO_PREEMPT_NO_OOM_FORCED_START"}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--samples", type=int, default=3); parser.add_argument("--interval", type=int, default=30); args = parser.parse_args()
    out = OUT / "gpu_scheduler"; out.mkdir(parents=True, exist_ok=True); rows = []
    for index in range(args.samples):
        item = snapshot(); item["sample"] = index + 1; rows.append(item)
        with (out / "gpu_poll.jsonl").open("a", encoding="utf-8") as handle: handle.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
        if index + 1 < args.samples: time.sleep(args.interval)
    report = {"samples": len(rows), "interval_seconds": args.interval, "statuses": [row["status"] for row in rows], "gpu_lock_ever_acquired": False, "all_external_processes_preserved": all(bool(row["external_compute_processes"]) for row in rows), "latest": rows[-1], "action": "GPU_DEPENDENT_RETRY_LEFT_RECOVERABLE;_API_READER_TASKS_WERE_NOT_BLOCKED"}
    (OUT / "gpu_scheduler_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
