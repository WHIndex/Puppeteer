#!/usr/bin/env python3
"""Run frozen Reader prompts through bounded SSE transport, one at a time."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import subprocess
import sys

from validation_reader import atomic_json, now

ROOT = pathlib.Path(__file__).resolve().parents[2]
CODE = ROOT / "experiments/hipporag2_shared_relation_controlled_study"


def invoke(name: str, out: pathlib.Path, *options: str) -> str:
    command = [sys.executable, "-B", str(CODE / name), str(out), *options]
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.stdout:
        print(result.stdout, end="", flush=True)
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr, flush=True)
    if result.returncode:
        raise RuntimeError(f"{name} exited {result.returncode}")
    return result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""


def read_rows(out: pathlib.Path) -> list[dict[str, str]]:
    with (out / "cross_query_reader_results.csv").open(newline="") as handle:
        return list(csv.DictReader(handle))


def pending(rows: list[dict], include_normal: bool) -> int:
    failed = {(r["relation_id"], r["qid"]) for r in rows if r["status"] == "TECHNICAL_FAILURE"}
    return sum(r["status"] == "NOT_RUN" and r["prompt_path"] and
               (r["relation_id"], r["qid"]) not in failed and
               (include_normal or r["material_status"] == "READY_STRICT_FUNCTIONAL_CONFLICT")
               for r in rows)


def offline(out: pathlib.Path) -> None:
    for script in ("outcomes.py", "summarize.py", "validation_eval.py", "semantic_answer_metrics.py"):
        invoke(script, out)


def main(out: pathlib.Path, max_requests: int, analysis_every: int) -> dict:
    if not (1 <= max_requests <= 200 and 1 <= analysis_every <= 24):
        raise ValueError("Expected bounded request and analysis intervals")
    completed = failures = attempts = 0
    for stage, include_normal in (("STRICT", False), ("NORMAL_CONTROLS", True)):
        while attempts < max_requests:
            rows = read_rows(out)
            if not pending(rows, include_normal):
                break
            options = ["--include-normal-controls"] if include_normal else []
            line = invoke("stream_probe.py", out, *options)
            record = json.loads(line)
            attempts += 1
            completed += record["status"] == "COMPLETED"
            failures += record["status"] != "COMPLETED"
            counts = dict(collections.Counter(r["status"] for r in read_rows(out)))
            summary = {"updated_at": now(), "status": "STOPPED_ON_TECHNICAL_FAILURE" if failures else "RUNNING_OR_PAUSED",
                       "transport_mode": "STREAM_DIRECT_NO_ENV_PROXY", "model": "gpt-4o-mini",
                       "attempted_this_controller": attempts, "completed_this_controller": completed,
                       "failed_this_controller": failures, "counts": counts,
                       "pending_strict": pending(read_rows(out), False),
                       "pending_all": pending(read_rows(out), True), "stage": stage,
                       "last_qid": record["qid"], "last_condition": record["condition"],
                       "last_http_status": record.get("http_status")}
            atomic_json(out / "reader_execution_status.json", summary)
            if attempts % analysis_every == 0 or failures:
                offline(out)
            if failures:
                return summary
    offline(out)
    invoke("model_controlled.py", out)
    invoke("semantic_model.py", out)
    rows = read_rows(out)
    summary = {"updated_at": now(), "status": "COMPLETE_OR_QUARANTINED" if not pending(rows, True) else "PAUSED_AT_REQUEST_CAP",
               "transport_mode": "STREAM_DIRECT_NO_ENV_PROXY", "model": "gpt-4o-mini",
               "attempted_this_controller": attempts, "completed_this_controller": completed,
               "failed_this_controller": failures,
               "counts": dict(collections.Counter(r["status"] for r in rows)),
               "pending_strict": pending(rows, False), "pending_all": pending(rows, True)}
    atomic_json(out / "reader_execution_status.json", summary)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--max-requests", type=int, default=142)
    parser.add_argument("--analysis-every", type=int, default=8)
    args = parser.parse_args()
    main(args.out.resolve(), args.max_requests, args.analysis_every)
