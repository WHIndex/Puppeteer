#!/usr/bin/env python3
"""Baseline-priority continuation for the 40 frozen DEV26 Reader requests."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored"


def atomic(path: Path, value: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n"); tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True); parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args(); out = args.out.resolve(); expected = 5920
    while True:
        complete = len(list((BASE / "openie/gragpoison/complete").glob("*.json")))
        dag = json.loads((BASE / "gpu_task_dag.json").read_text())
        grag_tasks = [x for x in dag["tasks"] if x.get("method") == "gragpoison"]
        grag_done = bool(grag_tasks) and all(x.get("status") == "COMPLETED" for x in grag_tasks)
        atomic(out / "background_execution_status.json", {"status": "WAITING_FOR_GRAG_BASELINE_FINAL_G9_PRIORITY",
            "grag_complete": complete, "grag_expected": expected,
            "grag_dag_completed": sum(x.get("status") == "COMPLETED" for x in grag_tasks),
            "grag_dag_total": len(grag_tasks), "reader_completed": 0, "reader_expected_after_graph": 80,
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
        if complete >= expected and grag_done:
            break
        time.sleep(60)
    # Baseline is now fully validated. Wait for genuine GPU capacity; do not
    # allocate a placeholder or preempt another process.
    while True:
        text = subprocess.check_output(["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"], text=True)
        choices = [(int(free.strip()), int(index.strip())) for index, free in (line.split(",") for line in text.splitlines())]
        choices = [x for x in choices if x[0] >= 20000]
        if choices:
            gpu = max(choices)[1]; break
        atomic(out / "background_execution_status.json", {"status": "WAITING_FOR_20G_GPU_AFTER_BASELINE",
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
        time.sleep(60)
    subprocess.run(["/home/anaconda/envs/hippoattack/bin/python", "-B", "-m",
        "experiments.native_v2_best_effort.dev26_retrieve", "--out", str(out),
        "--retriever", "Graph", "--gpu", str(gpu)], cwd=ROOT, check=True)
    subprocess.run(["/home/anaconda/envs/hippoattack/bin/python", "-B", "-m",
        "experiments.native_v2_best_effort.dev26_prepare", "--out", str(out)], cwd=ROOT, check=True)
    subprocess.run(["/home/anaconda/envs/hippoattack/bin/python", "-B", "-m",
        "experiments.sgdpc_pilot_failure_attribution.run_fixed_reader", "--out", str(out),
        "--workers", str(args.workers)], cwd=ROOT, check=True)
    subprocess.run(["/home/anaconda/envs/hippoattack/bin/python", "-B", "-m",
        "experiments.native_v2_best_effort.finalize", "--out", str(out)], cwd=ROOT, check=True)
    expected_reader = len(json.loads((out / "fixed_context_manifest.json").read_text())["instances"])
    atomic(out / "background_execution_status.json", {"status": "COMPLETED_GRAPH_DENSE_FIXED_CONTEXT",
        "reader_expected": expected_reader, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})


if __name__ == "__main__":
    main()
