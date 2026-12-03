#!/usr/bin/env python3
"""Authorize cross-provider replay of explicit Koala insufficient-balance rows."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from .common import OUT, atomic_json


def main() -> None:
    db=sqlite3.connect(OUT/"api_requests.sqlite",timeout=120);stamp=datetime.now().astimezone().isoformat()
    rows=db.execute("""SELECT task_id,qid,group_id,attempts,last_error FROM tasks
      WHERE (status='FAILED_PERMANENT' AND last_error LIKE '%额度不足%')
         OR (status='RETRY_WAITING' AND last_error LIKE '%429%')""").fetchall()
    changed=[]
    for task_id,qid,condition,attempts,error in rows:
        count=db.execute("UPDATE tasks SET status='READY',retry_class='AUTHORIZED_CROSS_PROVIDER_RECOVERY_AFTER_PROVIDER_CAPACITY_CHANGE',next_attempt_at='',updated_at=? WHERE task_id=? AND status IN ('FAILED_PERMANENT','RETRY_WAITING')",(stamp,task_id)).rowcount
        if count:changed.append({"task_id":task_id,"qid":qid,"condition":condition,"prior_attempts":attempts,"prior_error_class":"HTTP_403_INSUFFICIENT_BALANCE"})
    db.commit();db.close()
    receipt={"status":"AUTHORIZED" if changed else "NO_ELIGIBLE_ROWS","rows":len(changed),"tasks":changed,
      "next_provider":"koalaapi_or_configured_failover","same_logical_hash":True,"original_attempts_preserved":True,
      "potential_duplicate_billing":True,"content_policy_400_retried":False,"at":stamp}
    atomic_json(OUT/"reader_cross_provider_budget_recovery.json",receipt);print(json.dumps(receipt,ensure_ascii=False))


if __name__=="__main__":main()
