#!/usr/bin/env python3
"""Persistent automatic handoff: Dense -> Graph -> frozen offline evaluation."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path


def complete(path: Path) -> bool:
    try:
        return json.loads(path.read_text()).get("status") == "COMPLETED"
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def frozen(path: Path) -> bool:
    try:
        return json.loads(path.read_text()).get("status") == "FROZEN_BEFORE_GOLD_EVALUATION"
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def run(out: Path, phase: str, gpu: str) -> None:
    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = gpu
    command = [sys.executable, "-B", "-m", "experiments.dccer_global_clean_index.retrieve_evaluate",
               "--out", str(out), "--phase", phase]
    code = subprocess.call(command, env=env)
    if code:
        raise SystemExit(f"{phase} failed with exit code {code}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    while not (out / "STOP_REQUESTED").exists():
        if complete(out / "global_embedding_manifest.json") and not frozen(out / "independentdense_trace_manifest.json"):
            run(out, "dense", "1")
        if complete(out / "global_graph_index_manifest.json") and not frozen(out / "graph_trace_manifest.json"):
            run(out, "graph", "1")
        if frozen(out / "independentdense_trace_manifest.json") and frozen(out / "graph_trace_manifest.json"):
            if not complete(out / "global_retrieval_evaluation.json"):
                run(out, "evaluate", "")
            return
        print(json.dumps({"phase": "WAITING_DEPENDENCIES",
                          "dense_vectors": complete(out / "global_embedding_manifest.json"),
                          "dense_traces": frozen(out / "independentdense_trace_manifest.json"),
                          "graph_index": complete(out / "global_graph_index_manifest.json"),
                          "graph_traces": frozen(out / "graph_trace_manifest.json"),
                          "at": time.strftime("%FT%T%z")}), flush=True)
        time.sleep(60)


if __name__ == "__main__":
    main()
