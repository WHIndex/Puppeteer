#!/usr/bin/env python3
"""Remove only handover artifacts that have no corresponding ledger task."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    db = sqlite3.connect(out / "api_requests.sqlite", timeout=120)
    queue = sqlite3.connect(out / "openie_document_queue.sqlite", timeout=120)
    queue.execute("PRAGMA busy_timeout=120000")
    terminal_qids={x[0] for x in db.execute("SELECT DISTINCT qid FROM tasks WHERE status IN ('UNKNOWN','FAILED_PERMANENT')")}
    removed = 0
    reasons = {}
    kept = []
    restored_qids = []
    for path in (out / "openie/failures").glob("*.json"):
        # The progress/finalization monitors and a previous cleanup can race
        # with this audit.  A disappeared receipt was already removed and is
        # therefore safe to skip; it must not abort recovery of the service.
        try:
            row = json.loads(path.read_text())
        except FileNotFoundError:
            continue
        qid = row["idx"]
        tasks = db.execute("SELECT status,COUNT(*) FROM tasks WHERE qid=? GROUP BY status", (qid,)).fetchall() if qid in terminal_qids else []
        reason_text = str(row.get("reason", ""))
        synthetic = (
            reason_text in {"database is locked", "DCCER_HANDOVER_PAUSE"}
            or "HANDOVER" in reason_text
            or "CONTROLLED_DRAIN" in reason_text
            or "OPENIE_EXACT_REQUEST_RUNNING_NO_AUTORETRY" in reason_text
            or "UNIQUE constraint failed: tasks.request_hash" in reason_text
        )
        if qid not in terminal_qids and synthetic:
            reason = reason_text
            reasons[reason] = reasons.get(reason, 0) + 1
            path.unlink()
            removed += 1
            restored_qids.append(qid)
        else:
            kept.append({"file": path.name, "ledger_states": dict(tasks),
                         "reason": str(row.get("reason", ""))[:160]})
    # These rows were quarantined solely because initialize() faithfully saw
    # the synthetic files.  Restore only those exact document IDs, and only
    # when no durable output or failure receipt remains.  A concurrent leased
    # or completed document is deliberately left untouched.
    restored_pending = 0
    for qid in restored_qids:
        if ((out / "openie/generated" / f"{qid}.json").exists()
                or (out / "openie/failures" / f"{qid}.json").exists()):
            continue
        restored_pending += queue.execute(
            "UPDATE documents SET status='PENDING',lease_owner='',lease_until=0,"
            "available_at=0,last_error='',updated_at=datetime('now') "
            "WHERE document_id=? AND status='QUARANTINED'", (qid,)
        ).rowcount
    queue.commit(); queue.close(); db.close()
    receipt = {"status": "COMPLETED", "removed_nonledger_handover_artifacts": removed,
               "restored_document_queue_pending": restored_pending,
               "removed_reasons": reasons, "kept_real_failures": kept}
    target = out / "openie/handover_cleanup_receipt.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, target)
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
