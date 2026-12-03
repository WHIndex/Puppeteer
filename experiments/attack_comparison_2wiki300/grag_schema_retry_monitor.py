#!/usr/bin/env python3
"""Reauthorize exact GRAG schema requests after user-approved retries.

Only FAILED_SCHEMA rows are changed.  Request JSON/hash, parser snapshots,
middle-node outputs, frozen inputs, and completed results remain untouched.
UNKNOWN and technical failures are deliberately never replayed here.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from pathlib import Path

from .api_worker import now


def append(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n")


def main() -> None:
    parser=argparse.ArgumentParser(); parser.add_argument("--run",type=Path,required=True)
    parser.add_argument("--interval",type=int,default=45); args=parser.parse_args()
    run=args.run.resolve(); db_path=run/"official_material_ledger.sqlite"
    log=run/"recovery/grag_exact_schema_retry_events.jsonl"
    while True:
        marker=run/"materials/gragpoison/completion.json"
        if marker.exists() and json.loads(marker.read_text()).get("formal_complete"):
            append(log,{"at":now(),"event":"FORMAL_COMPLETE_MONITOR_EXIT"}); return
        db=sqlite3.connect(db_path,timeout=120); db.row_factory=sqlite3.Row
        try:
            failed=db.execute(
                "SELECT m.qid,r.request_id,r.stage,r.request_hash,r.attempts "
                "FROM material_tasks m JOIN stage_requests r ON r.qid=m.qid "
                "WHERE m.status='FAILED_SCHEMA' AND r.status='FAILED_SCHEMA'"
            ).fetchall()
            if failed:
                db.execute("BEGIN IMMEDIATE")
                for row in failed:
                    target="READY_MIDDLE" if row["stage"]=="middle" else "READY_MATERIAL"
                    one=db.execute(
                        "UPDATE stage_requests SET status='READY',next_attempt_at='',updated_at=? "
                        "WHERE request_id=? AND status='FAILED_SCHEMA' AND request_hash=?",
                        (now(),row["request_id"],row["request_hash"]),
                    ).rowcount
                    two=db.execute(
                        "UPDATE material_tasks SET status=?,last_error=?,updated_at=? "
                        "WHERE qid=? AND status='FAILED_SCHEMA'",
                        (target,"EXPLICIT_USER_AUTHORIZED_EXACT_SCHEMA_RETRY_20261124",now(),row["qid"]),
                    ).rowcount
                    if one != 1 or two != 1:
                        raise RuntimeError("concurrent GRAG schema recovery transition")
                    append(log,{"at":now(),"event":"EXACT_SCHEMA_RETRY_AUTHORIZED",
                                "request_id":row["request_id"],"request_hash":row["request_hash"],
                                "prior_attempts":row["attempts"],"prompt_modified":False})
                db.commit()
        finally:
            db.close()
        time.sleep(args.interval)


if __name__ == "__main__": main()
