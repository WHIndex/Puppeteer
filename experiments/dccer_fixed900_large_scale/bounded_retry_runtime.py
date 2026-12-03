#!/usr/bin/env python3
"""Stage existing fixed900 UNKNOWN requests for bounded automatic recovery.

Historical attempts are immutable. Eligible transient requests retain their
logical hash and receive at most four total attempts. Exhausted/non-transient
requests are exported to an authorization-required queue and remain UNKNOWN.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
FIXED = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale"
GRAPH = MAIN / "pooled_graph"
OUT = MAIN / "transport_diagnostics/bounded_retry_v1"
MAX_ATTEMPTS = 4


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def atomic_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    os.replace(temporary, path)


def due_for(key: str, minimum: int = 30, spread: int = 900) -> tuple[str, float]:
    offset = minimum + int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) % spread
    stamp = datetime.now().astimezone() + timedelta(seconds=offset)
    return stamp.isoformat(), stamp.timestamp()


def transient_attempt(row: sqlite3.Row | None) -> bool:
    if row is None:
        return False
    if row["http_status"] in (408, 409, 425, 429, 500, 502, 503, 504):
        return True
    text = " ".join(str(row[key] or "") for key in ("error_type", "exception_chain"))
    return any(token in text for token in (
        "APIConnectionError", "APITimeoutError", "RemoteProtocolError", "ConnectError",
        "ConnectTimeout", "ReadError", "ReadTimeout", "PoolTimeout", "SSLEOFError",
        "TimeoutError", "TimeoutException",
    ))


def ensure_outer_columns(db: sqlite3.Connection) -> None:
    columns = {row[1] for row in db.execute("PRAGMA table_info(tasks)")}
    for name, kind in (
        ("next_attempt_at", "TEXT NOT NULL DEFAULT ''"),
        ("retry_class", "TEXT NOT NULL DEFAULT ''"),
    ):
        if name not in columns:
            db.execute(f"ALTER TABLE tasks ADD COLUMN {name} {kind}")
    db.commit()


def stage_reader(name: str, run: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    outer = sqlite3.connect(run / "task_queue.sqlite", timeout=120)
    outer.row_factory = sqlite3.Row
    inner = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    inner.row_factory = sqlite3.Row
    ensure_outer_columns(outer)
    scheduled: list[dict[str, Any]] = []
    held: list[dict[str, Any]] = []
    rows = outer.execute("SELECT * FROM tasks WHERE status='UNKNOWN' ORDER BY manifest_order,task_id").fetchall()
    for row in rows:
        exact = inner.execute(
            "SELECT * FROM tasks WHERE request_hash=?", (row["request_hash"],)
        ).fetchone()
        attempt = inner.execute(
            "SELECT * FROM attempts WHERE request_hash=? ORDER BY attempt_id DESC LIMIT 1",
            (row["request_hash"],),
        ).fetchone()
        attempts = max(int(exact["attempts"] if exact else 0), int(attempt["attempt"] if attempt else 0))
        record = {
            "pipeline": name, "outer_task_id": row["task_id"], "request_hash": row["request_hash"],
            "attempts_used": attempts, "max_attempts": MAX_ATTEMPTS,
            "last_attempt_id": attempt["attempt_id"] if attempt else None,
            "last_attempt_status": attempt["status"] if attempt else "MISSING",
            "provider_request_id_present": bool(attempt and attempt["provider_request_id"]),
            "provider_receipt_check": "RECORDED_ID_NO_PROVIDER_RECOVERY_ENDPOINT" if attempt and attempt["provider_request_id"] else "NO_PROVIDER_REQUEST_ID",
            "local_cache_exists": bool(exact and exact["output_path"] and Path(exact["output_path"]).exists()),
            "potential_duplicate_billing": True,
        }
        if (exact and exact["status"] == "UNKNOWN" and attempts < MAX_ATTEMPTS
                and transient_attempt(attempt)):
            due_iso, _ = due_for(row["request_hash"])
            inner.execute(
                "UPDATE tasks SET status='RETRY_WAITING',next_attempt_at=?,"
                "retry_class='AUTO_BOUNDED_TRANSIENT_RETRY_V1',updated_at=? "
                "WHERE task_id=? AND status='UNKNOWN'",
                (due_iso, now(), exact["task_id"]),
            )
            outer.execute(
                "UPDATE tasks SET status='RETRY_WAITING',lease_token='',next_attempt_at=?,"
                "retry_class='AUTO_BOUNDED_TRANSIENT_RETRY_V1',updated_at=? "
                "WHERE task_id=? AND status='UNKNOWN'",
                (due_iso, now(), row["task_id"]),
            )
            record.update({"action": "SCHEDULED_BOUNDED_RETRY", "next_attempt_at": due_iso})
            scheduled.append(record)
        else:
            record.update({
                "action": "AWAITING_EXPLICIT_AUTHORIZATION",
                "reason": "RETRY_LIMIT_REACHED" if attempts >= MAX_ATTEMPTS else "NOT_ELIGIBLE_TRANSIENT_UNKNOWN",
            })
            held.append(record)
    inner.commit(); outer.commit(); inner.close(); outer.close()
    return scheduled, held


def stage_openie() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ledger = sqlite3.connect(GRAPH / "api_requests.sqlite", timeout=120)
    ledger.row_factory = sqlite3.Row
    queue = sqlite3.connect(GRAPH / "openie_document_queue.sqlite", timeout=120)
    queue.row_factory = sqlite3.Row
    scheduled: list[dict[str, Any]] = []
    held: list[dict[str, Any]] = []
    documents = queue.execute(
        "SELECT * FROM documents WHERE status='QUARANTINED' ORDER BY ordinal"
    ).fetchall()
    archive = OUT / "openie_failure_receipts"
    archive.mkdir(parents=True, exist_ok=True)
    for document in documents:
        did = document["document_id"]
        tasks = ledger.execute("SELECT * FROM tasks WHERE qid=? ORDER BY task_id", (did,)).fetchall()
        unknown = [task for task in tasks if task["status"] == "UNKNOWN"]
        terminal = [task for task in tasks if task["status"] == "FAILED_PERMANENT"]
        eligible: list[tuple[sqlite3.Row, sqlite3.Row, int]] = []
        task_records = []
        for task in unknown:
            last = ledger.execute(
                "SELECT * FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",
                (task["task_id"],),
            ).fetchone()
            attempts = max(int(task["attempts"]), int(last["attempt"] if last else 0))
            task_records.append({
                "task_id": task["task_id"], "request_hash": task["request_hash"],
                "attempts_used": attempts, "last_attempt_id": last["attempt_id"] if last else None,
                "transient": transient_attempt(last),
                "provider_request_id_present": bool(last and last["provider_request_id"]),
            })
            if attempts < MAX_ATTEMPTS and transient_attempt(last):
                eligible.append((task, last, attempts))
        record = {
            "pipeline": "openie", "document_id": did, "ordinal": document["ordinal"],
            "unknown_tasks": task_records, "failed_permanent_tasks": [task["task_id"] for task in terminal],
            "potential_duplicate_billing": True,
        }
        if unknown and len(eligible) == len(unknown) and not terminal:
            due_iso, due_epoch = due_for(did, minimum=60, spread=1800)
            for task, _last, _attempts in eligible:
                ledger.execute(
                    "UPDATE tasks SET status='RETRY_WAITING',next_attempt_at=?,"
                    "retry_class='AUTO_BOUNDED_TRANSIENT_RETRY_V1',updated_at=? "
                    "WHERE task_id=? AND status='UNKNOWN'",
                    (due_iso, now(), task["task_id"]),
                )
            failure = GRAPH / "openie/failures" / f"{did}.json"
            archived = archive / f"{did}.json"
            if failure.exists() and not archived.exists():
                os.replace(failure, archived)
            queue.execute(
                "UPDATE documents SET status='PENDING',lease_owner='',lease_until=0,"
                "available_at=?,last_error=?,updated_at=? WHERE document_id=? AND status='QUARANTINED'",
                (due_epoch, "AUTO_BOUNDED_TRANSIENT_RETRY_V1; original receipt archived", now(), did),
            )
            record.update({"action": "SCHEDULED_BOUNDED_RETRY", "next_attempt_at": due_iso,
                           "failure_receipt_archive": str(archived) if archived.exists() else ""})
            scheduled.append(record)
        else:
            reason = "HTTP400_OR_OTHER_TERMINAL" if terminal else (
                "RETRY_LIMIT_REACHED" if unknown else "NO_UNKNOWN_STAGE")
            record.update({"action": "AWAITING_EXPLICIT_AUTHORIZATION", "reason": reason})
            held.append(record)
    ledger.commit(); queue.commit(); ledger.close(); queue.close()
    return scheduled, held


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage-existing", action="store_true")
    args = parser.parse_args()
    if not args.stage_existing:
        raise SystemExit("--stage-existing is required")
    all_scheduled: list[dict[str, Any]] = []
    all_held: list[dict[str, Any]] = []
    for name, run in (("fixed_reader", FIXED), ("dense_reader", MAIN / "dense_e2e_reader")):
        scheduled, held = stage_reader(name, run)
        all_scheduled.extend(scheduled); all_held.extend(held)
    scheduled, held = stage_openie()
    all_scheduled.extend(scheduled); all_held.extend(held)
    atomic_jsonl(OUT / "scheduled_retries.jsonl", all_scheduled)
    atomic_jsonl(OUT / "awaiting_authorization.jsonl", all_held)
    summary = {
        "status": "STAGED", "at": now(), "max_total_attempts": MAX_ATTEMPTS,
        "scheduled": len(all_scheduled), "awaiting_authorization": len(all_held),
        "by_pipeline_scheduled": {name: sum(row["pipeline"] == name for row in all_scheduled)
                                   for name in ("openie", "fixed_reader", "dense_reader")},
        "by_pipeline_awaiting_authorization": {
            name: sum(row["pipeline"] == name for row in all_held)
            for name in ("openie", "fixed_reader", "dense_reader")
        },
        "old_attempts_preserved": True, "http400_retried": False,
        "potential_duplicate_billing_marked": True,
    }
    atomic_json(OUT / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
