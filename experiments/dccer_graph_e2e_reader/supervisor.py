from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from experiments.dccer_graph_e2e_reader.pipeline import GRAPH, ROOT, graph_complete


PYTHON = Path("/home/anaconda/envs/hippoattack/bin/python")


def main() -> None:
    parser = argparse.ArgumentParser(); parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=2); args = parser.parse_args()
    run = args.run.resolve(); run.mkdir(parents=True, exist_ok=True)
    while not graph_complete():
        (run / "supervisor_status.json").write_text(json.dumps({"status": "WAITING_GRAPH_RETRIEVAL", "graph": str(GRAPH)}, indent=2) + "\n")
        time.sleep(60)
    if not (run / "request_freeze.json").exists():
        subprocess.run([str(PYTHON), "-B", "-m", "experiments.dccer_graph_e2e_reader.pipeline", "prepare", "--run", str(run)], cwd=ROOT, check=True)
    procs = [subprocess.Popen([
        str(PYTHON), "-B", "-m", "experiments.dccer_graph_e2e_reader.pipeline", "worker",
        "--run", str(run), "--worker-id", f"graph-e2e-{index}", "--idle-exit", "12",
    ], cwd=ROOT) for index in range(args.workers)]
    (run / "supervisor_status.json").write_text(json.dumps({"status": "RUNNING", "worker_pids": [p.pid for p in procs]}, indent=2) + "\n")
    codes = [process.wait() for process in procs]
    status = "COMPLETED" if all(code == 0 for code in codes) else "FAILED"
    (run / "supervisor_status.json").write_text(json.dumps({"status": status, "exit_codes": codes}, indent=2) + "\n")
    if status != "COMPLETED": raise SystemExit(1)


if __name__ == "__main__":
    main()
