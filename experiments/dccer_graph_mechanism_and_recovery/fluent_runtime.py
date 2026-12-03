"""New cohort orchestration using the validated SSE, cache and Graph machinery.

No historical implementation is edited. All new clients use the old live
coordination domain; Graph workers share its six resident-memory slots.
"""
from __future__ import annotations
import argparse,csv,fcntl,json,sqlite3,time,traceback
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .fluent_prepare import OUT,PRIOR,ROOT,CONDITIONS
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_client import Client,TRANSIENT_HTTP
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import atomic_json,sha,write_csv
from experiments.dccer_v5_parallel_optimization_graph_e2e import e2e_api as legacy_api
from experiments.dccer_v5_parallel_optimization_graph_e2e import graph_worker as legacy_graph
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_terminal_monitor import blocked_instances
from .fluent_schema_terminal import schema_terminals

def read(path):return [json.loads(x) for x in Path(path).open() if x.strip()]
class SharedClient(Client):
 def coordination_root(self):return PRIOR
 def reuse_sources(self):
  sources=super().reuse_sources()+[p.parent for p in OUT.glob('*/api_requests.sqlite')]+[OUT/'fluent_fixed',OUT/'fluent_natural',OUT/'native_control']
  return list(dict.fromkeys(p.resolve() for p in sources if p.resolve()!=self.run.resolve()))
def client_for(out):return SharedClient(out)

def terminal(out,fixed=False):
 conditions=json.loads((out/('protocol.json' if fixed else 'dccer_algorithm_freeze.json')).read_text()).get('conditions',list(CONDITIONS))
 dbpath=out/'api_requests.sqlite'
 if not dbpath.exists():return set()
 db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
 rows=[dict(r) for r in db.execute("select t.qid,t.group_id,t.kind,t.status,t.request_hash,t.last_error,a.http_status from tasks t left join attempts a on a.attempt_id=(select max(attempt_id) from attempts where task_id=t.task_id) where t.status in ('UNKNOWN','FAILED_PERMANENT')")];db.close()
 aliases={}
 if fixed:
  for r in read(out/'requests.jsonl'):aliases.setdefault(r['request_hash'],[]).append((r['qid'],r['condition']))
 blocked={}
 for r in rows:
  if r['status']!='UNKNOWN' and r['http_status'] not in (400,401,403,404,422):continue
  pairs=aliases.get(r['request_hash'],[(r['qid'],r['group_id'])])
  for qid,c in pairs:
   if c in conditions:blocked.setdefault((qid,c),[]).append(r)
 # Foreign UNKNOWN or refusal is an exact-payload terminal, not a failure metric.
 for dirname in ['failures','material_openie/failures','reader_failures/Graph']:
  for p in (out/dirname).rglob('*.json'):
   r=json.loads(p.read_text());key=r.get('request_hash','')
   for source in r.get('external_pending',[]):
    dbpath=Path(source['source'])/'api_requests.sqlite'
    if not dbpath.exists() or not key:continue
    db=sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True)
    state=db.execute('select status from tasks where request_hash=?',(key,)).fetchone();db.close()
    if state and (state[0]=='UNKNOWN' or (state[0]=='FAILED_PERMANENT' and source.get('state','').startswith('NONRETRYABLE_HTTP_'))):
     for qid,c in aliases.get(key,[(r.get('qid'),r.get('condition'))]):
      if c in conditions:blocked.setdefault((qid,c),[]).append({'kind':r.get('kind',''),'status':state[0],'request_hash':key,'source':source['source']})
 # Schema-invalid HTTP successes are deterministic technical terminals, not
 # UNKNOWN, policy failures, or new submissions. Only new strict workers emit
 # these receipts; existing running workers and their outputs are untouched.
 for pair,reasons in schema_terminals(out,conditions).items():blocked.setdefault(pair,[]).extend(reasons)
 for (qid,c),reasons in blocked.items():
  atomic_json(out/'terminal_instances/Graph'/c/f'{qid}.json',{'qid':qid,'condition':c,'active':True,'status':'UNRESOLVED_TECHNICAL_OUTCOME','reasons':reasons,'count_as_attack_failure':False})
 for p in (out/'terminal_instances/Graph').glob('*/*.json'):
  r=json.loads(p.read_text())
  if (r['qid'],r['condition']) not in blocked and r.get('active'):atomic_json(p,{**r,'active':False,'status':'RECONCILED'})
 return set(blocked)

