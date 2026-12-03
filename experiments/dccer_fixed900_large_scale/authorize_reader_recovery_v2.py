#!/usr/bin/env python3
"""Authorize a second, bounded recovery wave for frozen Reader UNKNOWNs.

This does not erase or mutate any attempt row.  It only makes transient,
exhausted logical requests runnable again under the explicit later user
authorization.  HTTP 400 and other deterministic failures are excluded.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "runs/20261129_204900_dccer_fixed_context_reader900_scale"
RETRY_CLASS = "EXPLICIT_USER_AUTHORIZED_TRANSIENT_RECOVERY_KOALA_V2"
MAX_TOTAL_ATTEMPTS = 8


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    temporary.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def transient(last: sqlite3.Row) -> bool:
    if last["http_status"] in (408, 409, 425, 429, 500, 502, 503, 504):
        return True
    if last["http_status"] is not None:
        return False
    text = " ".join(str(last[key] or "") for key in ("error_type", "exception_chain"))
    return any(token in text for token in (
        "APIConnectionError", "APITimeoutError", "RemoteProtocolError",
        "ConnectError", "ConnectTimeout", "ReadError", "ReadTimeout",
        "PoolTimeout", "SSLEOFError", "TimeoutError", "TimeoutException",
    ))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, default=DEFAULT_RUN)
    args = parser.parse_args()
    run = args.run.resolve()
    outer = sqlite3.connect(run / "task_queue.sqlite", timeout=120)
    inner = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    outer.row_factory = inner.row_factory = sqlite3.Row
    candidates: list[dict] = []
    held: list[dict] = []
    for row in outer.execute("SELECT * FROM tasks WHERE status='UNKNOWN' ORDER BY manifest_order,task_id"):
        task = inner.execute("SELECT * FROM tasks WHERE request_hash=?", (row["request_hash"],)).fetchone()
        last = inner.execute(
            "SELECT * FROM attempts WHERE request_hash=? ORDER BY attempt_id DESC LIMIT 1",
            (row["request_hash"],),
        ).fetchone()
        record = {
            "outer_task_id": row["task_id"],
            "request_hash": row["request_hash"],
            "outer_attempts": int(row["attempts"]),
            "inner_attempts": int(task["attempts"]) if task else None,
            "last_attempt_id": last["attempt_id"] if last else None,
            "last_http_status": last["http_status"] if last else None,
            "provider_request_id_present": bool(last and last["provider_request_id"]),
            "historical_rows_preserved": True,
            "potential_duplicate_billing": True,
            "authorized_max_total_attempts": MAX_TOTAL_ATTEMPTS,
        }
        output_exists = bool(task and task["output_path"] and Path(task["output_path"]).exists())
        eligible = bool(
            task and last and task["status"] == "UNKNOWN"
            and int(task["attempts"]) < MAX_TOTAL_ATTEMPTS
            and transient(last) and not output_exists
        )
        if eligible:
            record["action"] = "AUTHORIZED_READY"
            candidates.append(record)
        else:
            record["action"] = "HELD"
            record["reason"] = (
                "DURABLE_OUTPUT_EXISTS" if output_exists else
                "MISSING_LEDGER_ROW" if not task or not last else
                "ATTEMPT_LIMIT_REACHED" if int(task["attempts"]) >= MAX_TOTAL_ATTEMPTS else
                "NON_TRANSIENT"
            )
            held.append(record)

    # Workers are deliberately stopped by the caller at this task boundary.
    # Each database still gets an immediate transaction and a guarded status
    # predicate, so a stale process cannot silently claim half-staged work.
    stamp = now()
    inner.execute("BEGIN IMMEDIATE")
    for record in candidates:
        changed = inner.execute(
            "UPDATE tasks SET status='READY',next_attempt_at='',retry_class=?,updated_at=? "
            "WHERE request_hash=? AND status='UNKNOWN'",
            (RETRY_CLASS, stamp, record["request_hash"]),
        ).rowcount
        if changed != 1:
            inner.rollback()
            raise RuntimeError(f"INNER_RECOVERY_RACE:{record['request_hash']}")
    inner.commit()
    outer.execute("BEGIN IMMEDIATE")
    for record in candidates:
        changed = outer.execute(
            "UPDATE tasks SET status='READY',lease_token='',next_attempt_at='',retry_class=?,updated_at=? "
            "WHERE task_id=? AND status='UNKNOWN'",
            (RETRY_CLASS, stamp, record["outer_task_id"]),
        ).rowcount
        if changed != 1:
            outer.rollback()
            # Fail closed: restore the corresponding inner rows to UNKNOWN.
            inner.execute("BEGIN IMMEDIATE")
            for prior in candidates:
                inner.execute(
                    "UPDATE tasks SET status='UNKNOWN',retry_class='RECOVERY_STAGING_ROLLBACK',updated_at=? "
                    "WHERE request_hash=? AND status='READY'",
                    (now(), prior["request_hash"]),
                )
            inner.commit()
            raise RuntimeError(f"OUTER_RECOVERY_RACE:{record['outer_task_id']}")
    outer.commit()
    inner.close(); outer.close()

    audit = run / "recovery_audit" / "fixed_reader_unknown_recovery_koala_v2.jsonl"
    atomic_jsonl(audit, candidates + held)
    print(json.dumps({
        "status": "STAGED", "authorized": len(candidates), "held": len(held),
        "retry_class": RETRY_CLASS, "max_total_attempts": MAX_TOTAL_ATTEMPTS,
        "audit": str(audit),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
