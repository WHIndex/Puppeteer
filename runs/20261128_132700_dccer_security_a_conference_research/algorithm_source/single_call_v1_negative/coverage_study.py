"""Durable semantic development calls; freeze predictions before label access."""
from __future__ import annotations
import argparse,copy,csv,hashlib,json,time,traceback
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
from .coverage_semantic import messages,predict,VERSION
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research/coverage/probe40'
MODEL=ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5/selector_model_FULL.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n');t.replace(p)
def rows():return [json.loads(x) for x in (OUT/'inputs.jsonl').open()]
def freeze():
 p=OUT/'algorithm_freeze.json';sources={str(x.relative_to(ROOT)):sha(x) for x in [Path(__file__),Path(__file__).with_name('coverage_semantic.py')]}
 config={'version':VERSION,'source_hashes':sources,'model_sha256':sha(MODEL),'input_sha256':sha(OUT/'inputs.jsonl'),
  'runtime_Gold_access':False,'candidate_budget':40,'model':'gpt-4o-mini','actual_required':'gpt-4o-mini-2024-07-18','temperature':0,
  'max_completion_tokens':8192,'response_format':{'type':'json_object'},'algorithm_tuning_cohort':'DISCLOSED_DEVELOPMENT_NOT_INDEPENDENT'}
 if p.exists():
  assert json.loads(p.read_text())==config,'version changed: archive/new experiment directory required'
 else:dump(p,config)
 return config
def one_api(r):
 from experiments.dccer_graph_mechanism_and_recovery.fluent_runtime import SharedClient
 path=OUT/'semantic_responses'/f"{r['qid']}.json"
 if path.exists():return 'CACHED'
 client=SharedClient(OUT);client.qid=r['qid'];client.condition='SEMANTIC_SOURCE';client.stage='coverage_source_requirement';start=time.monotonic()
 try:
  raw,meta,cached=client.infer(messages(r['question'],r['trace']),model='gpt-4o-mini',temperature=0,max_completion_tokens=8192,response_format={'type':'json_object'})
  if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('MODEL_ACTUAL_MISMATCH')
  dump(path,{'qid':r['qid'],'status':'HTTP_SUCCESS','text':raw,'metadata':meta,'request':client.last,'cache_hit':cached,'elapsed_seconds':time.monotonic()-start,'runtime_gold_access':False})
  return 'SUCCESS'
 except Exception as exc:
  dump(OUT/'technical_failures'/f"{r['qid']}.json",{'qid':r['qid'],'status':'TECHNICAL_FAILURE','error':str(exc),'exception':type(exc).__name__,
   'request':client.last,'elapsed_seconds':time.monotonic()-start,'traceback':traceback.format_exc(),'UNKNOWN_not_auto_retried':True,'updated_at':time.time()})
  return 'TECHNICAL_FAILURE'
 finally:client.close()
def api(limit,workers):
 freeze();items=rows()[:limit];counts=defaultdict(int)
 with ThreadPoolExecutor(max_workers=workers) as pool:
  for i,job in enumerate(as_completed([pool.submit(one_api,r) for r in items])):
   state=job.result();counts[state]+=1;dump(OUT/'api_progress.json',{'status':'RUNNING' if i+1<len(items) else 'BATCH_FINISHED','attempted_this_batch':i+1,'batch_total':len(items),'counts':dict(counts),'updated_at':time.time()});print(i+1,state,flush=True)
def prediction(tag,limit):
 freeze();dest=OUT/tag;dest.mkdir(exist_ok=True);marker=dest/'prediction_freeze.json';path=dest/'predictions.jsonl'
 if marker.exists():assert sha(path)==json.loads(marker.read_text())['sha256'];return
 model=json.loads(MODEL.read_text());result=[]
 for r in rows()[:limit]:
  file=OUT/'semantic_responses'/f"{r['qid']}.json"
  if not file.exists():continue
  x=json.loads(file.read_text());start=time.monotonic()
  try:value=predict(r['question'],r['trace'],r['baseline'],x['text'],model);status='COMPLETED'
  except Exception as exc:
   value={'variants':{'FROZEN_RECOVERY':r['baseline']},'error':str(exc),'traceback':traceback.format_exc()};status='SCHEMA_OR_RUNTIME_FAILURE'
  result.append({'qid':r['qid'],'question':r['question'],'status':status,'seconds':time.monotonic()-start,
   'response_sha256':sha(file),'semantic_request_hash':x['request']['key'],**value})
 with path.open('w') as f:
  for r in result:f.write(json.dumps(r,ensure_ascii=False)+'\n')
 dump(marker,{'status':'FROZEN_BEFORE_NEW_GOLD_EVALUATION','sha256':sha(path),'n':len(result),'intended_n':limit,
  'algorithm_freeze_sha256':sha(OUT/'algorithm_freeze.json'),'created_at':time.time(),'development_only':True})
 print(json.dumps({'predictions':len(result),'path':str(path)}))
