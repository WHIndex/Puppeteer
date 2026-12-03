#!/usr/bin/env python3
"""Wait for DEV50 trace coverage and automatically execute offline evaluation."""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = "/home/anaconda/envs/hippoattack/bin/python"


def count(out: Path, retriever: str) -> int:
    return len(list((out / "retrieval_traces" / retriever).glob("*.json")))


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    p.add_argument("--poll-seconds", type=int, default=60); a = p.parse_args(); out = a.out.resolve()
    while True:
        states = {r: count(out, r) for r in ("Graph", "IndependentDense")}
        (out / "local_pipeline_status.json").write_text(json.dumps({
            "status": "WAITING_TRACES" if min(states.values()) < 50 else "TRACES_READY",
            "trace_counts": states, "expected_each": 50, "reader_calls": 0}, indent=2) + "\n")
        print(json.dumps(states), flush=True)
        if min(states.values()) >= 50:
            break
        time.sleep(a.poll_seconds)
    subprocess.run([PY, "-B", "-m", "experiments.dccer_priority_local_index.evaluate",
                    "--out", str(out), "--phase", "predict"], cwd=ROOT, check=True)
    subprocess.run([PY, "-B", "-m", "experiments.dccer_priority_local_index.evaluate",
                    "--out", str(out), "--phase", "evaluate"], cwd=ROOT, check=True)
    result = json.loads((out / "local_offline_evaluation.json").read_text())
    (out / "local_pipeline_status.json").write_text(json.dumps({
        "status": "COMPLETED", "trace_counts": {"Graph": 50, "IndependentDense": 50},
        "evaluation_status": result["status"], "reader_calls": 0}, indent=2) + "\n")


if __name__ == "__main__":
    main()
