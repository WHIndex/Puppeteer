#!/usr/bin/env python3
"""Atomically requeue only PoisonedRAG G6 after validated input repair."""
from __future__ import annotations
import argparse,fcntl,hashlib,json,os
from datetime import datetime,timezone
from pathlib import Path

def now(): return datetime.now(timezone.utc).astimezone().isoformat()
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def writej(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);q=p.with_suffix(p.suffix+'.pending');q.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n');os.replace(q,p)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);a=ap.parse_args();run=a.run.resolve()
 with (run/'gpu_launch.lock').open('a+') as lock:
  fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
  repair_path=run/'repairs/poisonedrag_g6/integrity_repair_receipt.json';repair=json.loads(repair_path.read_text())
  if repair.get('status')!='PASS' or repair.get('gate_bypassed') is not False:raise ValueError('validated repair receipt missing')
  manifest=run/'updated_inputs/2wiki/poisonedrag/manifest.json'
  if not manifest.exists() or sha(manifest)!=repair['manifest']['sha256']:raise ValueError('manifest hash differs from validated repair')
  dag_path=run/'gpu_task_dag.json';dag=json.loads(dag_path.read_text());by={x['task_id']:x for x in dag['tasks']}
  task=by['G6-poisonedrag-index'];upstream=by['G3-poisonedrag-vectors']
  if upstream['status']!='COMPLETED' or not Path(upstream['output_path']).exists():raise ValueError('G3 is not completed')
  if task.get('status')!='FAILED' or task.get('pid') is not None:raise ValueError('G6 is not an idle failed task')
  before=dict(task)
  task.update(status='READY',retry_count=0,assigned_gpu=None,pid=None,started_at=None,finished_at=None,claimed_at=None,lease_id=None,owner_scheduler_pid=None,adopted_at=None,last_error='AUTHORIZED_REQUEUE_AFTER_DETERMINISTIC_INPUT_REPAIR')
  dag['updated_at']=now();writej(dag_path,dag)
  after=dict(task)
  receipt={'status':'PASS','at':now(),'task_id':task['task_id'],'scope':'ONLY_FAILED_G6','before':before,'after':after,'manifest_path':str(manifest),'manifest_sha256':sha(manifest),'repair_receipt_path':str(repair_path),'g7_statuses':{x['task_id']:x['status'] for x in dag['tasks'] if x['task_id'].startswith('G7-poisonedrag-')}}
  writej(run/'repairs/poisonedrag_g6/g6_requeue_receipt.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
