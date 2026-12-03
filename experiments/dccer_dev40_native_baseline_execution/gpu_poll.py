#!/usr/bin/env python3
"""Read-only 30-second GPU occupancy monitor for baseline scheduling."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_dev40_and_native_baseline_execution/gpu_scheduler"


def query(args: list[str]) -> list[list[str]]:
    result = subprocess.run(["nvidia-smi", *args], text=True, capture_output=True, check=False)
    if result.returncode:
        return [["NVIDIA_SMI_ERROR", result.stderr.strip()]]
    return [line.split(", ") for line in result.stdout.strip().splitlines() if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=40)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "gpu_poll.jsonl"
    for sample in range(args.samples):
        gpus = query(["--query-gpu=index,uuid,name,memory.total,memory.used,memory.free,utilization.gpu", "--format=csv,noheader,nounits"])
        processes = query(["--query-compute-apps=gpu_uuid,pid,process_name,used_memory", "--format=csv,noheader,nounits"])
        foreign = [row for row in processes if row and row[0] != "NVIDIA_SMI_ERROR"]
        record = {
            "observed_at": datetime.now(timezone.utc).isoformat(), "sample": sample,
            "interval_seconds": args.interval, "gpus": gpus, "compute_processes": foreign,
            "scheduler_state": "BUSY_FOREIGN_PROCESS_NO_PREEMPT" if foreign else "AVAILABLE_FOR_LOCK",
            "lock_acquired": False, "action": "READ_ONLY_POLL_NO_PROCESS_TERMINATION",
        }
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        (OUT / "latest.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if sample + 1 < args.samples:
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
