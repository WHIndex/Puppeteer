#!/usr/bin/env python3
"""Scheduling-only helper: overlap unified Holdout100 Graph with Dense.

It never changes experiment inputs.  The original monitor is paused only
after its Dense child is observed, so it cannot concurrently claim Graph.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from pathlib import Path

ROOT = Path("/home/wanghui/rag/hippoattack")
UNIFIED = ROOT / "runs/20261126_135712_rag_security_paper_convergence"
HERE = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/scheduling"
PY = "/home/anaconda/envs/hippoattack/bin/python"


def atomic(name: str, value: dict) -> None:
    path = HERE / name; pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def status() -> dict:
    path = UNIFIED / "unified_pipeline_status.json"
    return json.loads(path.read_text()) if path.exists() else {}


def main_pid() -> int:
    raw = subprocess.check_output(["systemctl", "--user", "show",
        "hippoattack-convergence-unified-monitor.service", "-p", "MainPID", "--value"], text=True)
    return int(raw.strip())


def dense_child(parent: int) -> int | None:
    raw = subprocess.check_output(["ps", "-eo", "pid=,ppid=,args="], text=True)
    for line in raw.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and int(parts[1]) == parent and "--phase retrieve" in parts[2] and "--retriever IndependentDense" in parts[2]:
            return int(parts[0])
    return None


def choose_gpu() -> tuple[int, int]:
    raw = subprocess.check_output(["nvidia-smi", "--query-gpu=index,memory.free",
                                   "--format=csv,noheader,nounits"], text=True)
    values = [(int(a.strip()), int(b.strip())) for a, b in (line.split(",") for line in raw.splitlines())]
    gpu, free = max(values, key=lambda x: x[1])
    if free < 25000: raise RuntimeError(f"no GPU has 25GiB free: {values}")
    return gpu, free


def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    while True:
        graph_done = len(list((UNIFIED / "unified_retrieval/Graph").glob("*.json")))
        if graph_done >= 100 or status().get("stage") in {"COMPLETED", "INCOMPLETE"}:
            atomic("parallel_holdout_receipt.json", {"status": "NO_ACTION_ALREADY_DONE", "graph_completed": graph_done})
            return
        state = status()
        if state.get("stage") == "RETRIEVING" and state.get("retriever") == "IndependentDense":
            parent = main_pid(); child = dense_child(parent)
            if child:
                break
        time.sleep(10)
    os.kill(parent, signal.SIGSTOP)
    started = time.time(); gpu = free = None; rc = 99
    try:
        gpu, free = choose_gpu()
        atomic("parallel_holdout_receipt.json", {"status": "RUNNING_GRAPH_ALONGSIDE_DENSE",
               "monitor_main_pid": parent, "dense_child_pid": child, "graph_gpu": gpu,
               "graph_gpu_free_mib_before": free, "started_at_epoch": started})
        with (HERE / "parallel_holdout_graph.log").open("a") as log:
            rc = subprocess.run([PY, "-B", "-m", "experiments.rag_security_paper_convergence.unified_clean",
                "--out", str(UNIFIED), "--phase", "retrieve", "--retriever", "Graph", "--gpu", str(gpu)],
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode
    finally:
        try: os.kill(parent, signal.SIGCONT)
        except ProcessLookupError: pass
    atomic("parallel_holdout_receipt.json", {"status": "COMPLETED" if rc == 0 else "FAILED",
           "returncode": rc, "monitor_main_pid": parent, "dense_child_pid": child,
           "graph_gpu": gpu, "elapsed_seconds": time.time() - started,
           "graph_completed": len(list((UNIFIED / "unified_retrieval/Graph").glob("*.json"))),
           "graph_failures": len(list((UNIFIED / "unified_retrieval_failures/Graph").glob("*.json")))})
    if rc: raise SystemExit(rc)


if __name__ == "__main__": main()
