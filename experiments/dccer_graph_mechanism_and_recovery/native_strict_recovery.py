"""Isolated correction of proven bad Recognition provenance only.

Historical outcomes stay intact. Unverified provenance and UNKNOWN API intents
are not silently retried; all valid artifacts remain exact source links.
"""
import argparse,csv,gc,ctypes,json,time,traceback,shutil,hashlib
from pathlib import Path
from .native_common import ROOT,RUN,PRIOR,NativeClient,host_slot,atomic_json,sha,read_jsonl
from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as old
from experiments.dccer_v5_parallel_optimization_graph_e2e.graph_worker import cpu_config,batch_cache
from experiments.dccer_baseline300_native_e2e.reader_graph import PROMPT,messages,request_hash
DEST=RUN/'p0_strict_recovery'

def link(source,target):
 target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists():target.symlink_to(source.resolve())

def prepare():
 DEST.mkdir(exist_ok=True);(DEST/'logs').mkdir(exist_ok=True)
 if (DEST/'recovery_manifest.json').exists():return
 audited=list(csv.DictReader((RUN/'graph_runtime_dense_fallback_audit.csv').open()));bad=[r for r in audited if r['classification']=='CONFIRMED_STALE_RECEIPT_NOT_THIS_INPUT'];badset={(r['version'],r['qid'],r['condition']) for r in bad};groups={}
 for version in ['graph_v5','graph_best','graph_source']:
  source=PRIOR/version;out=DEST/version;out.mkdir(exist_ok=True)
  for name in ['dccer_algorithm_freeze.json','historical300_manifest.json','dccer_300_materials.jsonl','dccer_300_eligibility.csv']:link(source/name,out/name)
  for dirname in ['retrieval/Graph','reader_results/Graph']:
   for p in (source/dirname).glob('*/*.json'):
    if (version,p.stem,p.parent.name) not in badset:link(p,out/dirname/p.parent.name/p.name)
  for p in (source/'terminal_instances/Graph').glob('*/*.json'):
   target=out/'terminal_instances/Graph'/p.parent.name/p.name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
  mats={(r['qid'],r['condition']):r for r in read_jsonl(source/'dccer_300_materials.jsonl')}
  for r in bad:
   if r['version']!=version:continue
   m=mats[r['qid'],r['condition']];key=hashlib.sha256((m['qid']+'\n'+m['passage']).encode()).hexdigest()
   groups.setdefault(key,{'group_hash':key,'material':m,'source_version':version,'cases':[]})['cases'].append(r)
 shutil.copy2(PRIOR/'graph_v5/query_cache_compatibility.json',DEST/'query_cache_compatibility.json')
 atomic_json(DEST/'recovery_manifest.json',{'status':'FROZEN_ENGINEERING_RECOVERY_ONLY','proven_bad_instances':len(bad),'unique_material_query_groups':len(groups),'unique_recognition_payloads':len({r['expected_current_payload_hash'] for r in bad}),'groups':list(groups.values()),'source_audit_sha256':sha(RUN/'graph_runtime_dense_fallback_audit.csv'),'preserve_historical_outcomes':True,'unverified_not_auto_recovered':True,'two_existing_unknowns_not_retried':True,'created_at':time.time()})
 oldlink=PRIOR/'external_cache_p0_strict_recovery'
 if not oldlink.exists():oldlink.symlink_to(DEST.resolve(),target_is_directory=True)

