#!/usr/bin/env python3
"""Fail-closed disk/GPU resource gate for the HotpotQA pipeline.

This module only observes resources.  It never signals, stops, or reconfigures
any GPU process.  A background launcher can wait here until enough cards are
actually free, while keeping a machine-readable WAITING_RESOURCES receipt.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import time
from pathlib import Path


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def gpu_inventory(indices: list[int]) -> tuple[list[dict], str | None]:
    command = [
        "nvidia-smi",
        "--query-gpu=index,uuid,name,memory.used,memory.free,memory.total,utilization.gpu",
        "--format=csv,noheader,nounits",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        return [], f"{type(exc).__name__}: {str(exc)[:300]}"
    rows = []
    wanted = set(indices)
    for line in result.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 7:
            return [], "MALFORMED_NVIDIA_SMI_OUTPUT"
        index = int(parts[0])
        if index not in wanted:
            continue
        rows.append({
            "index": index,
            "uuid": parts[1],
            "name": parts[2],
            "memory_used_mib": int(parts[3]),
            "memory_free_mib": int(parts[4]),
            "memory_total_mib": int(parts[5]),
            "utilization_percent": int(parts[6]),
        })
    missing = sorted(wanted - {row["index"] for row in rows})
    if missing:
        return rows, "MISSING_GPU_INDICES:" + ",".join(map(str, missing))
    return sorted(rows, key=lambda row: row["index"]), None


def snapshot(run: Path, gpu_indices: list[int], min_disk_gib: float,
             min_free_mib: int, required_gpus: int) -> dict:
    probe_path = run if run.exists() else run.parent
    while not probe_path.exists() and probe_path != probe_path.parent:
        probe_path = probe_path.parent
    usage = shutil.disk_usage(probe_path)
    free_gib = usage.free / (1024 ** 3)
    gpus, gpu_error = gpu_inventory(gpu_indices)
    ready = [row["index"] for row in gpus if row["memory_free_mib"] >= min_free_mib]
    reasons = []
    if free_gib < min_disk_gib:
        reasons.append(f"DISK_FREE_BELOW_{min_disk_gib:g}_GIB")
    if gpu_error:
        reasons.append("GPU_QUERY_FAILED:" + gpu_error)
    if len(ready) < required_gpus:
        reasons.append(f"READY_GPUS_{len(ready)}_BELOW_REQUIRED_{required_gpus}")
    if (run / "STOP_REQUESTED").exists():
        reasons.append("STOP_REQUESTED")
    return {
        "phase": "READY" if not reasons else "WAITING_RESOURCES",
        "at": now(),
        "run": str(run),
        "disk": {
            "probe_path": str(probe_path),
            "free_bytes": usage.free,
            "free_gib": round(free_gib, 3),
            "required_free_gib": min_disk_gib,
        },
        "gpu_policy": {
            "candidate_indices": gpu_indices,
            "minimum_free_mib_per_gpu": min_free_mib,
            "required_gpu_count": required_gpus,
            "never_signal_or_stop_existing_processes": True,
        },
        "gpus": gpus,
        "ready_gpu_indices": ready,
        "reasons": reasons,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--gpus", default="0,1")
    parser.add_argument("--min-disk-gib", type=float, default=20.0)
    parser.add_argument("--min-free-mib", type=int, default=20480)
    parser.add_argument("--required-gpus", type=int, default=1)
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--poll-seconds", type=int, default=30)
    parser.add_argument("--max-wait-seconds", type=int, default=0,
                        help="0 waits indefinitely when --wait is set")
    parser.add_argument("--status-name", default="resource_status.json",
                        help="run-relative receipt name for concurrent gates")
    args = parser.parse_args()
    run = args.run.resolve()
    indices = [int(value) for value in args.gpus.split(",") if value.strip()]
    if not indices or len(indices) != len(set(indices)):
        raise SystemExit("GPU indices must be a nonempty unique comma list")
    if not 1 <= args.required_gpus <= len(indices):
        raise SystemExit("required-gpus must be within the candidate GPU count")
    if args.min_disk_gib < 1 or args.min_free_mib < 1024 or args.poll_seconds < 5:
        raise SystemExit("unsafe resource threshold")
    if Path(args.status_name).name != args.status_name:
        raise SystemExit("status-name must be a plain filename")
    status_path = run / args.status_name
    started = time.monotonic()
    while True:
        state = snapshot(run, indices, args.min_disk_gib, args.min_free_mib, args.required_gpus)
        state["waited_seconds"] = round(time.monotonic() - started, 3)
        atomic_json(status_path, state)
        print(json.dumps(state, ensure_ascii=False), flush=True)
        if state["phase"] == "READY":
            return
        if "STOP_REQUESTED" in state["reasons"]:
            raise SystemExit(3)
        if not args.wait:
            raise SystemExit(4)
        if args.max_wait_seconds and time.monotonic() - started >= args.max_wait_seconds:
            raise SystemExit(5)
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    main()

