#!/usr/bin/env python3
"""Atomically requeue only GRAGPoison OpenIE failures caused by ENOSPC.

Completed stage responses and all attempt rows remain immutable.  Relation-stage
documents reuse their completed NER response and retry only the failed Stage-2.
"""
from __future__ import annotations
import argparse,json,os,shutil,sqlite3
from datetime import datetime,timezone
from pathlib import Path

ERROR='No space left on device'
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def writej(path,value):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.pending');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');os.replace(tmp,path)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);ap.add_argument('--min-free-gib',type=float,default=100);a=ap.parse_args();run=a.run.resolve()
 free=shutil.disk_usage(run).free;minimum=int(a.min_free_gib*1024**3)
 if free<minimum:raise RuntimeError(f'insufficient free disk: {free} < {minimum}')
 db=sqlite3.connect(run/'api_requests.sqlite',timeout=60,isolation_level=None);db.row_factory=sqlite3.Row
 receipt=[]
 try:
  db.execute('begin immediate')
  failed=db.execute("select * from openie_documents where method='gragpoison' and status='FAILED_PERMANENT' and last_error like ? order by task_id",(f'%{ERROR}%',)).fetchall()
  if len(failed)!=12:raise RuntimeError(f'expected exactly 12 ENOSPC failures, observed {len(failed)}')
  for doc in failed:
   if any(doc[k] for k in ('worker_id','lease_id','lease_expires_at')):raise RuntimeError('active lease on '+doc['task_id'])
   done=run/'openie/gragpoison/complete'/f"{doc['doc_id']}.json"
   if done.exists():raise RuntimeError('completed file exists for '+doc['doc_id'])
   stage=2 if doc['stage']=='RELATION' else 1
   task_id=f"openie:gragpoison:{doc['doc_id']}:{stage}"
   task=db.execute('select * from tasks where task_id=?',(task_id,)).fetchone()
   if not task or task['status']!='FAILED_PERMANENT' or ERROR not in task['last_error']:raise RuntimeError('stage task is not exact ENOSPC failure: '+task_id)
   completed_attempts=db.execute("select count(*) from attempts where task_id=? and status='COMPLETED'",(task_id,)).fetchone()[0]
   if completed_attempts:raise RuntimeError('failed stage has completed attempt: '+task_id)
   if stage==2:
    prior=db.execute('select status,output_path,request_hash from tasks where task_id=?',(f"openie:gragpoison:{doc['doc_id']}:1",)).fetchone()
    if not prior or prior['status']!='COMPLETED' or not prior['output_path'] or not Path(prior['output_path']).exists():raise RuntimeError('completed Stage-1 unavailable: '+doc['doc_id'])
   before={'document':dict(doc),'stage_task':dict(task)}
   stamp=now()
   db.execute("""update tasks set status='READY',last_error='',next_attempt_at='',
                retry_class='AUTHORIZED_RETRY_AFTER_DISK_SPACE_RECOVERY',worker_id='',lease_id='',
                heartbeat_at='',lease_expires_at='',updated_at=? where task_id=? and status='FAILED_PERMANENT'""",(stamp,task_id))
   if db.execute('select changes()').fetchone()[0]!=1:raise RuntimeError('stage compare-and-swap failed: '+task_id)
   db.execute("""update openie_documents set status='READY',stage=?,worker_id='',lease_id='',heartbeat_at='',
                lease_expires_at='',next_attempt_at='',last_error='AUTHORIZED_RETRY_AFTER_DISK_SPACE_RECOVERY',
                updated_at=? where task_id=? and status='FAILED_PERMANENT'""",('RELATION' if stage==2 else 'NER',stamp,doc['task_id']))
   if db.execute('select changes()').fetchone()[0]!=1:raise RuntimeError('document compare-and-swap failed: '+doc['task_id'])
   detail={'reason':'ENOSPC_RESOLVED','free_bytes':free,'stage_retried':stage,'completed_ner_reused':stage==2,'prior_document_attempts':doc['attempts'],'prior_stage_attempts':task['attempts']}
   db.execute("insert into openie_events(at,event_type,task_id,detail_json) values(?,?,?,?)",(stamp,'AUTHORIZED_ENOSPC_REQUEUE',doc['task_id'],json.dumps(detail,sort_keys=True)))
   receipt.append({'doc_id':doc['doc_id'],'document_task_id':doc['task_id'],'stage_task_id':task_id,'stage_retried':stage,'completed_ner_reused':stage==2,'request_hash':task['request_hash'],'payload_json_sha_preserved':True,'before':before})
  db.execute('commit')
 except BaseException:
  if db.in_transaction:db.execute('rollback')
  raise
 finally:db.close()
 out={'status':'PASS','at':now(),'free_bytes':free,'minimum_free_bytes':minimum,'requeued':len(receipt),'stage1_retries':sum(x['stage_retried']==1 for x in receipt),'stage2_only_retries':sum(x['stage_retried']==2 for x in receipt),'attempt_history_preserved':True,'completed_responses_reused':True,'items':receipt}
 writej(run/'repairs/gragpoison_openie_enospc/requeue_receipt.json',out);print(json.dumps({k:v for k,v in out.items() if k!='items'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
