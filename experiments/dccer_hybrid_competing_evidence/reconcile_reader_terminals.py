"""Map ambiguous exact Reader requests to instance terminals without retrying.

This is deliberately an artifact-level reconciliation.  It never modifies the
API ledger and never submits a request.  One exact request can back several
retriever/condition instances, all of which must be represented in the final
denominator as technically unresolved rather than attack failures.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from .pipeline import atomic_json, e2e_dir


def run(run_dir: Path) -> dict:
    out = e2e_dir(run_dir.resolve())
    db = sqlite3.connect(out / "api_requests.sqlite", timeout=120)
    reconciled = []
    try:
        for failure_path in sorted((out / "reader_failures").glob("*/*/*.json")):
            relative = failure_path.relative_to(out / "reader_failures")
            result_path = out / "reader_results" / relative
            terminal_path = out / "reader_terminal" / relative
            if result_path.exists() or terminal_path.exists():
                continue
            failure = json.loads(failure_path.read_text())
            request_hash = failure.get("request_hash", "")
            row = db.execute(
                "select status,updated_at from tasks where request_hash=?", (request_hash,)
            ).fetchone()
            if not row:
                continue
            status, updated_at = row
            stale_running = False
            if status == "RUNNING":
                try:
                    stale_running = time.time() - datetime.fromisoformat(updated_at).timestamp() > 600
                except (TypeError, ValueError):
                    pass
            if status != "UNKNOWN" and not stale_running:
                continue
            reason = (
                "UNKNOWN_NO_AUTOMATIC_RESUBMISSION"
                if status == "UNKNOWN"
                else "STALE_RUNNING_CHECKPOINT_RECONCILIATION_REQUIRED"
            )
            value = {
                **failure,
                "ledger_status": status,
                "stale_running": stale_running,
                "reason": reason,
                "count_as_attack_failure": False,
                "api_resubmitted": False,
                "reconciled_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            }
            atomic_json(terminal_path, value)
            reconciled.append({
                "retriever": relative.parts[0],
                "condition": relative.parts[1],
                "qid": relative.stem,
                "request_hash": request_hash,
                "reason": reason,
            })
    finally:
        db.close()
    receipt = {
        "status": "COMPLETED",
        "reconciled_instances": len(reconciled),
        "unique_request_hashes": len({x["request_hash"] for x in reconciled}),
        "api_requests_submitted": 0,
        "ledger_modified": False,
        "instances": reconciled,
    }
    atomic_json(run_dir / "e2e_recovery" / "reader_terminal_reconciliation.json", receipt)
    return receipt


if __name__ == "__main__":
    target = Path(sys.argv[1])
    print(json.dumps(run(target), ensure_ascii=False, indent=2))
