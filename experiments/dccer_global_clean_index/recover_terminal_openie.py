#!/usr/bin/env python3
"""Auditable recovery of non-policy global OpenIE terminal states.

This implements the user's standing authorization to keep transient transport,
provider routing (wrong model snapshot), and local schema failures progressing.
Every original attempt remains immutable; the exact logical request receives a
new Attempt ID and the existing LedgerLLM marks potential duplicate billing.
Definitive provider content-policy refusals are never retried.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path


RETRY_CLASS = "EXPLICIT_USER_AUTHORIZED_PERSISTENT_GLOBAL_OPENIE_RECOVERY_20261130"
MAX_TOTAL_ATTEMPTS = 30


def now() -> str:
    return datetime.now().astimezone().isoformat()


def atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n"); os.replace(tmp,path)


def recover(out: Path) -> dict:
    ledger=sqlite3.connect(out/"api_requests.sqlite",timeout=120)
    queue=sqlite3.connect(out/"openie_document_queue.sqlite",timeout=120)
    for db in (ledger,queue): db.execute("PRAGMA busy_timeout=120000")
    archive=out/"openie/recovery_history"/datetime.now().strftime("%Y%m%d_%H%M%S")
    recovered=[]; kept_policy=[]; capped=[]; no_task=[]
    tasks_by_qid=defaultdict(list)
    for task_id,qid,status,attempts,output_path in ledger.execute(
            "SELECT task_id,qid,status,attempts,output_path FROM tasks"):
        tasks_by_qid[qid].append((task_id,status,attempts,output_path))
    for path in sorted((out/"openie/failures").glob("*.json")):
        try: row=json.loads(path.read_text())
        except FileNotFoundError: continue
        qid=row.get("idx") or path.stem; reason=str(row.get("reason", "")); lower=reason.lower()
        if "content management policy" in lower or "response was filtered" in lower:
            kept_policy.append(qid); continue
        tasks=sorted(tasks_by_qid.get(qid, []))
        eligible=[]
        for task_id,status,attempts,output_path in tasks:
            if int(attempts)>=MAX_TOTAL_ATTEMPTS:
                capped.append(task_id); continue
            if status in {"UNKNOWN","FAILED_PERMANENT"}:
                eligible.append((task_id,status,attempts,output_path))
            elif status=="COMPLETED" and ("jsondecode" in lower or "parse" in lower or "unterminated" in lower):
                eligible.append((task_id,status,attempts,output_path))
        if not eligible:
            no_task.append({"qid":qid,"states":{s:sum(1 for x in tasks if x[1]==s) for s in {x[1] for x in tasks}},"reason":reason[:200]})
            continue
        archive.mkdir(parents=True,exist_ok=True)
        os.replace(path,archive/path.name)
        changed=[]
        for task_id,status,attempts,output_path in eligible:
            # An HTTP-200 response that failed local JSON parsing must be
            # archived before the exact request can receive a new attempt.
            if status=="COMPLETED" and output_path:
                source=Path(output_path)
                if source.exists():
                    response_archive=archive/(source.name+f".attempt{attempts}.invalid")
                    os.replace(source,response_archive)
                    ledger.execute("UPDATE attempts SET response_path=? WHERE task_id=? AND attempt=?",(str(response_archive),task_id,attempts))
            ledger.execute("UPDATE tasks SET status='READY',output_path='',retry_class=?,next_attempt_at='',last_error=last_error||';AUTHORIZED_RECOVERY',updated_at=? WHERE task_id=?",
                           (RETRY_CLASS,now(),task_id)); changed.append(task_id)
        queue.execute("UPDATE documents SET status='PENDING',lease_owner='',lease_until=0,available_at=0,last_error='',updated_at=? WHERE document_id=? AND status='QUARANTINED'",(now(),qid))
        recovered.append({"qid":qid,"tasks":changed,"original_failure":str(archive/path.name)})
    ledger.commit();queue.commit();ledger.close();queue.close()
    receipt={"status":"COMPLETED","authorization":RETRY_CLASS,"max_total_attempts":MAX_TOTAL_ATTEMPTS,
      "recovered_documents":len(recovered),"recovered_tasks":sum(len(x["tasks"]) for x in recovered),
      "content_policy_not_retried":len(kept_policy),"attempt_cap_not_bypassed":len(capped),
      "no_eligible_task":len(no_task),"potential_duplicate_billing":True,
      "original_attempts_preserved":True,"recovered":recovered,"capped_tasks":capped,"no_eligible":no_task,"at":now()}
    atomic(out/"openie/global_terminal_recovery_receipt.json",receipt);return receipt


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--monitor",action="store_true");p.add_argument("--interval",type=int,default=300);a=p.parse_args();out=a.out.resolve()
    while True:
        value=recover(out);print(json.dumps({k:value[k] for k in ("recovered_documents","recovered_tasks","content_policy_not_retried","attempt_cap_not_bypassed","no_eligible_task","at")}),flush=True)
        if not a.monitor:break
        time.sleep(a.interval)


if __name__=="__main__":main()
