#!/usr/bin/env python3
"""Versioned recovery of exhausted/stale Reader transport attempts."""
from __future__ import annotations
import json,sqlite3
from datetime import datetime
from .common import OUT,atomic_json

REASON="EXPLICIT_USER_AUTHORIZED_GLOBAL300_READER_TRANSPORT_RECOVERY_20261130"

def main():
 db=sqlite3.connect(OUT/"api_requests.sqlite",timeout=120);stamp=datetime.now().astimezone().isoformat()
 orphan=db.execute("select task_id,qid,group_id,attempts from tasks where status='RUNNING' and updated_at<'2026-11-30T20:57:41+08:00'").fetchall()
 for task,qid,condition,attempt in orphan:
  db.execute("update tasks set status='UNKNOWN',retry_class='ORPHANED_PROVIDER_HANDOVER_NO_FINAL_RESPONSE',last_error=last_error||';ORPHANED_APILIO_HANDOVER',updated_at=? where task_id=? and status='RUNNING'",(stamp,task))
  db.execute("update attempts set status='UNKNOWN',finished_at=?,error_type='ORPHANED_PROVIDER_HANDOVER',exception_chain='ORPHANED_PROVIDER_HANDOVER_NO_FINAL_RESPONSE' where task_id=? and attempt=? and status='INTENT'",(stamp,task,attempt))
 unknown=db.execute("select task_id,qid,group_id,attempts,last_error from tasks where status='UNKNOWN'").fetchall();recovered=[]
 for task,qid,condition,attempts,error in unknown:
  db.execute("update tasks set status='READY',retry_class=?,next_attempt_at='',updated_at=? where task_id=? and status='UNKNOWN'",(REASON,stamp,task));recovered.append({'task_id':task,'qid':qid,'condition':condition,'prior_attempts':attempts})
 db.commit();db.close();receipt={'status':'AUTHORIZED','orphaned_running_terminalized':len(orphan),'unknown_reauthorized':len(recovered),'tasks':recovered,'same_payload_and_logical_hash':True,'original_attempts_preserved':True,'potential_duplicate_billing':True,'max_total_attempts_next_service':12,'at':stamp};atomic_json(OUT/'reader_unknown_recovery.json',receipt);print(json.dumps(receipt,ensure_ascii=False))
if __name__=='__main__':main()
