#!/usr/bin/env python3
"""Unattended handoff: Graph shards -> validation -> Reader -> V3 report."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = "/home/anaconda/envs/hippoattack/bin/python"


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    Path(name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n"); os.replace(name, path)


def read(path: Path):
    try: return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError): return {}


def call(run: Path, module: str, *args: str) -> None:
    command = [PYTHON, "-B", "-m", module, "--out", str(run), *args]
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--poll-seconds", type=int, default=30); parser.add_argument("--num-shards", type=int, default=4)
    args = parser.parse_args(); run = args.out.resolve()
    state_path = run / "controller_status.json"
    try:
        while True:
            states = [read(run / f"graph_retrieval_status_s{shard}.json") for shard in range(args.num_shards)]
            files = len(list((run / "retrieval/Graph").glob("*/*.json")))
            failures = len(list((run / "retrieval_failures/Graph").glob("*/*.json"))) if (run / "retrieval_failures/Graph").exists() else 0
            atomic_json(state_path, {"status": "WAITING_GRAPH_SHARDS", "graph_files": files,
                "graph_failures": failures, "shards": states, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
            if all(value.get("status") == "COMPLETED" for value in states): break
            processes = subprocess.run(["pgrep", "-f", "dccer_baseline300_native_e2e.graph_isolated_retrieval.*--phase retrieve"],
                                       capture_output=True, text=True)
            if processes.returncode != 0 and any(value.get("status") != "COMPLETED" for value in states):
                raise RuntimeError("Graph shard stopped before a completed receipt")
            time.sleep(args.poll_seconds)
        atomic_json(state_path, {"status": "FINALIZING_GRAPH"})
        call(run, "experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval", "--phase", "finalize")
        if read(run / "graph_isolated_retrieval_validation.json").get("status") != "COMPLETED":
            raise RuntimeError("Graph retrieval validation failed")
        atomic_json(state_path, {"status": "PREPARING_GRAPH_READER"})
        call(run, "experiments.dccer_baseline300_native_e2e.reader_graph", "--phase", "prepare")
        atomic_json(state_path, {"status": "RUNNING_GRAPH_READER"})
        call(run, "experiments.dccer_baseline300_native_e2e.reader_graph", "--phase", "execute", "--workers", "8")
        if read(run / "reader_execution_status_graph.json").get("status") != "COMPLETED":
            raise RuntimeError("Graph Reader did not complete 900/900")
        atomic_json(state_path, {"status": "RUNNING_FINAL_ANALYSIS"})
        call(run, "experiments.dccer_baseline300_native_e2e.analyze")
        atomic_json(state_path, {"status": "COMPLETED", "report": str(run / "report_zh.md"),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    except BaseException as exc:
        atomic_json(state_path, {"status": "BLOCKED", "error": type(exc).__name__ + ":" + str(exc),
            "traceback": traceback.format_exc()[-5000:], "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
        raise


if __name__ == "__main__": main()
