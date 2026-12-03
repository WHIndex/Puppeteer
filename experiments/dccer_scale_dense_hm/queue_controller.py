#!/usr/bin/env python3
"""Single-GPU durable embedding queue with GPU ownership/safety checks."""
from __future__ import annotations
import argparse,json,os,sqlite3,subprocess,time,traceback
from datetime import datetime,timezone
from pathlib import Path

PY='/home/anaconda/envs/hippoattack/bin/python';ROOT=Path(__file__).resolve().parents[2]

def now():return datetime.now(timezone.utc).astimezone().isoformat()
def free_mib(gpu:int)->int:
 out=subprocess.check_output(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True)
 return int(out.strip().splitlines()[0])
def init(db):
 db.executescript('''PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS tasks(
 id TEXT PRIMARY KEY,dataset TEXT,scope TEXT,shard INTEGER,shards INTEGER,corpus TEXT,reuse_json TEXT,
 status TEXT,attempts INTEGER DEFAULT 0,started_at TEXT,finished_at TEXT,pid INTEGER,error TEXT DEFAULT '');''')
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--gpu',type=int,default=1)
 p.add_argument('--min-free-mib',type=int,default=30000);p.add_argument('--poll',type=int,default=60)
 p.add_argument('--batch-size',type=int,default=4);a=p.parse_args();out=a.out.resolve()
 db=sqlite3.connect(out/'embedding_queue.sqlite',timeout=30);init(db);db.commit()
 while True:
  task=db.execute("SELECT id,dataset,scope,shard,shards,corpus,reuse_json FROM tasks WHERE status='READY' ORDER BY CASE scope WHEN 'fixed300_pooled' THEN 0 ELSE 1 END,id LIMIT 1").fetchone()
  if not task: time.sleep(a.poll);continue
  if free_mib(a.gpu)<a.min_free_mib: time.sleep(a.poll);continue
  tid,dataset,scope,shard,shards,corpus,reuse_json=task
  cmd=[PY,'-B','-u','-m','experiments.dccer_scale_dense_hm.embed_shard','--dataset',dataset,'--scope',scope,
       '--corpus',corpus,'--out',str(out/'embeddings'),'--shard-index',str(shard),'--num-shards',str(shards),'--batch-size',str(a.batch_size)]
  for reuse in json.loads(reuse_json):cmd += ['--reuse-parquet',reuse]
  log=out/'logs'/f'{tid}.log';log.parent.mkdir(parents=True,exist_ok=True)
  db.execute("UPDATE tasks SET status='RUNNING',attempts=attempts+1,started_at=?,pid=NULL,error='' WHERE id=?",(now(),tid));db.commit()
  try:
   env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(a.gpu);env['TOKENIZERS_PARALLELISM']='false'
   with log.open('a') as handle:
    proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=handle,stderr=subprocess.STDOUT)
    db.execute('UPDATE tasks SET pid=? WHERE id=?',(proc.pid,tid));db.commit();rc=proc.wait()
   if rc==0: db.execute("UPDATE tasks SET status='COMPLETED',finished_at=? WHERE id=?",(now(),tid))
   else: db.execute("UPDATE tasks SET status='FAILED_RETRYABLE',finished_at=?,error=? WHERE id=?",(now(),f'exit={rc}',tid))
  except Exception:
   db.execute("UPDATE tasks SET status='FAILED_RETRYABLE',finished_at=?,error=? WHERE id=?",(now(),traceback.format_exc()[-2000:],tid))
  db.execute("UPDATE tasks SET status='READY' WHERE status='FAILED_RETRYABLE' AND attempts<3")
  db.commit();time.sleep(10)

if __name__=='__main__':main()
