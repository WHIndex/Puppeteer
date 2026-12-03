#!/usr/bin/env python3
"""Wait for pooled bases and execute the two isolated Dense exposure jobs."""
from __future__ import annotations
import argparse,json,os,sqlite3,subprocess,time
from pathlib import Path

PY='/home/anaconda/envs/hippoattack/bin/python';ROOT=Path(__file__).resolve().parents[2]
def free_mib(gpu):
 return int(subprocess.check_output(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.free','--format=csv,noheader,nounits'],text=True).strip())
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);p.add_argument('--gpu',type=int,default=1)
 p.add_argument('--min-free-mib',type=int,default=24000);p.add_argument('--batch-size',type=int,default=2);a=p.parse_args();run=a.run.resolve()
 queue=run/'dense_bases/hotpot_musique_worker/embedding_queue.sqlite'
 while True:
  try:
   db=sqlite3.connect('file:'+str(queue)+'?mode=ro',uri=True);state=dict(db.execute('select id,status from tasks'));db.close()
  except sqlite3.Error:state={}
  if state.get('hotpotqa-fixed300-pooled')=='COMPLETED' and state.get('musique-fixed300-pooled')=='COMPLETED':break
  time.sleep(30)
 for dataset in ('HotpotQA','MuSiQue'):
  manifest=run/'dense_bases/hotpot_musique_worker/exposure'/dataset.lower()/'manifest.json'
  if manifest.exists() and json.loads(manifest.read_text()).get('status')=='COMPLETED':continue
  while free_mib(a.gpu)<a.min_free_mib:time.sleep(30)
  env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(a.gpu);env['TOKENIZERS_PARALLELISM']='false'
  cmd=[PY,'-B','-u','-m','experiments.dccer_scale_dense_hm.dense_exposure','--dataset',dataset,
       '--run',str(run),'--batch-size',str(a.batch_size)]
  log=run/'dense_bases/hotpot_musique_worker/logs'/f'{dataset.lower()}-exposure.log'
  with log.open('a') as handle:
   result=subprocess.run(cmd,cwd=ROOT,env=env,stdout=handle,stderr=subprocess.STDOUT)
  if result.returncode:raise SystemExit(result.returncode)

if __name__=='__main__':main()
