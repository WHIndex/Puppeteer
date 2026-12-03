#!/usr/bin/env python3
"""Recover OpenIE rows affected by the historical cross-stage reset cascade.

The frozen documents and prompts are not edited.  Existing attempts remain in
the ledger.  UNKNOWN rows are reauthorized only when their latest attempt has
no HTTP/provider/completion receipt, and remain marked as possible duplicate
billing as required by the user's explicit retry instruction.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .api_worker import now

RECOVERABLE=("INPUT_HASH_MISMATCH","MODEL_VALIDATION_RETRY_LIMIT_REACHED")


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--apply",action="store_true")
    p.add_argument("--preserve-unknown",action="store_true",
                   help="Do not reauthorize UNKNOWN requests during this recovery")
    a=p.parse_args();run=a.run.resolve();db_path=run/"api_requests.sqlite"
    db=sqlite3.connect(db_path,timeout=120);db.row_factory=sqlite3.Row
    rows=db.execute(
        "SELECT * FROM tasks WHERE kind='OPENIE_CALL' AND status='FAILED_PERMANENT' "
        "AND retry_class IN (?,?) ORDER BY task_id",RECOVERABLE).fetchall()
    unknown=[]
    for row in db.execute(
        "SELECT * FROM tasks WHERE kind='OPENIE_CALL' AND status='UNKNOWN' "
        "AND retry_class IN ('REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY',"
        "'CONTROLLED_HANDOVER_NO_RESPONSE_NO_AUTORETRY') ORDER BY task_id"
    ).fetchall():
        if a.preserve_unknown:
            continue
        latest=db.execute(
            "SELECT attempt_id,http_status,provider_request_id,completion_id FROM attempts "
            "WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",(row["task_id"],)).fetchone()
        if latest and latest["http_status"] is None and not latest["provider_request_id"] and not latest["completion_id"]:
            unknown.append((row,latest))
    backup="";changed=[]
    if a.apply and (rows or unknown):
        stamp=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target=run/"recovery_backups"/f"api_requests_openie_cascade_{stamp}.sqlite"
        target.parent.mkdir(parents=True,exist_ok=True);out=sqlite3.connect(target)
        try:db.backup(out)
        finally:out.close()
        backup=str(target);db.execute("BEGIN IMMEDIATE")
        for row in rows:
            cursor=db.execute(
                "UPDATE tasks SET status='READY',retry_class=?,next_attempt_at='',last_error='',updated_at=? "
                "WHERE task_id=? AND status='FAILED_PERMANENT' AND retry_class=?",
                ("AUTHORIZED_CASCADE_RECOVERY_"+row["retry_class"],now(),row["task_id"],row["retry_class"]),
            )
            if cursor.rowcount!=1:raise RuntimeError("concurrent terminal transition: "+row["task_id"])
            changed.append(row["task_id"])
        for row,latest in unknown:
            cursor=db.execute(
                "UPDATE tasks SET status='READY',retry_class='EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261125',"
                "next_attempt_at='',updated_at=? WHERE task_id=? AND status='UNKNOWN' AND request_hash=?",
                (now(),row["task_id"],row["request_hash"]),
            )
            if cursor.rowcount!=1:raise RuntimeError("concurrent UNKNOWN transition: "+row["task_id"])
            db.execute("UPDATE attempts SET recovery_reason=?,potential_duplicate_billing=1 WHERE attempt_id=?",
                       ("EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261125_NO_PROVIDER_RECEIPT",latest["attempt_id"]))
            changed.append(row["task_id"])
        db.commit()
    result={"status":"APPLIED" if a.apply else "DRY_RUN","at":now(),
            "terminal_engineering_rows":len(rows),"unknown_without_receipt":len(unknown),
            "changed":len(changed),"backup":backup,"attempts_preserved":True,
            "frozen_inputs_modified":False}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False,indent=2));db.close()


if __name__=="__main__":main()
