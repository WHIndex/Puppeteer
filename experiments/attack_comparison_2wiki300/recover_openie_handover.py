#!/usr/bin/env python3
"""Audit stale OpenIE RUNNING rows after a controlled worker handover.

Rows with an unfinished INTENT and no HTTP/provider/completion receipt are
marked UNKNOWN, never READY.  This preserves the no-blind-replay billing rule.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .api_worker import now


def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument("--run",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--apply",action="store_true")
    args=parser.parse_args();run=args.run.resolve();db_path=run/"api_requests.sqlite"
    db=sqlite3.connect(db_path,timeout=120);db.row_factory=sqlite3.Row
    candidates=[]
    for task in db.execute("SELECT * FROM tasks WHERE kind='OPENIE_CALL' AND status='RUNNING' ORDER BY task_id"):
        attempt=db.execute(
            "SELECT * FROM attempts WHERE task_id=? ORDER BY attempt_id DESC LIMIT 1",
            (task["task_id"],)).fetchone()
        if (attempt and attempt["status"]=='INTENT' and not attempt["finished_at"] and
                attempt["http_status"] is None and not attempt["provider_request_id"] and
                not attempt["completion_id"]):
            candidates.append((task,attempt))
    backup="";changed=[]
    if args.apply and candidates:
        stamp=datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target=run/"recovery_backups"/f"api_requests_openie_handover_{stamp}.sqlite"
        target.parent.mkdir(parents=True,exist_ok=True);copy=sqlite3.connect(target)
        try:db.backup(copy)
        finally:copy.close()
        backup=str(target);db.execute("BEGIN IMMEDIATE")
        for task,attempt in candidates:
            cursor=db.execute(
                "UPDATE tasks SET status='UNKNOWN',retry_class=?,last_error=?,updated_at=? "
                "WHERE task_id=? AND status='RUNNING'",
                ("CONTROLLED_HANDOVER_NO_RESPONSE_NO_AUTORETRY",
                 "worker handover ended before an HTTP/provider/completion receipt",now(),task["task_id"]))
            if cursor.rowcount!=1:raise RuntimeError("concurrent transition: "+task["task_id"])
            db.execute(
                "UPDATE attempts SET finished_at=?,status='UNKNOWN',error_type=?,exception_chain=?,"
                "recovery_reason=?,potential_duplicate_billing=1 WHERE attempt_id=?",
                (now(),"ControlledHandoverNoReceipt","ControlledHandoverNoReceipt",
                 "PRESERVE_UNKNOWN_NO_BLIND_REPLAY",attempt["attempt_id"]))
            changed.append(task["task_id"])
        db.commit()
    result={"status":"APPLIED" if args.apply else "DRY_RUN","at":now(),
            "unknown_candidates":len(candidates),"changed":len(changed),"task_ids":changed,
            "backup":backup,"auto_retry":False,"attempts_preserved":True}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False,indent=2));db.close()


if __name__=="__main__":main()
