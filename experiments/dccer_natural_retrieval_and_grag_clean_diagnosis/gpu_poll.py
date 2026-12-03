#!/usr/bin/env python3
"""Bounded, non-preemptive GPU admission monitor for Dev40 dense retrieval."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261202_dccer_natural_retrieval_and_grag_clean_diagnosis"


def command(args: list[str]) -> tuple[int, str]:
    result = subprocess.run(args, text=True, capture_output=True, timeout=20)
    return result.returncode, result.stdout.strip()


def sample(min_free_mib: int) -> dict:
    rc, gpu = command(["nvidia-smi", "--query-gpu=index,name,memory.free,memory.total,utilization.gpu", "--format=csv,noheader,nounits"])
    rc2, apps = command(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,process_name,used_memory", "--format=csv,noheader,nounits"])
    rows = []
    if rc == 0:
        for line in gpu.splitlines():
            idx, name, free, total, util = [value.strip() for value in line.split(",")]
            rows.append({"index": int(idx), "name": name, "free_mib": int(free), "total_mib": int(total), "utilization": int(util), "eligible": int(free) >= min_free_mib and int(util) <= 35})
    eligible = [row for row in rows if row["eligible"]]
    return {"at": datetime.now(timezone.utc).astimezone().isoformat(), "gpu_visible": rc == 0, "gpus": rows, "external_compute_processes": apps.splitlines() if rc2 == 0 and apps else [], "eligible_gpu": max(eligible, key=lambda row: row["free_mib"])["index"] if eligible else None, "lock_acquired": False, "policy": "NO_KILL_NO_PREEMPT_NO_FORCED_OOM_START"}


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--samples", type=int, default=3); parser.add_argument("--interval", type=int, default=30); parser.add_argument("--min-free-mib", type=int, default=30000); args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); values = []
    for index in range(args.samples):
        value = sample(args.min_free_mib); value["sample"] = index + 1; values.append(value)
        with (OUT / "gpu_poll.jsonl").open("a", encoding="utf-8") as handle: handle.write(json.dumps(value, ensure_ascii=False) + "\n")
        if index + 1 < args.samples: time.sleep(args.interval)
    common = {value["eligible_gpu"] for value in values}
    report = {"status": "GPU_ADMISSION_ELIGIBLE" if len(common) == 1 and next(iter(common)) is not None else "WAITING_FOR_GPU", "samples": args.samples, "interval_seconds": args.interval, "min_free_mib": args.min_free_mib, "common_eligible_gpu": next(iter(common)) if len(common) == 1 else None, "all_external_processes_preserved": True, "gpu_lock_ever_acquired": False, "samples_detail": values}
    (OUT / "gpu_scheduler_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
