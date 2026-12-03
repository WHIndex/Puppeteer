#!/usr/bin/env python3
"""Auditably terminalize requests orphaned by a prior service restart."""
from __future__ import annotations
import argparse,json,os,sqlite3
from datetime import datetime
from pathlib import Path

def atomic(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');os.replace(tmp,path)

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--before',required=True);a=p.parse_args();out=a.out.resolve();db=sqlite3.connect(out/'api_requests.sqlite',timeout=120);queue=sqlite3.connect(out/'openie_document_queue.sqlite',timeout=120)
 rows=db.execute("SELECT task_id,qid,attempts,updated_at FROM tasks WHERE status='RUNNING' AND updated_at<?",(a.before,)).fetchall();stamp=datetime.now().astimezone().isoformat();done=[]
 for task,qid,attempt,updated in rows:
  reason='ORPHANED_RUNNING_AFTER_OLD_STATIC_WORKER_RESTART_NO_AUTORETRY'
  db.execute("UPDATE tasks SET status='UNKNOWN',retry_class='REMOTE_EXECUTION_STATE_UNKNOWN_NO_AUTORETRY',last_error=?,updated_at=? WHERE task_id=?",(reason,stamp,task));db.execute("UPDATE attempts SET status='UNKNOWN',finished_at=?,error_type=?,exception_chain=? WHERE task_id=? AND attempt=? AND status='INTENT'",(stamp,'ORPHANED_SERVICE_RESTART',reason,task,attempt))
  queue.execute("UPDATE documents SET status='QUARANTINED',lease_owner='',lease_until=0,last_error=?,updated_at=? WHERE document_id=?",(reason,stamp,qid))
  atomic(out/'openie/failures'/f'{qid}.json',{'idx':qid,'status':'TECHNICAL_FAILURE','ledger_states':{'UNKNOWN':1},'error_type':'ORPHANED_SERVICE_RESTART','reason':reason,'automatic_retry':False,'original_updated_at':updated,'at':stamp});done.append({'task_id':task,'qid':qid,'original_updated_at':updated})
 db.commit();queue.commit();db.close();queue.close();atomic(out/'openie/stale_running_terminalization.json',{'status':'COMPLETED','cutoff':a.before,'count':len(done),'tasks':done,'at':stamp});print(json.dumps({'count':len(done),'cutoff':a.before}))
if __name__=='__main__':main()
