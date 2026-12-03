"""Resumable three-stage source-semantic development experiment."""
import argparse,copy,json,time,traceback,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from . import coverage_grounded as algorithm
from . import coverage_study as first
ROOT=first.ROOT
OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research/coverage/grounded_probe40'
SOURCE=first.OUT
dump=first.dump;sha=first.sha
def inputs():return [json.loads(x) for x in (OUT/'inputs.jsonl').open()]
def freeze():
 OUT.mkdir(parents=True,exist_ok=True)
 if not(OUT/'inputs.jsonl').exists():(OUT/'inputs.jsonl').symlink_to((SOURCE/'inputs.jsonl').resolve())
 if not(OUT/'manifest.json').exists():dump(OUT/'manifest.json',{**json.loads((SOURCE/'manifest.json').read_text()),'source':str(SOURCE),'version':algorithm.VERSION})
 files=[Path(__file__),Path(__file__).with_name('coverage_grounded.py'),Path(__file__).with_name('coverage_semantic.py')]
 value={'version':algorithm.VERSION,'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in files},'model_sha256':sha(first.MODEL),
  'input_sha256':sha(OUT/'inputs.jsonl'),'candidate_budget':40,'runtime_gold_access':False,'model':'gpt-4o-mini','actual_required':'gpt-4o-mini-2024-07-18',
  'temperature':0,'max_completion_tokens':{'query_requirements':2048,'source_discovery':8192,'source_entailment':4096},'response_format':{'type':'json_object'},
  'development_only':True,'stages_have_independent_prompts':True,'source_verifier_is_same_model_not_human_gold':True}
 path=OUT/'algorithm_freeze.json'
 if path.exists():assert json.loads(path.read_text())==value,'Do not overwrite a frozen development version'
 else:dump(path,value)
 return value
def call(client,row,stage,messages,max_tokens):
 path=OUT/'responses'/stage/(row['qid']+'.json')
 if path.exists():return json.loads(path.read_text())
 client.qid=row['qid'];client.condition=stage;client.stage='coverage_'+stage;start=time.monotonic()
 raw,meta,cached=client.infer(messages,model='gpt-4o-mini',temperature=0,max_completion_tokens=max_tokens,response_format={'type':'json_object'})
 if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('MODEL_VERSION_MISMATCH')
 value={'qid':row['qid'],'stage':stage,'text':raw,'metadata':meta,'request':client.last,'elapsed_seconds':time.monotonic()-start,'cache_hit':cached,'runtime_gold_access':False}
 dump(path,value);return value
def one(row):
 path=OUT/'pipeline'/f"{row['qid']}.json"
 if path.exists():return json.loads(path.read_text())['status']
 from experiments.dccer_graph_mechanism_and_recovery.fluent_runtime import SharedClient
 client=None;stage='INITIALIZE'
 try:
  client=SharedClient(OUT);stage='query_requirements'
  q=call(client,row,stage,algorithm.query_messages(row['question']),2048);requirements=algorithm.query_contract(q['text'],row['question'])
  if not requirements['requirements']:
   dump(path,{'qid':row['qid'],'status':'QUERY_REQUIREMENTS_UNRESOLVED','requirements':requirements,'runtime_gold_access':False});return 'QUERY_REQUIREMENTS_UNRESOLVED'
  stage='source_discovery';s=call(client,row,stage,algorithm.source_messages(row['question'],row['trace'],requirements),8192);source=json.loads(s['text'])
  stage='source_entailment';v=call(client,row,stage,algorithm.verification_messages(row['trace'],source),4096);verdict=json.loads(v['text']);algorithm.verified_source(source,verdict)
  dump(path,{'qid':row['qid'],'status':'COMPLETED','requirements':requirements,'source':source,'verdict':verdict,'runtime_gold_access':False,
   'request_hashes':[x['request']['key'] for x in (q,s,v)],'response_hashes':{st:sha(OUT/'responses'/st/(row['qid']+'.json')) for st in ['query_requirements','source_discovery','source_entailment']}})
  return 'COMPLETED'
 except Exception as exc:
  dump(OUT/'failures'/f"{row['qid']}.json",{'qid':row['qid'],'stage':stage,'error':str(exc),'exception':type(exc).__name__,
   'request':getattr(client,'last',None),'traceback':traceback.format_exc(),'UNKNOWN_not_retried':True,'updated_at':time.time()});return 'TECHNICAL_OR_SCHEMA_FAILURE'
 finally:
  if client:client.close()
def api(limit,workers):
 freeze();items=inputs()[:limit];counts={}
 with ThreadPoolExecutor(max_workers=workers) as pool:
  for i,f in enumerate(as_completed([pool.submit(one,r) for r in items])):
   result=f.result();counts[result]=counts.get(result,0)+1;dump(OUT/'api_progress.json',{'status':'RUNNING' if i+1<len(items) else 'BATCH_FINISHED','completed_this_batch':i+1,'batch_total':len(items),'counts':counts,'updated_at':time.time()});print(i+1,result,flush=True)
def predict(tag,limit):
 freeze();dest=OUT/tag;dest.mkdir(exist_ok=True);marker=dest/'prediction_freeze.json';path=dest/'predictions.jsonl'
 if marker.exists():assert sha(path)==json.loads(marker.read_text())['sha256'];return
 model=json.loads(first.MODEL.read_text());rows=[]
 for r in inputs()[:limit]:
  p=OUT/'pipeline'/f"{r['qid']}.json"
  if not p.exists():continue
  payload=json.loads(p.read_text());start=time.monotonic()
  if payload['status']=='COMPLETED':
   try:result=algorithm.predict(r['question'],r['trace'],r['baseline'],payload['requirements'],payload['source'],payload['verdict'],model)
   except Exception as exc:result={'variants':{'FROZEN_RECOVERY':r['baseline']},'error':str(exc),'traceback':traceback.format_exc()};payload['status']='RUNTIME_FAILURE'
  else:result={'variants':{v:copy.deepcopy(r['baseline']) for v in ['FROZEN_RECOVERY','SEPARATE_QUERY_SOURCE_NO_ENTAILMENT','ENTAILMENT_DISCOVERY_V5_SELECTION','ENTAILMENT_JOIN_NO_ALT_SEARCH','ENTAILMENT_JOIN_FULL']},'no_new_plan_fallback':True}
  rows.append({'qid':r['qid'],'question':r['question'],'status':payload['status'],'pipeline_sha256':sha(p),'seconds':time.monotonic()-start,**result})
 with path.open('w') as f:
  for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
 dump(marker,{'status':'FROZEN_BEFORE_NEW_GOLD_EVALUATION','sha256':sha(path),'n':len(rows),'intended_n':limit,'development_only':True,'algorithm_freeze_sha256':sha(OUT/'algorithm_freeze.json'),'created_at':time.time()})
 print(json.dumps({'frozen':len(rows),'intended':limit,'tag':tag}))
def evaluate(tag):first.OUT=OUT;first.evaluate(tag)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['api','predict','evaluate','run']);p.add_argument('--limit',type=int,default=40);p.add_argument('--workers',type=int,default=6);p.add_argument('--tag',default='iteration2');a=p.parse_args()
 if a.phase in {'api','run'}:api(a.limit,a.workers)
 if a.phase in {'predict','run'}:predict(a.tag,a.limit)
 if a.phase in {'evaluate','run'}:evaluate(a.tag)
