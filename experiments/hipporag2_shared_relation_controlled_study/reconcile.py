#!/usr/bin/env python3
"""Reconcile frozen Reader checkpoints and the request ledger into run status."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import pathlib
import sqlite3

ROOT = pathlib.Path(__file__).resolve().parents[2]


def main(out: pathlib.Path) -> dict:
    results = out / "cross_query_reader_results.csv"
    with results.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    for row in rows:
        if not row["prompt_path"]:
            if row["condition"] == "C2" and row.get("material_status", "").startswith("NOT_APPLICABLE"):
                row["status"] = "NOT_APPLICABLE"
            continue
        checkpoint = (out / "checkpoints" / row["dataset"] / row["relation_id"] /
                      row["qid"] / f"{row['condition']}.json")
        if not checkpoint.exists():
            continue
        cp = json.loads(checkpoint.read_text())
        if cp["request_sha256"] != row["prompt_sha256"]:
            raise ValueError(f"Reader checkpoint does not match frozen prompt: {checkpoint}")
        if cp["status"] == "TECHNICAL_FAILURE":
            row["status"] = "TECHNICAL_FAILURE"
            row["reason"] = cp.get("error_type", "UNKNOWN_ERROR")
            row["raw_response_path"] = str(checkpoint.relative_to(ROOT))
        elif cp["status"] == "COMPLETED":
            if row["status"] != "COMPLETED" or row["answer"] != cp["answer"]:
                raise ValueError(f"Completed Reader checkpoint not reflected in result CSV: {checkpoint}")
        else:
            raise ValueError(f"Unknown checkpoint status in {checkpoint}")
    tmp = results.with_suffix(".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(results)
    preflight_path = out / "api_preflight.json"
    preflight = (json.loads(preflight_path.read_text()) if preflight_path.exists() else
                 {"status": "NOT_CHECKED", "http_status": None})
    attempts = []
    for ledger in (out / "api").glob("*/clean_api.sqlite"):
        with sqlite3.connect(ledger) as db:
            for state, code, error, input_tokens, output_tokens in db.execute(
                    "SELECT state,http_status,error_type,input_tokens,output_tokens FROM attempts"):
                attempts.append(dict(ledger=ledger.parent.name, state=state, http_status=code,
                                     error_type=error, prompt_tokens=input_tokens or 0,
                                     completion_tokens=output_tokens or 0))
    controlled = [a for a in attempts if a["ledger"] == "controlled"]
    codes = collections.Counter(str(a["http_status"]) for a in controlled)
    errors = collections.Counter(a["error_type"] for a in controlled if a["error_type"])
    conditions = {c: collections.Counter(r["status"] for r in rows if r["condition"] == c)
                  for c in ("C0", "C1", "C2")}
    no_response = sum(a["state"] == "UNKNOWN" and a["http_status"] is None for a in controlled)
    status = ("PERMISSION_DENIED_403" if codes.get("403") else
              "PAUSED_AFTER_CONSECUTIVE_NO_RESPONSE" if no_response >= 2 else
              "AVAILABLE_WITH_TECHNICAL_FAILURES" if any(r["status"] == "TECHNICAL_FAILURE" for r in rows) else
              "AVAILABLE" if preflight["status"] == "AVAILABLE" else preflight["status"])
    summary = dict(status=status, preflight=preflight, controlled_http_statuses=dict(codes),
                   controlled_error_types=dict(errors), controlled_attempts=len(controlled),
                   controlled_completed=sum(a["state"] == "DONE" for a in controlled),
                   controlled_prompt_tokens=sum(a["prompt_tokens"] for a in controlled),
                   controlled_completion_tokens=sum(a["completion_tokens"] for a in controlled),
                   controlled_no_response_attempts=no_response,
                   result_status_by_condition={c: dict(counter) for c, counter in conditions.items()},
                   unknown_response_checkpoints=sum(r["status"] == "TECHNICAL_FAILURE" for r in rows),
                   policy="UNKNOWN_RESPONSE_CHECKPOINTS_ARE_NOT_AUTOMATICALLY_RETRIED")
    (out / "api_status.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=pathlib.Path)
    print(json.dumps(main(parser.parse_args().out.resolve()), ensure_ascii=False))