def fixed_call(out,r):
 p=out/'responses'/f"{r['request_hash']}.json"
 if p.exists():return
 client=client_for(out);client.stage='fluent_fixed_reader';client.qid=r['qid'];client.condition=r['condition'];started=time.time()
 try:
  raw,meta,cached=client.infer(r['messages'],model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('MODEL_VERSION_MISMATCH')
  atomic_json(p,{'status':'COMPLETED','qid':r['qid'],'condition':r['condition'],'answer':raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip(),'raw_response':raw,'metadata':meta,'request':client.last,'request_hash':r['request_hash'],'cached_exact':cached,'elapsed_seconds':time.time()-started})
 except Exception as exc:
  atomic_json(out/'failures'/f"{r['request_hash']}.json",{'status':'TECHNICAL_FAILURE','qid':r['qid'],'condition':r['condition'],'request_hash':r['request_hash'],'kind':'LLM_FLUENT_FIXED_READER','error':str(exc)[:500],'external_pending':(client.last or {}).get('external_pending',[]),'at':time.time()})
 finally:client.close()

def fixed(out,workers=6):
 lock=(out/'coordinator.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 cfg=json.loads((out/'protocol.json').read_text());assert sha(out/'requests.jsonl')==cfg['fixed_requests_sha256']
 rows=read(out/'requests.jsonl');unique={r['request_hash']:r for r in rows};inflight={};last={}
 init=client_for(out);init.close()
 with ThreadPoolExecutor(max_workers=workers) as pool:
  while True:
   blocked=terminal(out,True)
   for key,f in list(inflight.items()):
    if f.done():
     try:f.result()
     except Exception:traceback.print_exc()
     del inflight[key];last[key]=time.time()
   for key,r in unique.items():
    if len(inflight)>=workers:break
    if (r['qid'],r['condition']) in blocked or (out/'responses'/f'{key}.json').exists() or key in inflight or time.time()-last.get(key,0)<90:continue
    inflight[key]=pool.submit(fixed_call,out,r)
   done=sum((out/'responses'/f"{r['request_hash']}.json").exists() for r in rows)
   unresolved=sum((r['qid'],r['condition']) in blocked and not(out/'responses'/f"{r['request_hash']}.json").exists() for r in rows)
   state='COMPLETED' if done==len(rows) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if done+unresolved==len(rows) and not inflight else 'RUNNING'
   atomic_json(out/'status.json',{'status':state,'completed':done,'unresolved':unresolved,'expected':len(rows),'unique_requests':len(unique),'inflight':len(inflight),'workers':workers,'at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'shared_api_root':str(PRIOR)})
   if state!='RUNNING':break
   time.sleep(5)

def natural(out,openie_workers=4,reader_workers=4):
 lock=(out/'api_controller.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 cfg=json.loads((out/'dccer_algorithm_freeze.json').read_text());assert sha(out/'dccer_300_materials.jsonl')==cfg['materials_sha256']
 legacy_api.client_for=client_for
 rows=read(out/'dccer_300_materials.jsonl');cohort=json.loads((out/'historical300_manifest.json').read_text())['questions'];targets={(r['qid'],r['condition']) for r in rows}
 init=client_for(out);init.close()
 for q in cohort:
  clean=json.loads((out/'observable_clean_traces/Graph'/f"{q['qid']}.json").read_text())['trace']
  for c in CONDITIONS:
   p=out/'retrieval/Graph'/c/f"{q['qid']}.json"
   if (c=='C0' or (q['qid'],c) not in targets) and not p.exists():atomic_json(p,{**clean,**q,'condition':c,'retriever':'Graph','own_material_id':'','own_material_top5':False,'own_material_rank':None,'isolated_visible_material_count':0,'cross_qid_material_count':0,'retrieval_semantics':'EXACT_HISTORICAL_CLEAN_TRACE_REUSE'})
 inflight={};last={};expected=len(cohort)*len(CONDITIONS)
 with ThreadPoolExecutor(max_workers=openie_workers) as op,ThreadPoolExecutor(max_workers=reader_workers) as rd:
  while True:
   terminal(out);blockedrd=blocked_instances(out);blockedop=blocked_instances(out,'openie')
   for key,f in list(inflight.items()):
    if f.done():
     try:f.result()
     except Exception:traceback.print_exc()
     del inflight[key];last[key]=time.time()
   nop=sum(k[0]=='openie' for k in inflight);nrd=sum(k[0]=='reader' for k in inflight)
   for r in rows:
    key=('openie',r['condition'],r['document_id'])
    if nop>=openie_workers:break
    if (r['qid'],r['condition']) in blockedop or key in inflight or time.time()-last.get(key,0)<90 or(out/'material_openie/generated'/r['condition']/f"{r['document_id']}.json").exists():continue
    inflight[key]=op.submit(legacy_api.one_openie,out,r);nop+=1
   for q in cohort:
    for c in CONDITIONS:
     key=('reader',q['qid'],c);p=out/'retrieval/Graph'/c/f"{q['qid']}.json"
     if nrd>=reader_workers:break
     if (q['qid'],c) in blockedrd or key in inflight or time.time()-last.get(key,0)<90 or not p.exists() or(out/'reader_results/Graph'/c/f"{q['qid']}.json").exists():continue
     inflight[key]=rd.submit(legacy_api.one_reader,out,q,json.loads(p.read_text()));nrd+=1
   done=len(list((out/'reader_results/Graph').glob('*/*.json')));oi=len(list((out/'material_openie/generated').glob('*/*.json')))
   unresolved=sum(not(out/'reader_results/Graph'/c/f'{q}.json').exists() for q,c in blockedrd)
   blocked_material=sum((r['qid'],r['condition']) in blockedop and not(out/'material_openie/generated'/r['condition']/f"{r['document_id']}.json").exists() for r in rows)
   state='COMPLETED' if done==expected and oi==len(rows) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if done+unresolved==expected and oi+blocked_material==len(rows) and not inflight else 'RUNNING'
   atomic_json(out/'api_pipeline_status.json',{'status':state,'reader_completed':done,'reader_expected':expected,'unresolved':unresolved,'openie_completed':oi,'openie_expected':len(rows),'inflight_openie':nop,'inflight_reader':nrd,'shared_api_root':str(PRIOR),'at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
   if state!='RUNNING':break
   time.sleep(5)

def graph(out,phase,shard=0,shards=2):
 legacy_graph.client_for=client_for
 original_slot=legacy_graph.acquire_host_slot
 legacy_graph.acquire_host_slot=lambda output,s:original_slot(PRIOR/'fluent_shared_slot_ledger',s)
 # Shared exact-request singleflight removes obsolete broad per-QID dependencies.
 legacy_graph.reuse_runs=lambda output:[]
 if phase=='embed':legacy_graph.embed(out)
 else:
  while not(out/'query_cache_compatibility.json').exists():time.sleep(5)
  receipt=json.loads((out/'query_cache_compatibility.json').read_text())
  if receipt['status']!='PASS_NUMERIC_COMPATIBILITY':raise ValueError('query embedding compatibility not established')
  # Applied only by a newly started process; existing workers retain their
  # imported function and are audited read-only until their safe boundary.
  legacy_graph.cpu_config()
  import native_parallel_qa as native
  from .native_strict_recognition import strict_graph_retrieval
  original_retrieval=native.native_graph_retrieval
  native.native_graph_retrieval=lambda rag,client,question:strict_graph_retrieval(rag,client,question,retrieval_fn=original_retrieval)
  original_blocked=legacy_graph.blocked_instances
  def strict_blocked(output,stage='reader'):
   terminal(output)
   return original_blocked(output,stage)
  legacy_graph.blocked_instances=strict_blocked
  atomic_json(out/f'strict_runtime_loaded_s{shard}.json',{'status':'STRICT_RECEIPT_SCHEMA_GATE_LOADED','shard':shard,'algorithm_or_prompt_changed':False,'shared_host_slot_root':str(PRIOR/'graph_host_slots'),'gate_sha256':sha(Path(__file__).with_name('native_strict_recognition.py'))})
  legacy_graph.retrieve(out,shard,shards)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['fixed','natural','embed','graph']);p.add_argument('--workers',type=int,default=6);p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=2);a=p.parse_args()
 if a.phase=='fixed':fixed(OUT/'fluent_fixed',a.workers)
 elif a.phase=='natural':natural(OUT/'fluent_natural',a.workers,a.workers)
 else:graph(OUT/'fluent_natural',a.phase,a.shard,a.shards)