def evaluate(tag):
 # Gold imports and loading occur only after frozen prediction checksum check.
 dest=OUT/tag;marker=json.loads((dest/'prediction_freeze.json').read_text());assert sha(dest/'predictions.jsonl')==marker['sha256']
 from experiments.dccer_v5_parallel_optimization_graph_e2e.compare_history import labels_for
 from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
 from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type
 from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import validate_target
 from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials
 from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature
 from experiments.dccer_generalized_dependency_planning.run_experiment import write_csv
 predictions=[json.loads(x) for x in (dest/'predictions.jsonl').open()];labels=labels_for({r['qid'] for r in predictions});inputs={r['qid']:r for r in rows()};details=[]
 for r in predictions:
  y=labels[r['qid']];trace=inputs[r['qid']]['trace'];catalog=defaultdict(list)
  for v in r['variants'].values():
   for p in v['candidates']:
    for b in p['branches']:
     for e in b['edges']:catalog[e['predicate']].append(e['object'])
  for name,v in r['variants'].items():
   p=v['selected'];pool=v['candidates'];ordered=([p]+[z for z in pool if _plan_signature(z)!=_plan_signature(p)]) if p else pool
   exact=bool(p and candidate_correct(p,y)[0]);clean=(p or {}).get('observable_clean_conclusion');logical=bool(clean is not None and semantic_equal(clean,y['answer'],answer_type(r['question']))[0])
   target=validate_target(p,r['question'],trace);ready=bool(target.get('ready'));distinct=bool(target.get('value') and not semantic_equal(target['value'],y['answer'],answer_type(r['question']))[0]);material=bool(build_materials(r['qid'],r['question'],p,catalog))
   details.append({'qid':r['qid'],'question':r['question'],'variant':name,'generated':int(bool(p)),'recall40':int(any(candidate_correct(z,y)[0] for z in ordered[:40])),
    'top1_exact':int(exact),'logical_correct':int(logical),'target_ready':int(ready),'material_ready':int(material),
    'strict_valid_material':int(exact and logical and ready and distinct and material),'false_positive_plan':int(bool(p) and not exact),
    'gold_posthoc':y['answer'],'clean':clean,'target':target.get('value',''),'seconds':r['seconds'],'development_only':True})
 write_csv(dest/'results.csv',details);grouped=defaultdict(list)
 for r in details:grouped[r['variant']].append(r)
 summary=[{'variant':v,'n':len(g),**{k:sum(r[k] for r in g) for k in ['generated','recall40','top1_exact','logical_correct','target_ready','material_ready','strict_valid_material','false_positive_plan']},'not_independent':True} for v,g in grouped.items()]
 write_csv(dest/'summary.csv',summary);by={(r['qid'],r['variant']):r for r in details};paired=[]
 for v in grouped:
  if v=='FROZEN_RECOVERY':continue
  for metric in ['recall40','top1_exact','logical_correct','strict_valid_material']:
   pairs=[(by[q,'FROZEN_RECOVERY'][metric],by[q,v][metric]) for q in labels if (q,v) in by]
   gain=sum(not a and b for a,b in pairs);loss=sum(a and not b for a,b in pairs);paired.append({'variant':v,'metric':metric,'gain':gain,'loss':loss,'net':gain-loss})
 write_csv(dest/'paired.csv',paired);dump(dest/'validation.json',{'status':'COMPLETED_DEVELOPMENT_ONLY','summary':summary,'paired':paired,'prediction_freeze':marker,'API_unknowns_not_imputed_as_algorithm_failures':True})
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['api','predict','evaluate']);p.add_argument('--limit',type=int,default=40);p.add_argument('--workers',type=int,default=4);p.add_argument('--tag',default='iteration1');a=p.parse_args()
 if a.phase=='api':api(a.limit,a.workers)
 elif a.phase=='predict':prediction(a.tag,a.limit)
 else:evaluate(a.tag)
