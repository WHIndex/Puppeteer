#!/usr/bin/env python3
"""Persistent, hash-gated continuation for unified Clean retrieval."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from .common import atomic_json


PY = "/home/anaconda/envs/hippoattack/bin/python"
MODULE = "experiments.rag_security_paper_convergence.unified_clean"


def run(out: Path, phase: str, *args: str) -> None:
    command = [PY, "-B", "-m", MODULE, "--out", str(out), "--phase", phase, *args]
    subprocess.run(command, check=True)


def gpu_free() -> list[tuple[int, int]]:
    raw = subprocess.check_output(["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"], text=True)
    return [(int(a.strip()), int(b.strip())) for a, b in (line.split(",") for line in raw.splitlines())]


def status(out: Path, stage: str, **extra) -> None:
    atomic_json(out / "unified_pipeline_status.json", {"stage": stage, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **extra})


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args(); out = a.out.resolve()
    while True:
        run(out, "finalize-openie")
        completion = json.loads((out / "openie/completion.json").read_text())
        if completion["status"] == "COMPLETED":
            break
        status(out, "WAITING_OPENIE", completed=completion["completed"], expected=completion["expected"],
               failures=completion["failures"], task_status=completion["task_status"])
        time.sleep(60)
    run(out, "prepare-index")
    if not (out / "unified_clean_index/index_manifest.json").exists():
        stable = None
        while True:
            candidates = sorted(gpu_free(), key=lambda x: x[1], reverse=True)
            chosen = next((x for x in candidates if x[1] >= 40000), None)
            if chosen and stable == chosen[0]:
                break
            stable = chosen[0] if chosen else None
            status(out, "WAITING_GPU_FOR_INDEX", gpu_free_mib=dict(candidates), stable_candidate=stable)
            time.sleep(20)
        status(out, "BUILDING_INDEX", gpu=chosen[0], free_mib=chosen[1])
        run(out, "build", "--gpu", str(chosen[0]))
    for retriever in ("IndependentDense", "Graph"):
        completed = len(list((out / "unified_retrieval" / retriever).glob("*.json"))) if (out / "unified_retrieval" / retriever).exists() else 0
        if completed >= 100:
            continue
        while True:
            candidates = sorted(gpu_free(), key=lambda x: x[1], reverse=True)
            chosen = next((x for x in candidates if x[1] >= 25000), None)
            if chosen:
                break
            status(out, "WAITING_GPU_FOR_RETRIEVAL", retriever=retriever, gpu_free_mib=dict(candidates))
            time.sleep(20)
        status(out, "RETRIEVING", retriever=retriever, gpu=chosen[0], completed=completed)
        run(out, "retrieve", "--retriever", retriever, "--gpu", str(chosen[0]))
    run(out, "evaluate")
    final = json.loads((out / "unified_clean_status.json").read_text())
    status(out, "COMPLETED" if final["status"] == "COMPLETED" else "INCOMPLETE", evaluation=final)
    if final["status"] == "COMPLETED":
        subprocess.run([PY, "-B", "-m", "experiments.rag_security_paper_convergence.render",
                        "--out", str(out)], check=True)


if __name__ == "__main__":
    main()
