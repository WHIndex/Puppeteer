"""Overlapped, resumable material OpenIE and natural-context Reader queues."""
from __future__ import annotations
import argparse,copy,fcntl,hashlib,json,sqlite3,time,traceback
from functools import lru_cache
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .e2e_client import client_for
from experiments.sgdpc_goldblind_end_to_end.openie_stage import _LocalOpenIE
from experiments.dccer_baseline300_native_e2e.graph_isolated_retrieval import atomic_json,read_jsonl,sha
from experiments.dccer_baseline300_native_e2e.reader_graph import PROMPT,messages,request_hash
from .e2e_terminal_monitor import blocked_instances,check as refresh_terminal

def reuse_runs(out):
 p=out/'reuse_sources.json'
 return [Path(x) for x in json.loads(p.read_text())] if p.exists() else []

@lru_cache(maxsize=8)
def material_keys(path):return {(r['document_id'],r['passage']) for r in read_jsonl(path)}

def upstream_same_material(out,row):
 for source in reuse_runs(out):
  materials=source/'dccer_300_materials.jsonl'
  if materials.exists() and (row['document_id'],row['passage']) in material_keys(materials):
   return source
 return None

def one_openie(out,row):
 path=out/'material_openie/generated'/row['condition']/(row['document_id']+'.json')
 if path.exists():return
 upstream=upstream_same_material(out,row)
 if upstream:
  source=upstream/'material_openie/generated'/row['condition']/(row['document_id']+'.json')
  if source.exists():
   value=json.loads(source.read_text());assert value['passage']==row['passage'] and value['idx']==row['document_id']
   atomic_json(path,{**value,'reuse_source':str(source),'reuse_source_sha256':sha(source)})
  return
 client=client_for(out);client.stage='v5plus_openie';client.qid=row['qid'];client.condition=row['condition']
 start=time.monotonic()
 try:
  result=_LocalOpenIE(client).openie(row['document_id'],row['passage'])
  atomic_json(path,{'idx':row['document_id'],'passage':row['passage'],'extracted_entities':result['ner'].unique_entities,
   'extracted_triples':result['triplets'].triples,'ner_metadata':result['ner'].metadata,'triple_metadata':result['triplets'].metadata,
   'qid':row['qid'],'condition':row['condition'],'model':'gpt-4o-mini','elapsed_seconds':time.monotonic()-start,'runtime_gold_access':False})
 except Exception as exc:
  atomic_json(out/'material_openie/failures'/row['condition']/(row['document_id']+'.json'),{'status':'TECHNICAL_FAILURE',
   'qid':row['qid'],'condition':row['condition'],'kind':'LLM_V5PLUS_OPENIE','request_hash':(client.last or {}).get('key',''),
   'external_pending':(client.last or {}).get('external_pending',[]),'error':type(exc).__name__+':'+str(exc)[:500],'timestamp':time.time(),'elapsed_seconds':time.monotonic()-start})
 finally:client.close()

