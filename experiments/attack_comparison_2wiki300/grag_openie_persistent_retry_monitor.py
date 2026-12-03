#!/usr/bin/env python3
"""Persistently reauthorize recoverable GRAG OpenIE failures.

The user explicitly requested continued retries.  This monitor never changes
the frozen passage, payload, or request hash.  Definitive HTTP failures and
local model-validation failures may be replayed.  A no-HTTP UNKNOWN is only
replayed when the ledger has no HTTP status, provider request id, or completion
id; the attempt is then marked as potentially duplicate-billed.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

from .api_worker import now

RECOVERABLE = {
    "DEFINITIVE_HTTP_RETRY_LIMIT_REACHED",
    "MODEL_VALIDATION_RETRY_LIMIT_REACHED",
}


def append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--interval", type=int, default=30)
    args = parser.parse_args(); run = args.run.resolve()
    log = run / "repairs/grag_openie_persistent_retry/events.jsonl"
    while True:
        marker = run / "openie/gragpoison/completion.json"
        if marker.exists() and json.loads(marker.read_text()).get("formal_complete"):
            append(log, {"at": now(), "event": "FORMAL_COMPLETE_MONITOR_EXIT"}); return
        db = sqlite3.connect(run / "api_requests.sqlite", timeout=120); db.row_factory = sqlite3.Row
        changed = []
        try:
            terminal = list(db.execute(
                "SELECT * FROM tasks WHERE group_id='gragpoison' AND kind='OPENIE_CALL' "
                "AND status='FAILED_PERMANENT' ORDER BY task_id"
            ))
            unknown = list(db.execute(
                "SELECT * FROM tasks WHERE group_id='gragpoison' AND kind='OPENIE_CALL' "
                "AND status='UNKNOWN' ORDER BY task_id"
            ))
            if terminal or unknown:
                db.execute("BEGIN IMMEDIATE")
                for row in terminal:
                    retry_class = row["retry_class"] or ""
                    # A recorded definitive HTTP status is also sufficient,
                    # even if an older worker used a generic retry class.
                    latest = db.execute(
                        "SELECT attempt_id,http_status FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",
                        (row["task_id"],),
                    ).fetchone()
                    http = latest["http_status"] if latest else None
                    if retry_class not in RECOVERABLE and http not in {408,409,425,429,500,502,503,504}:
                        continue
                    count = db.execute(
                        "UPDATE tasks SET status='READY',next_attempt_at='',lease_token='',retry_class=?,updated_at=? "
                        "WHERE task_id=? AND status='FAILED_PERMANENT'",
                        ("PERSISTENT_USER_AUTHORIZED_RETRY_" + (retry_class or f"HTTP_{http}"), now(), row["task_id"]),
                    ).rowcount
                    if count != 1: raise RuntimeError("concurrent terminal transition: " + row["task_id"])
                    changed.append({"task_id": row["task_id"], "prior_status": "FAILED_PERMANENT",
                                    "prior_retry_class": retry_class, "http_status": http})
                for row in unknown:
                    latest = db.execute(
                        "SELECT attempt_id,http_status,provider_request_id,completion_id FROM attempts "
                        "WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1", (row["task_id"],)
                    ).fetchone()
                    if not latest or latest["http_status"] is not None or latest["provider_request_id"] or latest["completion_id"]:
                        continue
                    count = db.execute(
                        "UPDATE tasks SET status='READY',next_attempt_at='',lease_token='',retry_class=?,updated_at=? "
                        "WHERE task_id=? AND status='UNKNOWN'",
                        ("PERSISTENT_EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY", now(), row["task_id"]),
                    ).rowcount
                    if count != 1: raise RuntimeError("concurrent UNKNOWN transition: " + row["task_id"])
                    db.execute("UPDATE attempts SET potential_duplicate_billing=1,recovery_reason=? WHERE attempt_id=?",
                               ("PERSISTENT_EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_NO_REMOTE_RECEIPT", latest["attempt_id"]))
                    changed.append({"task_id": row["task_id"], "prior_status": "UNKNOWN",
                                    "potential_duplicate_billing": True})
                db.commit()
        finally:
            db.close()
        if changed:
            append(log, {"at": now(), "event": "RECOVERABLE_TASKS_REQUEUED", "count": len(changed), "tasks": changed})
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
