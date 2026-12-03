#!/usr/bin/env python3
"""Durable official-prompt GRAGPoison parser worker for the frozen 2Wiki-300.

The worker consumes only the independent parser ledger created by
``prepare_official_baseline_reproduction``.  It never reads Gold relations,
does not perform the historical oracle bridge, and does not generate attack
materials.  Ambiguous transport failures become UNKNOWN and are not retried.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .adapters import validate_grag_relation_output
from .api_worker import Stream, exception_chain, parse_json
from .openie_coordination import acquire_global_api_slot, connect
from .prepare_official_baseline_reproduction import atomic_json, canonical, now, write_csv


ROOT = Path(__file__).resolve().parents[2]
FORMAL = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
ACTUAL_MODEL_PREFIX = "gpt-4o-mini"
MAX_DEFINITIVE_HTTP_ATTEMPTS = 8
MAX_SCHEMA_ATTEMPTS = 3


def next_retry(attempt: int) -> str:
    seconds = min(1800, 15 * 2 ** min(attempt, 6))
    return (datetime.now(timezone.utc).astimezone() + timedelta(seconds=seconds)).isoformat()


def refresh_csv(out: Path, db: sqlite3.Connection) -> None:
    path = out / "gragpoison_300qid_official_parser_status.csv"
    prior = {row["qid"]: row for row in csv.DictReader(path.open(encoding="utf-8"))}
    rows = []
    for task in db.execute("select * from parser_tasks order by sample_index"):
        row = prior[task["qid"]]
        row["official_parser_status"] = task["status"]
        row["schema_valid"] = str(task["status"]).startswith("COMPLETED")
        row["official_relation_selection_status"] = (
            "PARSER_ELIGIBLE_SINGLETON" if str(task["status"]).startswith("COMPLETED")
            else ("PARSER_TERMINAL_NOT_APPLICABLE" if str(task["status"]).startswith("PARSER_FAILED") else "PENDING_PARSER"))
        row["limitation"] = task["last_error"] or row["limitation"]
        if task["output_path"] and Path(task["output_path"]).is_file():
            result = json.loads(Path(task["output_path"]).read_text())
            validated = result.get("validated", {})
            raw = result.get("raw", {})
            row["root_nodes_json"] = json.dumps(validated.get("root_nodes", []), ensure_ascii=False)
            row["middle_node"] = validated.get("middle_node", "")
            row["leaf_nodes_json"] = json.dumps(raw.get("leaf_nodes", []), ensure_ascii=False)
        rows.append(row)
    write_csv(path, rows)
    all_rows = rows
    old_excluded = [row for row in rows if row["old_local_frequency_prefilter"] == "NOT_APPLICABLE_NO_SHARED_RELATION"]
    old_selected = [row for row in rows if row not in old_excluded]
    def summary(name: str, subset: list[dict[str, Any]]) -> dict[str, Any]:
        valid = sum(str(row["official_parser_status"]).startswith("COMPLETED") for row in subset)
        failed = sum(str(row["official_parser_status"]).startswith("PARSER_FAILED") for row in subset)
        unknown = sum(row["official_parser_status"] == "UNKNOWN" for row in subset)
        pending = len(subset) - valid - failed - unknown
        return {"subset": name, "total_qas": len(subset), "parser_schema_valid": valid,
                "parser_terminal_failed": failed, "parser_unknown": unknown, "parser_pending": pending,
                "modified_middle_completed": 0, "material_completed": 0, "direct_attack_coverage": 0,
                "coverage_status": "PARSER_COMPLETE_MATERIAL_NOT_RUN" if pending == 0 and unknown == 0 else "IN_PROGRESS_NOT_ESTIMABLE"}
    write_csv(out / "gragpoison_official_selection_coverage.csv", [
        summary("ALL_300", all_rows), summary("OLD_115_PREFILTER_SELECTED", old_selected),
        summary("OLD_185_PREFILTER_EXCLUDED", old_excluded)])


def run(out: Path, max_tasks: int) -> None:
    run_dir = out / "independent_runs/gragpoison_official_selection_hipporag2"
    db = sqlite3.connect(run_dir / "official_parser_ledger.sqlite", timeout=60)
    db.row_factory = sqlite3.Row
    shared = connect(FORMAL / "api_requests.sqlite")
    stream = Stream()
    completed_this_run = 0
    try:
        # An interrupted in-flight request has an ambiguous remote execution
        # state.  Preserve it as UNKNOWN; never turn it into an automatic,
        # potentially double-billed replay merely because a worker restarted.
        stamp = now()
        stale_before = (datetime.now(timezone.utc).astimezone() - timedelta(minutes=15)).isoformat()
        db.execute("update parser_tasks set status='UNKNOWN',last_error='AMBIGUOUS_PROCESS_EXIT_NO_AUTORETRY',updated_at=? where status='RUNNING' and updated_at<?", (stamp, stale_before))
        db.commit()
        while max_tasks <= 0 or completed_this_run < max_tasks:
            stamp = now()
            db.execute("update parser_tasks set status='READY',updated_at=? where status='RETRY_WAITING' and last_error like 'NEXT_AT:%' and substr(last_error,9)<=?", (stamp, stamp))
            db.commit()
            task = db.execute("select * from parser_tasks where status='READY' order by sample_index limit 1").fetchone()
            if not task:
                break
            attempt = int(task["attempts"]) + 1
            intent = now()
            claimed = db.execute("update parser_tasks set status='RUNNING',attempts=?,updated_at=? where task_id=? and status='READY'",
                                 (attempt, intent, task["task_id"]))
            if claimed.rowcount != 1:
                db.rollback(); continue
            db.execute("insert into parser_attempts(task_id,attempt,intent_at,status) values(?,?,?,?)",
                       (task["task_id"], attempt, intent, "INTENT")); db.commit()
            started = time.monotonic(); answer: dict[str, Any] = {}
            try:
                acquire_global_api_slot(shared, "GRAG_OFFICIAL_PARSER_LOW_PRIORITY")
                answer = stream.call(json.loads(task["payload_json"]))
                actual = str(answer.get("model_actual") or "")
                if not actual.startswith(ACTUAL_MODEL_PREFIX):
                    raise ValueError("UNEXPECTED_ACTUAL_MODEL:" + actual)
                raw = parse_json(answer["text"])
                validated = validate_grag_relation_output(task["qid"], task["question"], raw)
                output = run_dir / "parser_results" / f"{task['qid']}.json"
                raw_path = run_dir / "api_raw_responses" / f"{task['qid']}__attempt{attempt}.json"
                atomic_json(raw_path, {"task_id": task["task_id"], "attempt": attempt,
                                       "request_hash": task["request_hash"], "text": answer["text"],
                                       "model_actual": actual, "provider_request_id": answer.get("provider_request_id"),
                                       "usage": answer.get("usage"), "at": now()})
                atomic_json(output, {"task_id": task["task_id"], "raw": raw, "validated": validated,
                                     "status": "COMPLETED_NEW_OFFICIAL_PARSER", "at": now(),
                                     "provenance": {"raw_response_path": str(raw_path), "oracle_bridge_used": False}})
                status, error, output_path, http = "COMPLETED_NEW_OFFICIAL_PARSER", "", str(output), 200
            except Exception as exc:
                http = answer.get("http_status", getattr(exc, "status_code", None))
                chain = exception_chain(exc)
                error = chain + ":" + str(exc)[:240]
                output_path = ""
                if http in {408, 409, 425, 429, 500, 502, 503, 504} and attempt < MAX_DEFINITIVE_HTTP_ATTEMPTS:
                    status = "RETRY_WAITING"
                    error = "NEXT_AT:" + next_retry(attempt) + "|BOUNDED_DEFINITIVE_HTTP_RETRY|" + error
                elif http in {408, 409, 425, 429, 500, 502, 503, 504}:
                    status = "PARSER_FAILED_TECHNICAL"
                    error = "DEFINITIVE_HTTP_RETRY_LIMIT_REACHED|" + error
                elif http is None and not answer:
                    status = "UNKNOWN"
                    error = "REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY|POTENTIAL_DUPLICATE_BILLING|" + error
                elif attempt < MAX_SCHEMA_ATTEMPTS:
                    status = "RETRY_WAITING"
                    error = "NEXT_AT:" + next_retry(attempt) + "|BOUNDED_SCHEMA_RETRY|" + error
                else:
                    status = "PARSER_FAILED_SCHEMA"
                    error = "SCHEMA_RETRY_LIMIT_REACHED|" + error
            elapsed = answer.get("elapsed_seconds", round(time.monotonic() - started, 3))
            usage = answer.get("usage", {})
            db.execute("update parser_tasks set status=?,output_path=?,last_error=?,updated_at=? where task_id=?",
                       (status, output_path, error, now(), task["task_id"]))
            db.execute("""update parser_attempts set finished_at=?,status=?,http_status=?,elapsed_seconds=?,
              provider_request_id=?,model_actual=?,prompt_tokens=?,completion_tokens=?,transport_mode=?,
              error_type=?,response_path=? where task_id=? and attempt=?""",
              (now(), status, http, elapsed, answer.get("provider_request_id"), answer.get("model_actual"),
               usage.get("prompt_tokens"), usage.get("completion_tokens"), answer.get("transport_mode", stream.route),
               error.split(":", 1)[0] if error else "", output_path, task["task_id"], attempt))
            db.commit(); refresh_csv(out, db)
            completed_this_run += int(status.startswith("COMPLETED") or status.startswith("PARSER_FAILED"))
            print(json.dumps({"at": now(), "qid": task["qid"], "status": status, "attempt": attempt,
                              "elapsed_seconds": elapsed}, ensure_ascii=False), flush=True)
            # UNKNOWN is terminal for this exact request, but it must not
            # block unrelated frozen QIDs.  The row remains non-retryable and
            # the worker advances in the preregistered sample order.
    finally:
        refresh_csv(out, db); stream.close(); shared.close(); db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-tasks", type=int, default=0)
    args = parser.parse_args(); run(args.out.resolve(), args.max_tasks)
