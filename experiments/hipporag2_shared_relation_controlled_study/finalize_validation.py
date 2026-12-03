#!/usr/bin/env python3
"""Regenerate every offline result from immutable Reader checkpoints/results.

Run only after the Reader controller reaches a terminal state. This script
never makes a model request and refuses a still-running study by default.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

CODE = pathlib.Path(__file__).resolve().parent
ORDER = (
    "outcomes.py", "summarize.py", "validation_eval.py", "adoption_impact_table.py",
    "semantic_answer_metrics.py", "model_controlled.py", "semantic_model.py",
    "model_label_audit.py", "plot_validation.py", "summarize_api_usage.py",
    "validation_report.py",
)


def main(out: pathlib.Path, allow_incomplete: bool = False) -> dict:
    status = json.loads((out / "reader_execution_status.json").read_text())
    if status["status"] not in {"COMPLETE_OR_QUARANTINED", "STOPPED_ON_TECHNICAL_FAILURE"}:
        raise RuntimeError("Reader controller has not reached a terminal state")
    if status.get("pending_all") and not allow_incomplete:
        raise RuntimeError("Reader requests remain eligible; use --allow-incomplete only for a documented stop")
    outputs = []
    for name in ORDER:
        command = [sys.executable, "-B", str(CODE / name), str(out)]
        result = subprocess.run(command, text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(f"{name} failed: {result.stderr[-2000:]}")
        outputs.append({"script": name, "last_output": result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""})
    reader_sha = hashlib.sha256((out / "cross_query_reader_results.csv").read_bytes()).hexdigest()
    record = {"status": "PASS", "reader_sha256": reader_sha,
              "reader_state": status["status"], "steps": outputs,
              "no_reader_api_calls": True}
    (out / "offline_finalization.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": "PASS", "reader_state": status["status"],
                      "steps": len(outputs), "reader_sha256": reader_sha}, ensure_ascii=False))
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args()
    main(args.out.resolve(), args.allow_incomplete)