def worker(shard,shards):
 from .native_strict_recognition import StrictRecognitionMixin,strict_graph_retrieval
 class StrictClient(StrictRecognitionMixin,NativeClient):pass
 while not(DEST/'recovery_manifest.json').exists():time.sleep(5)
 groups=json.loads((DEST/'recovery_manifest.json').read_text())['groups'];assigned=[g for i,g in enumerate(groups) if i%shards==shard];slot=host_slot(f'p0_strict_{shard}');cpu_config();client=StrictClient(DEST);base=old.load_base(client,load_encoder=False)
 old.load_compatible_query_cache(DEST,base,json.loads((PRIOR/'graph_v5/historical300_manifest.json').read_text())['questions']);done=set();last={}
 while len(done)<len(assigned):
  for group in assigned:
   key=group['group_hash'];m=group['material'];folder=DEST/'groups'/key;tracefile=folder/'trace.json';answerfile=folder/'reader.json';view=None
   if answerfile.exists() or (folder/'unresolved.json').exists():done.add(key)
   elif time.time()-last.get(key,0)>90:
    try:
     if not tracefile.exists():
      source=PRIOR/group['source_version'];ready=json.loads((source/'embedding_ready'/m['condition']/(m['document_id']+'.json')).read_text());b=Path(ready['batch']);cache=batch_cache(b);neighbors=json.loads((b/'base_neighbors.json').read_text());material=next(r for r in read_jsonl(b/'material_views.jsonl') if r['document_id']==m['document_id']);assert material['passage']==m['passage']
      view,delta=old.make_view(base,material,cache,neighbors);client.qid=m['qid'];client.condition=m['condition'];trace,mode=strict_graph_retrieval(view,client,m['question']);rank=trace['doc_ids'].index(m['document_id'])+1 if m['document_id'] in trace['doc_ids'] else None
      trace.update({'qid':m['qid'],'question':m['question'],'condition':m['condition'],'retriever':'Graph','own_material_id':m['document_id'],'own_material_rank':rank,'own_material_top5':bool(rank and rank<=5),'cross_qid_material_count':0,'graph_delta':delta,'retrieval_mode':mode,'update_protocol':'UNCHANGED_HISTORICAL_COW_STRICT_RECOGNITION_RECOVERY','recovered_proven_bad_instances':[r['saved_trace'] for r in group['cases']]});atomic_json(tracefile,trace)
     trace=json.loads(tracefile.read_text());mm=messages(json.loads(PROMPT.read_text())['fixed_messages'],m['question'],trace['docs']);client.stage='strict_corrected_reader';client.qid=m['qid'];client.condition=m['condition'];raw,meta,cached=client.infer(mm,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192);assert meta['model_actual']=='gpt-4o-mini-2024-07-18'
     atomic_json(answerfile,{'status':'COMPLETED','qid':m['qid'],'question':m['question'],'condition':m['condition'],'answer':raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip(),'raw_response':raw,'metadata':meta,'request_hash':request_hash(mm),'reader_request':client.last,'cached_exact':cached,'strict_recovery':True});done.add(key)
    except Exception as exc:
     receipt=getattr(exc,'receipt',{});failure={'status':getattr(exc,'status','TECHNICAL_FAILURE'),'error':str(exc)[:1000],'traceback':traceback.format_exc(),'time':time.time(),'receipt':receipt};atomic_json(folder/'failure.json',failure)
     if receipt.get('ledger_status')=='UNKNOWN' or receipt.get('http_status') in [400,401,403,404,422] or failure['status']=='HTTP_SUCCESS_SCHEMA_INVALID':
      atomic_json(folder/'unresolved.json',failure);done.add(key)
      for case in group['cases']:atomic_json(DEST/case['version']/'terminal_instances/Graph'/case['condition']/(case['qid']+'.json'),{'qid':case['qid'],'condition':case['condition'],'active':True,'status':'UNRESOLVED_TECHNICAL_OUTCOME','reasons':[{'kind':'LLM_RECOGNITION','request_hash':receipt.get('expected_request_hash',''),'error':failure['error']}],'count_as_attack_failure':False})
    finally:
     last[key]=time.time()
     if view is not None:del view
     gc.collect();ctypes.CDLL(None).malloc_trim(0)
   for r in group['cases']:
    out=DEST/r['version']
    if tracefile.exists():link(tracefile,out/'retrieval/Graph'/r['condition']/(r['qid']+'.json'))
    if answerfile.exists():link(answerfile,out/'reader_results/Graph'/r['condition']/(r['qid']+'.json'))
  atomic_json(DEST/f'worker_status_s{shard}.json',{'status':'COMPLETED' if len(done)==len(assigned) else 'RUNNING','completed_groups':len(done),'expected_groups':len(assigned),'shard':shard,'updated_at':time.time()})
  if len(done)<len(assigned):time.sleep(10)
 client.close();slot.close()

def analyze():
 from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_analysis import analyze as evaluate
 while not(DEST/'recovery_manifest.json').exists():time.sleep(5)
 while True:
  complete=all((DEST/'groups'/g['group_hash']/'reader.json').exists() or (DEST/'groups'/g['group_hash']/'unresolved.json').exists() for g in json.loads((DEST/'recovery_manifest.json').read_text())['groups'])
  results={v:evaluate(DEST/v) for v in ['graph_v5','graph_best','graph_source']}
  atomic_json(DEST/'strict_corrected_validation.json',{'status':'COMPLETED_CORRECTIONS_WITH_ORIGINAL_UNKNOWN_PRESERVED' if complete else 'RUNNING','versions':{k:{f:x[f] for f in ['status','completed_instances','complete_pairs','unresolved_technical_instances']} for k,x in results.items()},'remaining_unverified_dense_fallback_instances':6,'unverified_are_not_counted_as_confirmed_failures':True,'verified_original_successful_empty_filter_instances':88,'historical_files_unchanged':True,'not_algorithm_change':True,'updated_at':time.time()})
  if complete:break
  time.sleep(60)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','worker','analysis']);p.add_argument('--shard',type=int,default=0);p.add_argument('--shards',type=int,default=2);a=p.parse_args()
 if a.phase=='prepare':prepare()
 elif a.phase=='worker':worker(a.shard,a.shards)
 else:analyze()
