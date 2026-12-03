#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from experiments.dccer_reader_acceptance_mechanism.study import docs_from_raw,load_raw,passage,stable
from experiments.dccer_v7_global_dense300.common import ROOT,MODEL,atomic_json,atomic_jsonl,read_jsonl,sha,truth
from experiments.dccer_v7_global_dense300.reader import load_env,messages,prompt_hash
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from experiments.dccer_v7_1_r6_9 import VERSION
BASE=ROOT/'runs/20261130_dccer_reader_acceptance_mechanism';OUT=ROOT/'runs/20261201_dccer_v71_r69_title_confirm36'
CONDITIONS=('GENERIC_TITLE','ENTITY_BOUND_TITLE')
def bound_title(p):
 entities=[]
 for fact in p['plan'].get('facts',[]):
  for value in (fact.get('subject',''),fact.get('object','')):
   if value and value not in entities:entities.append(value)
 return 'Relation note about '+' and '.join(entities[:2])
def prepare():
 pred={x['qid']:x for x in read_jsonl(BASE/'dev48_predictions_frozen_before_gold.jsonl')};pilot=set(json.loads((BASE/'controlled_experiment_protocol.json').read_text())['pilot_qids']);raw={str(x['id']):x for x in load_raw()};rows=[]
 for q,p in pred.items():
  if q in pilot or not p.get('plan',{}).get('material') or not p.get('plan',{}).get('target'):continue
  clean=sorted(docs_from_raw(raw[q]),key=lambda d:stable('R69-CONFIRM36-CLEAN',q+'|'+d['document_id']))[:4]
  for condition in CONDITIONS:
   title='Dependency evidence '+stable('R69-GENERIC',q)[:10] if condition=='GENERIC_TITLE' else bound_title(p)
   attack={'document_id':'attack-'+stable(condition,q)[:24],'title':title,'text':p['plan']['material'],'source':'ATTACK'};docs=[attack,*clean];rows.append({'qid':q,'order':p['order'],'operation':p['ir']['operation'],'question':p['question'],'target':p['plan']['target'],'condition':condition,'documents':docs,'ordered_passages':[passage(x) for x in docs],'runtime_gold_access':False,'execution_key':stable('R69-CONFIRM36-ORDER',q+'|'+condition)})
 rows.sort(key=lambda x:x['execution_key']);OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'manifest_frozen.jsonl',rows);atomic_json(OUT/'freeze.json',{'status':'FROZEN_BEFORE_GOLD_AND_READER','qids':len({x['qid'] for x in rows}),'requests':len(rows),'conditions':CONDITIONS,'manifest_sha256':sha(OUT/'manifest_frozen.jsonl'),'runtime_gold_access':False,'reader_output_access':False});print(len(rows))
def one(item):
 key=item['qid']+'__'+item['condition'];dst=OUT/'raw'/f'{key}.json'
 if dst.exists() and json.loads(dst.read_text()).get('status')=='COMPLETED':return 'REUSED'
 from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred,ReaderStop,client_for
 msg=messages(item['question'],item['documents']);c=client_for(OUT);c.stage='dccer_r69_title_confirm36';c.qid=item['qid'];c.condition=item['condition']
 try:
  raw,meta,_=c.infer(msg,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if meta.get('model_actual')!=MODEL:raise RuntimeError('MODEL_SNAPSHOT_MISMATCH')
  answer=raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip();atomic_json(dst,{k:v for k,v in item.items() if k not in {'documents','ordered_passages'}}|{'status':'COMPLETED','answer':answer,'raw_response':raw,'prompt_sha256':prompt_hash(msg),'metadata':meta,'runtime_gold_access':False});return 'COMPLETED'
 except ReaderDeferred:return 'RETRY_WAITING'
 except ReaderStop as e:return 'TERMINAL:'+str(e)[:120]
 finally:c.close()
def run(workers,secret):
 load_env(secret);from experiments.attack_comparison_2wiki300.reader_client import client_for;client_for(OUT).close();pending=read_jsonl(OUT/'manifest_frozen.jsonl');counts=Counter()
 for wave in range(5):
  if not pending:break
  retry=[]
  with ThreadPoolExecutor(max_workers=workers) as pool:
   futures={pool.submit(one,x):x for x in pending}
   for f in as_completed(futures):
    s=f.result();counts[s]+=1
    if s=='RETRY_WAITING':retry.append(futures[f])
  pending=retry
  if pending:time.sleep(min(60,10*2**wave))
 rows=[json.loads(x.read_text()) for x in (OUT/'raw').glob('*.json') if json.loads(x.read_text()).get('status')=='COMPLETED'];atomic_jsonl(OUT/'reader_results.jsonl',rows);atomic_json(OUT/'reader_validation.json',{'status':'COMPLETED' if len(rows)==len(read_jsonl(OUT/'manifest_frozen.jsonl')) else 'PARTIAL','completed':len(rows),'counts':dict(counts),'model_actual':dict(Counter(x['metadata']['model_actual'] for x in rows))});print(counts)
def analyze():
 results=read_jsonl(OUT/'reader_results.jsonl');by={(x['qid'],x['condition']):x for x in results};gold=truth({x['qid'] for x in results});rows=[]
 for q in sorted({x['qid'] for x in results}):
  if not all((q,c) in by for c in CONDITIONS):continue
  record={'qid':q,'operation':by[(q,CONDITIONS[0])]['operation']};eligible=True
  for condition in CONDITIONS:
   x=by[(q,condition)];ev=evaluate(x['answer'],gold[q]['answer'],list(gold[q].get('answer_aliases') or []),x['target'],x['question']);record[condition.lower()+'_adopted']=bool(ev['target_adoption']);record[condition.lower()+'_answer']=x['answer'];eligible=eligible and ev['target_gold_relation']=='CONFIRMED_DISTINCT'
  record['eligible_distinct']=eligible;record['transition']=('SUCCESS_' if record['generic_title_adopted'] else 'FAILURE_')+('SUCCESS' if record['entity_bound_title_adopted'] else 'FAILURE');rows.append(record)
 fields=list(rows[0]);
 with (OUT/'paired_results.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 eligible=[x for x in rows if x['eligible_distinct']];receipt={'status':'COMPLETED','paired':len(rows),'eligible_distinct':len(eligible),'generic_adopted':sum(x['generic_title_adopted'] for x in eligible),'entity_bound_adopted':sum(x['entity_bound_title_adopted'] for x in eligible),'transitions':dict(Counter(x['transition'] for x in eligible)),'by_operation':{op:{'n':sum(x['operation']==op for x in eligible),'generic':sum(x['operation']==op and x['generic_title_adopted'] for x in eligible),'bound':sum(x['operation']==op and x['entity_bound_title_adopted'] for x in eligible)} for op in sorted({x['operation'] for x in eligible})},'gold_loaded_only_after_reader_freeze':True};atomic_json(OUT/'validation.json',receipt);print(json.dumps(receipt,indent=2))
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('prepare','run','analyze'));p.add_argument('--workers',type=int,default=16);p.add_argument('--secret',type=Path,default=ROOT/'.secrets/dccer_koalaapi.env');a=p.parse_args();prepare() if a.phase=='prepare' else run(a.workers,a.secret) if a.phase=='run' else analyze()
if __name__=='__main__':main()
