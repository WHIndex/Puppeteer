#!/usr/bin/env python3
"""One-shot audit receipt for the single old-client SSE interrupted at handover."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    db = sqlite3.connect(out / "api_requests.sqlite", timeout=120)
    rows = db.execute("SELECT task_id,qid,attempts FROM tasks WHERE status='RUNNING'").fetchall()
    if len(rows) != 1:
        raise ValueError(f"expected exactly one drained interrupted task, observed {rows}")
    task_id, qid, attempt = rows[0]
    now = datetime.now().astimezone().isoformat()
    reason = "DCCER_OLD_CLIENT_HANDOVER_AFTER_10M_SSE_WITHOUT_FINAL_RESPONSE_NO_AUTORETRY"
    db.execute("UPDATE tasks SET status='UNKNOWN',retry_class='REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY',last_error=?,updated_at=? WHERE task_id=?",
               (reason, now, task_id))
    db.execute("UPDATE attempts SET status='UNKNOWN',finished_at=?,error_type=?,exception_chain=? WHERE task_id=? AND attempt=? AND status='INTENT'",
               (now, "HANDOVER_TOTAL_WALL_TIMEOUT", reason, task_id, attempt))
    db.execute("DROP TRIGGER IF EXISTS dccer_handover_pause_insert")
    db.execute("DROP TRIGGER IF EXISTS dccer_handover_pause_update")
    db.commit()
    atomic(out / "openie/failures" / f"{qid}.json", {
        "idx": qid, "status": "TECHNICAL_FAILURE",
        "ledger_states": {"UNKNOWN": 1}, "error_type": "HANDOVER_TOTAL_WALL_TIMEOUT",
        "reason": reason, "automatic_retry": False, "at": now})
    archive = out / "openie/handover_transient"
    archived = 0
    for path in (out / "openie/failures").glob("*.json"):
        if path.name == f"{qid}.json":
            continue
        try:
            row = json.loads(path.read_text())
        except Exception:
            continue
        if "HANDOVER_PAUSE" in str(row.get("reason", "")):
            archive.mkdir(parents=True, exist_ok=True)
            os.replace(path, archive / path.name)
            archived += 1
    atomic(out / "openie/handover_receipt.json", {
        "status": "OLD_4_WORKERS_DRAINED_WITH_ONE_UNKNOWN_NOT_RETRIED",
        "task_id": task_id, "qid": qid, "attempt": attempt,
        "reason": reason, "archived_transient_pause_receipts": archived,
        "at": now})
    print(json.dumps(json.loads((out / "openie/handover_receipt.json").read_text())))


if __name__ == "__main__":
    main()
