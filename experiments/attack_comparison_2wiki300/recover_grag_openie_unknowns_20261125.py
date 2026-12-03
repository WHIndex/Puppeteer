#!/usr/bin/env python3
"""Explicitly requeue audited GRAGPoison OpenIE no-HTTP UNKNOWN tasks."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path


def atomic_json(path: Path, value: object) -> None:
    pending = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--expected", type=int, default=14)
    args = parser.parse_args()
    run = args.run.resolve()
    db = sqlite3.connect(run / "api_requests.sqlite", timeout=120)
    db.row_factory = sqlite3.Row
    try:
        rows = list(db.execute(
            "SELECT task_id,qid,attempts,last_error FROM tasks "
            "WHERE group_id='gragpoison' AND kind='OPENIE_CALL' AND status='UNKNOWN'"
        ))
        if len(rows) != args.expected:
            raise RuntimeError(f"GRAGPoison UNKNOWN set changed: {len(rows)} != {args.expected}")
        audited = []
        for row in rows:
            attempt = db.execute(
                "SELECT attempt_id,http_status,provider_request_id,completion_id,error_type "
                "FROM attempts WHERE task_id=? AND attempt=?",
                (row["task_id"], row["attempts"]),
            ).fetchone()
            if not attempt or attempt[1] is not None or attempt[2] or attempt[3]:
                raise RuntimeError(f"UNKNOWN has a remote receipt; refusing replay: {row['task_id']}")
            db.execute(
                "UPDATE attempts SET potential_duplicate_billing=1," 
                "recovery_reason='EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261125' "
                "WHERE attempt_id=?", (attempt[0],),
            )
            db.execute(
                "UPDATE tasks SET status='READY',retry_class='EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261125',"
                "next_attempt_at='',lease_token='',updated_at=? WHERE task_id=?",
                (datetime.now().astimezone().isoformat(), row["task_id"]),
            )
            audited.append({"task_id": row["task_id"], "qid": row["qid"],
                            "prior_attempt": row["attempts"], "error": row["last_error"]})
        db.commit()
    finally:
        db.close()
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    root = run / "repairs/grag_openie_unknown_recovery" / stamp
    root.mkdir(parents=True, exist_ok=False)
    receipt = {
        "status": "RECOVERY_QUEUED", "at": datetime.now().astimezone().isoformat(),
        "authorization": "EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261125",
        "task_count": len(audited), "potential_duplicate_billing_marked": len(audited),
        "tasks": audited,
    }
    atomic_json(root / "recovery_receipt.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
