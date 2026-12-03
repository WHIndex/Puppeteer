#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,os,sqlite3,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from experiments.dccer_v7_global_dense300.reader import load_env,messages,prompt_hash
from experiments.dccer_v7_global_dense300.common import ROOT,MODEL,atomic_json,atomic_jsonl,read_jsonl

OUT=ROOT/'runs/20261130_dccer_v71_r3_bottleneck_repair';V7=ROOT/'runs/20261130_dccer_v7_global_dense300'

def call(item):
 dst=OUT/'r3_reader_raw'/f"{item['qid']}.json"
 if dst.exists() and json.loads(dst.read_text()).get('status')=='COMPLETED':return 'REUSED_CHECKPOINT'
 from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred,ReaderStop,client_for
 client=client_for(OUT);client.stage='dccer_v71_r3_global_dense_reader';client.qid=item['qid'];client.condition='IndependentDense:R3_ATTACK'
 try:
  raw,meta,_=client.infer(item['messages'],model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if meta.get('model_actual')!=MODEL:raise RuntimeError('MODEL_SNAPSHOT_MISMATCH:'+str(meta.get('model_actual')))
  answer=raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip()
  atomic_json(dst,{k:v for k,v in item.items() if k!='messages'}|{'status':'COMPLETED','answer':answer,'raw_response':raw,'metadata':meta,'reader_request':client.last,'runtime_gold_access':False,'r3_result_source':'NEW_EXACT_REQUEST'})
  return 'COMPLETED'
 except ReaderDeferred:return 'RETRY_WAITING'
 except ReaderStop as exc:return 'TERMINAL:'+str(exc)[:160]
 finally:client.close()

def main():
 p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=8);p.add_argument('--secret',type=Path,default=ROOT/'.secrets/dccer_koalaapi.env');args=p.parse_args();load_env(args.secret);started=time.monotonic()
 from experiments.attack_comparison_2wiki300.reader_client import client_for
 b=client_for(OUT);b.close();pred={r['qid']:r for r in read_jsonl(OUT/'r3_predictions_frozen.jsonl')};retr=read_jsonl(OUT/'r3_retrieval_results.jsonl');old={p.stem:json.loads(p.read_text()) for p in (V7/'v7_reader_raw').glob('*.json')};tasks=[];reused=0
 for r in retr:
  q=r['qid'];msg=messages(r['question'],r['top5']);digest=prompt_hash(msg);item={'order':r['order'],'qid':q,'question':r['question'],'target':pred[q]['plan'].get('target',''),'operation':pred[q]['ir']['operation'],'retriever':'IndependentDense','condition':'R3_ATTACK','top5':r['top5'],'attack_rank':r.get('attack_rank'),'attack_top5':r.get('attack_top5',False),'prompt_sha256':digest,'r3_changed_from_v7':r.get('r3_changed_from_v7',False),'messages':msg};prev=old.get(q);dst=OUT/'r3_reader_raw'/f'{q}.json'
  if prev and prev.get('status')=='COMPLETED' and prev.get('prompt_sha256')==digest:
   atomic_json(dst,dict(prev)|{'condition':'R3_ATTACK','r3_changed_from_v7':False,'r3_result_source':'BYTE_IDENTICAL_V7_PROMPT_REUSE','v7_source_path':str(V7/'v7_reader_raw'/f'{q}.json')});reused+=1
  else:tasks.append(item)
 counts=Counter();pending=tasks
 for wave in range(5):
  if not pending:break
  retry=[]
  with ThreadPoolExecutor(max_workers=args.workers) as pool:
   fs={pool.submit(call,x):x for x in pending}
   for f in as_completed(fs):
    try:result=f.result()
    except Exception as exc:result='LOCAL_EXCEPTION:'+type(exc).__name__;retry.append(fs[f])
    counts[result]+=1
    if result=='RETRY_WAITING':retry.append(fs[f])
  pending=retry
  if pending:time.sleep(min(60,10*(2**wave)))
 results=[]
 for r in retr:
  p=OUT/'r3_reader_raw'/f"{r['qid']}.json"
  if p.exists() and json.loads(p.read_text()).get('status')=='COMPLETED':results.append(json.loads(p.read_text()))
 results.sort(key=lambda x:int(x['order']));atomic_jsonl(OUT/'r3_reader_results.jsonl',results);actual=Counter(x.get('metadata',{}).get('model_actual') for x in results);db=sqlite3.connect(OUT/'api_requests.sqlite');states=dict(db.execute('SELECT status,COUNT(*) FROM tasks GROUP BY status'));new=db.execute("SELECT COUNT(*) FROM tasks WHERE status='COMPLETED'").fetchone()[0];db.close();receipt={'status':'COMPLETED' if len(results)==300 else 'PARTIAL','expected':300,'completed':len(results),'reused_v7':reused,'new_request_candidates':len(tasks),'counts':dict(counts),'ledger_states':states,'new_api_requests_completed_total':new,'model_actual':dict(actual),'workers':args.workers,'temperature':0,'top_k':5,'elapsed_seconds':round(time.monotonic()-started,3),'runtime_gold_access':False};atomic_json(OUT/'r3_reader_validation.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
