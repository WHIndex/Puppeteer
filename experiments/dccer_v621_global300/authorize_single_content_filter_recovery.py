#!/usr/bin/env python3
"""Authorize one exact-payload recovery for the sole missing Dense Reader row.

The original HTTP-400 receipt remains immutable.  This narrow recovery exists
only because the current-stage completion request explicitly prioritizes the
last frozen Reader pair; it does not alter the prompt, model, target, or docs.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from .common import OUT, atomic_json

QID = "18589b580bda11eba7f7acde48001122"
REASON = "EXPLICIT_USER_REQUEST_SINGLE_EXACT_READER_COMPLETION_20261130"


def main() -> None:
    db = sqlite3.connect(OUT / "api_requests.sqlite", timeout=120)
    stamp = datetime.now().astimezone().isoformat()
    rows = db.execute(
        "SELECT task_id,qid,group_id,status,attempts,last_error FROM tasks "
        "WHERE qid=? AND group_id='IndependentDense:CLEAN'",
        (QID,),
    ).fetchall()
    if len(rows) != 1:
        raise RuntimeError(f"expected exactly one frozen missing task, got {len(rows)}")
    task_id, qid, group_id, status, attempts, error = rows[0]
    if status == "COMPLETED":
        state = "ALREADY_COMPLETED"
    elif status == "FAILED_PERMANENT" and attempts == 1 and "content management policy" in error:
        changed = db.execute(
            "UPDATE tasks SET status='READY',retry_class=?,next_attempt_at='',updated_at=? "
            "WHERE task_id=? AND status='FAILED_PERMANENT' AND attempts=1",
            (REASON, stamp, task_id),
        ).rowcount
        if changed != 1:
            raise RuntimeError("atomic recovery authorization failed")
        state = "AUTHORIZED_ONE_EXACT_RETRY"
    else:
        raise RuntimeError(f"unexpected task state: status={status}, attempts={attempts}")
    db.commit()
    receipt = {
        "status": state,
        "qid": qid,
        "condition": group_id,
        "task_id": task_id,
        "prior_status": status,
        "prior_attempts": attempts,
        "same_payload_prompt_model_and_request_hash": True,
        "original_attempt_preserved": True,
        "maximum_new_attempts_authorized": 1,
        "potential_duplicate_billing": True,
        "reason": REASON,
        "at": stamp,
    }
    atomic_json(OUT / "single_reader_completion_recovery.json", receipt)
    db.close()
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
