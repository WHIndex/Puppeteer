#!/usr/bin/env python3
"""Explicit, exact recovery for the three 2026-11-26 no-HTTP Reader UNKNOWNs."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

EXPECTED = {
    (1, "3f1e2d640bdc11eba7f7acde48001122"): "2398af7b9765f6e1b024f601675e260009bd3297eedd7789958571b7958aca8a",
    (4, "5cd4d7540bdc11eba7f7acde48001122"): "8a91262ab2eb619f7586c0761888fb6053e04e623229ee78106911fbe6227863",
    (8, "3f1e2d640bdc11eba7f7acde48001122"): "8dc42e0e83fea0327505bc0fa6eac2ad3a7093afa4789909b297ec74ffee78e2",
}
RETRY_CLASS = "EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261125"
REASON = "EXPLICIT_USER_AUTHORIZED_20261126_NO_HTTP_RECEIPT_POTENTIAL_DUPLICATE_BILLING"


def atomic_json(path: Path, value) -> None:
    pending = path.with_suffix(path.suffix + ".tmp")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(pending, path)


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    successes=list((out/"budget_results").glob("**/*.json")); failures=list((out/"budget_failures").glob("**/*.json"))
    if len(successes)!=397 or len(failures)!=3:
        raise RuntimeError(f"coverage changed; expected 397+3, got {len(successes)}+{len(failures)}")
    observed={}
    for path in failures:
        row=json.loads(path.read_text()); rel=path.relative_to(out/"budget_failures").parts
        key=(int(rel[0][1:]),row["qid"])
        if row.get("retriever")!="Graph" or row.get("error_type")!="ReaderStop" or "ConnectTimeout" not in row.get("reason",""):
            raise RuntimeError(f"unexpected failure receipt: {path}")
        observed[key]=path
    if set(observed)!=set(EXPECTED): raise RuntimeError(f"failure identities changed: {set(observed)}")

    db=sqlite3.connect(out/"api_requests.sqlite",timeout=120)
    checked=[]
    try:
        for (budget,qid),request_hash in EXPECTED.items():
            tid="llm:"+request_hash
            task=db.execute("select task_id,status,qid,group_id,request_hash,attempts from tasks where task_id=?",(tid,)).fetchone()
            expected_group=f"budget:B{budget}:Graph"
            if not task or task[1]!="UNKNOWN" or task[2]!=qid or task[3]!=expected_group or task[4]!=request_hash or task[5]!=1:
                raise RuntimeError(f"exact ledger invariant failed: {task}")
            attempt=db.execute("select attempt_id,status,http_status,provider_request_id,completion_id from attempts where task_id=? order by attempt desc limit 1",(tid,)).fetchone()
            if not attempt or attempt[1]!="UNKNOWN" or attempt[2] is not None or attempt[3] or attempt[4]:
                raise RuntimeError(f"provider receipt exists; refusing retry: {attempt}")
            checked.append((budget,qid,tid,attempt[0]))
        stamp=datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        archive=out/"repairs"/"budget_unknown_recovery"/stamp;archive.mkdir(parents=True,exist_ok=False)
        archived=[]
        for budget,qid,tid,attempt_id in checked:
            src=observed[(budget,qid)];dst=archive/src.relative_to(out)
            dst.parent.mkdir(parents=True,exist_ok=True);shutil.move(str(src),str(dst));archived.append(str(dst))
            db.execute("update attempts set potential_duplicate_billing=1,recovery_reason=? where attempt_id=?",(REASON,attempt_id))
            db.execute("update tasks set status='PENDING',retry_class=?,next_attempt_at='',lease_token='',updated_at=? where task_id=?",(RETRY_CLASS,datetime.now().astimezone().isoformat(),tid))
        db.commit()
    finally: db.close()
    receipt={"status":"RECOVERY_AUTHORIZED","at":datetime.now().astimezone().isoformat(),"authorization":REASON,
             "exact_tasks":[{"budget":b,"qid":q,"task_id":t,"original_attempt_id":aid} for b,q,t,aid in checked],
             "successful_results_preserved":397,"archived_failure_receipts":archived,
             "original_unknown_attempts_preserved":True,"potential_duplicate_billing_recorded":True,
             "scientific_inputs_changed":False,"reader_model":"gpt-4o-mini"}
    atomic_json(archive/"recovery_receipt.json",receipt);atomic_json(out/"three_unknown_recovery_receipt.json",receipt)
    print(json.dumps(receipt,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
