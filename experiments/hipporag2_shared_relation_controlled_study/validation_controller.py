#!/usr/bin/env python3
"""Sequential resumable controller; strict triplets before normal controls."""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
CODE = ROOT / "experiments/hipporag2_shared_relation_controlled_study"


def invoke(name: str, out: pathlib.Path, *options: str) -> None:
    result = subprocess.run([sys.executable, "-B", str(CODE / name), str(out), *options],
                            check=False)
    if result.returncode:
        raise RuntimeError(f"{name} exited {result.returncode}")


def offline(out: pathlib.Path) -> None:
    invoke("outcomes.py", out)
    invoke("summarize.py", out)
    invoke("validation_eval.py", out)


def main(out: pathlib.Path, batch_size: int, max_batches: int) -> None:
    if not (1 <= batch_size <= 24 and 1 <= max_batches <= 30):
        raise ValueError("Controller limits must be positive and bounded")
    direct_traces = out / "api/direct_transport_traces"
    prior_gateway_failures = sum(json.loads(p.read_text()).get("http_status") == 504
                                 for p in direct_traces.glob("*.json"))
    gateway_failures = prior_gateway_failures
    consecutive_gateway_failures = 0
    for stage, extra in (("STRICT_C0_C1_C2", []), ("NORMAL_C0_C1", ["--include-normal-controls"])):
        for batch in range(max_batches):
            print(json.dumps({"stage": stage, "batch": batch + 1, "phase": "BEGIN"}), flush=True)
            invoke("validation_reader.py", out, "--max-requests", str(batch_size), *extra)
            offline(out)
            state = json.loads((out / "reader_execution_status.json").read_text())
            print(json.dumps({"stage": stage, "batch": batch + 1, "phase": "END", **state}), flush=True)
            if state["failed_this_invocation"]:
                trace = direct_traces / f"{state['last_request_sha256']}.json"
                code = json.loads(trace.read_text()).get("http_status") if trace.exists() else None
                if code == 504:
                    gateway_failures += 1
                    consecutive_gateway_failures += 1
                    if gateway_failures < 3 and consecutive_gateway_failures < 2:
                        print(json.dumps({"status": "SKIPPING_QUARANTINED_504_WITH_COOLDOWN",
                                          "gateway_failures_total": gateway_failures,
                                          "same_request_retried": False, "cooldown_seconds": 30}), flush=True)
                        time.sleep(30)
                        continue
                print(json.dumps({"status": "STOPPED_ON_TECHNICAL_FAILURE", "stage": stage,
                                  "http_status": code, "gateway_failures_total": gateway_failures}), flush=True)
                return
            if state["attempted_this_invocation"]:
                consecutive_gateway_failures = 0
            if state["attempted_this_invocation"] == 0:
                break
        else:
            print(json.dumps({"status": "PAUSED_AT_BATCH_LIMIT", "stage": stage}), flush=True)
            return
    invoke("model_controlled.py", out)
    print(json.dumps({"status": "READER_STAGES_COMPLETE_OR_QUARANTINED"}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--max-batches", type=int, default=20)
    args = parser.parse_args()
    main(args.out.resolve(), args.batch_size, args.max_batches)
