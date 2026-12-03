#!/usr/bin/env python3
"""One-time audited recovery for no-HTTP/no-request-id unified OpenIE UNKNOWNs."""
from __future__ import annotations

import json, os, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/20261126_135712_rag_security_paper_convergence"


def main():
    db = sqlite3.connect(OUT / "api_requests.sqlite")
    db.row_factory = sqlite3.Row
    rows = db.execute("""
      select t.task_id,t.qid,t.attempts,t.status,a.http_status,a.provider_request_id
      from tasks t join attempts a on a.task_id=t.task_id and a.attempt=t.attempts
      where t.status='UNKNOWN'
    """).fetchall()
    authorized=[]
    history=OUT/"openie/failure_history_explicit_unknown_recovery"; history.mkdir(parents=True,exist_ok=True)
    for row in rows:
        if row["http_status"] is not None or row["provider_request_id"]:
            continue
        db.execute("update attempts set potential_duplicate_billing=1 where task_id=? and attempt=?",(row["task_id"],row["attempts"]))
        db.execute("""update tasks set status='READY',retry_class='EXPLICIT_UNIFIED_UNKNOWN_RECOVERY_NO_HTTP_NO_REQUEST_ID',
                      last_error=last_error||';EXPLICIT_ONE_TIME_RECOVERY',next_attempt_at='',updated_at=datetime('now')
                      where task_id=?""",(row["task_id"],))
        failure=OUT/"openie/failures"/f"{row['qid']}.json"
        if failure.exists():
            target=history/f"{row['qid']}_{int(time.time())}.json"; os.replace(failure,target)
        authorized.append({"task_id":row["task_id"],"qid":row["qid"],"prior_attempt":row["attempts"],
                           "http_status":None,"provider_request_id_present":False})
    db.commit();db.close()
    receipt={"status":"AUTHORIZED" if authorized else "NO_ELIGIBLE_UNKNOWN",
             "policy":"one retry only when both HTTP status and provider request ID are absent",
             "authorized":authorized,"historical_failure_receipts_preserved":True}
    p=OUT/"openie/unknown_recovery_authorization.json"
    p.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(receipt,ensure_ascii=False))


if __name__=="__main__":main()