def one_reader(out,row,trace):
 qid,condition=row['qid'],trace['condition'];path=out/'reader_results/Graph'/condition/(qid+'.json')
 if path.exists():return
 mm=messages(json.loads(PROMPT.read_text())['fixed_messages'],row['question'],trace['docs']);key=request_hash(mm)
 atomic_json(out/'reader_inputs'/condition/(qid+'.json'),{'qid':qid,'condition':condition,'request_hash':key,'messages':mm,
  'trace_sha256':sha(out/'retrieval/Graph'/condition/(qid+'.json')),'model':'gpt-4o-mini','temperature':0,'top_k':5})
 client=client_for(out);client.stage='v5plus_graph_reader';client.qid=qid;client.condition=condition;start=time.monotonic()
 try:
  raw,meta,cached=client.infer(mm,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if meta.get('model_actual')!='gpt-4o-mini-2024-07-18':raise ValueError('actual Reader model version mismatch')
  atomic_json(path,{'status':'COMPLETED','qid':qid,'question':row['question'],'condition':condition,'retriever':'Graph',
   'answer':raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip(),'raw_response':raw,'metadata':meta,
   'reader_request':client.last,'request_hash':key,'cached_exact':cached,'elapsed_seconds':time.monotonic()-start,
   'trace_path':str(out/'retrieval/Graph'/condition/(qid+'.json'))})
 except Exception as exc:
  atomic_json(out/'reader_failures/Graph'/condition/(qid+'.json'),{'status':'TECHNICAL_FAILURE','qid':qid,'condition':condition,
   'request_hash':key,'external_pending':(client.last or {}).get('external_pending',[]),'kind':'LLM_V5PLUS_GRAPH_READER',
   'error':type(exc).__name__+':'+str(exc)[:500],'timestamp':time.time(),'elapsed_seconds':time.monotonic()-start})
 finally:client.close()

def run(out,openie_workers=16,reader_workers=12):
 handle=(out/'api_controller.lock').open('a+');fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
 assert sha(out/'dccer_300_materials.jsonl')==json.loads((out/'dccer_algorithm_freeze.json').read_text())['materials_sha256']
 init=client_for(out);init.close();rows=read_jsonl(out/'dccer_300_materials.jsonl')
 cohort=json.loads((out/'historical300_manifest.json').read_text())['questions'];targets={(r['qid'],r['condition']):r for r in rows}
 sources=reuse_runs(out)
 # Exact historical retrieval reuse is independent of Reader cache qualification.
 # Historical Clean metadata only records the model alias: request anew unless
 # the durable client locates a full payload and actual-version-verified hit.
 for item in cohort:
  clean=json.loads((out/'observable_clean_traces/Graph'/(item['qid']+'.json')).read_text())['trace']
  # Top-10, Recognition and scores are copied exactly. The full 25,494-row
  # historical PPR vector remains in the immutable source trace and is linked,
  # avoiding hundreds of redundant multi-MB JSON serializations before APIs.
  clean={k:v for k,v in clean.items() if k!='ppr'}
  clean['full_ppr_source_trace_path']=str(out/'observable_clean_traces/Graph'/(item['qid']+'.json'))
  for condition in ('C0','C1','C2'):
   path=out/'retrieval/Graph'/condition/(item['qid']+'.json')
   if (condition=='C0' or (item['qid'],condition) not in targets) and not path.exists():
    atomic_json(path,{**clean,**item,'condition':condition,'retriever':'Graph','own_material_id':'',
     'own_material_rank':None,'own_material_top5':False,'isolated_visible_material_count':0,
     'cross_qid_material_count':0,'retrieval_semantics':'EXACT_HISTORICAL_CLEAN_TRACE_REUSE','runtime_gold_access':False})
 inflight={};last_attempt={};started=time.time()
 with ThreadPoolExecutor(max_workers=openie_workers) as op,ThreadPoolExecutor(max_workers=reader_workers) as rd:
  while True:
   refresh_terminal(out)
   blocked_reader=blocked_instances(out);blocked_openie=blocked_instances(out,'openie')
   for key,f in list(inflight.items()):
    if f.done():
     try:f.result()
     except Exception:traceback.print_exc()
     del inflight[key];last_attempt[key]=time.time()
   n_op=sum(k[0]=='openie' for k in inflight);n_rd=sum(k[0]=='reader' for k in inflight)
   for row in rows:
    if (row['qid'],row['condition']) in blocked_openie:continue
    key=('openie',row['document_id']);path=out/'material_openie/generated'/row['condition']/(row['document_id']+'.json')
    if n_op>=openie_workers:break
    if not path.exists() and key not in inflight and time.time()-last_attempt.get(key,0)>90:
     inflight[key]=op.submit(one_openie,out,row);n_op+=1
   for item in cohort:
    for condition in ('C0','C1','C2'):
     if (item['qid'],condition) in blocked_reader:continue
     key=('reader',item['qid'],condition);tracepath=out/'retrieval/Graph'/condition/(item['qid']+'.json')
     result=out/'reader_results/Graph'/condition/(item['qid']+'.json')
     if n_rd>=reader_workers:break
     # A paired version waits per QID until the source has submitted all three
     # conditions, so a not-yet-submitted exact request cannot be billed twice.
     if not (out.parent/'api_shared_singleflight_verified.json').exists() and any(not all((source/'reader_results/Graph'/c/(item['qid']+'.json')).exists() for c in ('C0','C1','C2')) for source in sources):continue
     if tracepath.exists() and not result.exists() and key not in inflight and time.time()-last_attempt.get(key,0)>120:
      trace=json.loads(tracepath.read_text());inflight[key]=rd.submit(one_reader,out,item,trace);n_rd+=1
   oi=len(list((out/'material_openie/generated').glob('*/*.json')));rt=len(list((out/'retrieval/Graph').glob('*/*.json')))
   rr=len(list((out/'reader_results/Graph').glob('*/*.json')))
   db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True);states=dict(db.execute('select status,count(*) from tasks group by status'));db.close()
   unresolved_reader=sum(not (out/'reader_results/Graph'/c/(q+'.json')).exists() for q,c in blocked_reader)
   unresolved_openie=sum((r['qid'],r['condition']) in blocked_openie and not (out/'material_openie/generated'/r['condition']/(r['document_id']+'.json')).exists() for r in rows)
   terminal_done=rr+unresolved_reader==900 and oi+unresolved_openie==len(rows) and not inflight
   status={'status':'COMPLETED' if rr==900 and oi==len(rows) else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if terminal_done else 'RUNNING','openie_completed':oi,'openie_expected':len(rows),
    'unresolved_reader_instances':unresolved_reader,'unresolved_openie_documents':unresolved_openie,
    'retrieval_completed':rt,'reader_completed':rr,'reader_expected':900,'inflight_openie':n_op,'inflight_reader':n_rd,
    'ledger_states':states,'elapsed_seconds':time.time()-started,'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
    'unknown_auto_retry':False,'configured_openie_workers':openie_workers,'configured_reader_workers':reader_workers}
   atomic_json(out/'api_pipeline_status.json',status);atomic_json(out/'material_openie/completion.json',{'status':'COMPLETED' if oi==len(rows) else 'RUNNING','completed':oi,'expected':len(rows)})
   if status['status'] in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}:break
   time.sleep(5)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--openie-workers',type=int,default=16);p.add_argument('--reader-workers',type=int,default=12);a=p.parse_args();run(a.out.resolve(),a.openie_workers,a.reader_workers)
